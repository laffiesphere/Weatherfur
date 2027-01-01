"""The model files of the maps: read in parts, several at the same time."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

from app.providers import spatial

URL = "https://example.org/file.om"


class Answer:
    status_code = 206
    content = b"x" * spatial.BLOCK
    headers = {"Content-Length": str(4 * spatial.BLOCK)}

    def raise_for_status(self):
        pass


@pytest.fixture
def server(monkeypatch):
    """Counts the requests; ``drops`` connections fail first, ``gate`` holds the answers."""

    class Server:
        asked = 0
        drops = 0
        gate = None

        def request(self, method, url, **kwargs):
            self.asked += 1
            if self.asked <= self.drops:
                raise requests.ConnectionError("dropped")
            if self.gate:
                self.gate.wait(5)
            return Answer()

    found = Server()
    monkeypatch.setattr(spatial, "get_session", lambda: found)
    monkeypatch.setattr(spatial, "_blocks", spatial._Blocks(10 * spatial.BLOCK))
    monkeypatch.setattr(spatial, "_sizes", {URL: 4 * spatial.BLOCK})
    return found


def test_a_dropped_connection_is_tried_once_more(server):
    server.drops = 1
    assert len(spatial.RangeFS("x").cat_file(URL, 0, 100)) == 100
    assert server.asked == 2


def test_a_dead_server_is_an_error_and_is_asked_again_later(server):
    server.drops = 2
    with pytest.raises(requests.ConnectionError):
        spatial.RangeFS("x").cat_file(URL, 0, 100)
    assert len(spatial.RangeFS("x").cat_file(URL, 0, 100)) == 100


def test_a_part_two_threads_need_is_downloaded_once(server):
    server.gate = threading.Event()
    with ThreadPoolExecutor(4) as pool:
        reads = [pool.submit(spatial.RangeFS("x").cat_file, URL, 0, 100) for _ in range(4)]
        threading.Timer(0.1, server.gate.set).start()
        assert [len(r.result()) for r in reads] == [100] * 4
    assert server.asked == 1
    assert not spatial._coming
