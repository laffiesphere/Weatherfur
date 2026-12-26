"""Gzip for what the server sends as text: pages, scripts, styles and JSON.

Cloudflare compresses for the visitor, but the server had sent everything in
full, over the home uplink or straight to the phones in a venue's network: an
event page is 1.7 MB in full and a third of that compressed (2026-12-26).

The compressed bytes are kept under a hash of the content, so an answer is
packed once however often it is asked for, and a changed answer can never meet
an old copy. Left alone: pictures, video and fonts (packed already), parts of
files (Range), and answers marked ``no-store``, which are the logged-in ones.
"""

from __future__ import annotations

import gzip
import hashlib
import threading
from collections import OrderedDict

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

TYPES = ("text/", "application/json", "application/javascript", "application/manifest+json", "application/wasm",
         "application/geo+json", "image/svg+xml")
#: Below this the header costs more than it saves.
MIN_BYTES = 800
#: Above this an answer is passed on as it comes instead of held in memory.
MAX_BYTES = 4_000_000
LEVEL = 6
#: Compressed bytes kept, for all answers together.
KEEP_BYTES = 16_000_000

_kept: "OrderedDict[bytes, bytes]" = OrderedDict()
_kept_bytes = 0
_lock = threading.Lock()


def packed(body: bytes) -> bytes:
    global _kept_bytes
    key = hashlib.blake2b(body, digest_size=16).digest()
    with _lock:
        hit = _kept.get(key)
        if hit is not None:
            _kept.move_to_end(key)
            return hit
    out = gzip.compress(body, compresslevel=LEVEL, mtime=0)
    with _lock:
        if key not in _kept:
            _kept[key] = out
            _kept_bytes += len(out)
            while _kept_bytes > KEEP_BYTES:
                _kept_bytes -= len(_kept.popitem(last=False)[1])
    return out


def _takes_gzip(accept: str) -> bool:
    for part in accept.lower().split(","):
        name, _, rest = part.partition(";")
        if name.strip() == "gzip":
            return rest.replace(" ", "") not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def _worth_it(status: int, headers: Headers) -> bool:
    return (
        status == 200
        and "content-encoding" not in headers
        and "no-store" not in headers.get("cache-control", "")
        and headers.get("content-type", "").startswith(TYPES)
        # Without a length it is a stream, which must not be held back.
        and MIN_BYTES <= int(headers.get("content-length") or 0) <= MAX_BYTES
    )


class Compress:
    """Outermost middleware, plain ASGI: what it does not pack passes as is."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET":
            return await self.app(scope, receive, send)
        asked = Headers(scope=scope)
        takes = _takes_gzip(asked.get("accept-encoding", "")) and "range" not in asked
        start = None
        chunks = []

        async def packing(message) -> None:
            nonlocal start
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message["headers"])
                if _worth_it(message["status"], headers):
                    # Said on the plain answer too, or a cache in between
                    # hands one reader's version to the other.
                    headers.add_vary_header("Accept-Encoding")
                    if takes:
                        start = message
                        return
                await send(message)
            elif start is not None and message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))
                if message.get("more_body"):
                    return
                body = b"".join(chunks)
                body = packed(body) if len(body) < 40_000 else await run_in_threadpool(packed, body)
                headers = MutableHeaders(raw=start["headers"])
                headers["Content-Encoding"] = "gzip"
                headers["Content-Length"] = str(len(body))
                etag = headers.get("etag")
                if etag and not etag.startswith("W/"):
                    headers["ETag"] = f"W/{etag}"  # same content, other bytes
                first, start = start, None
                await send(first)
                await send({"type": "http.response.body", "body": body})
            else:
                if start is not None:  # not a plain body after all
                    first, start = start, None
                    await send(first)
                await send(message)

        await self.app(scope, receive, packing)
