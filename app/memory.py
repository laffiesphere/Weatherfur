"""Freed memory goes back to the system instead of staying with the server.

glibc gives every busy thread a pool of its own, up to eight per processor
core, and keeps what is freed in them. This server has some twenty threads
that each now and then hold a few large map fields: on weatherfur.org 440 of
its 718 MB sat in 39 such pools (2026-12-26). Two pools for all threads are
enough here: Python code runs one thread at a time anyway. On a test copy the
same work took 390 instead of 590 to 670 MB, and no longer.

Only glibc has these settings. Elsewhere (Alpine, macOS, Windows) nothing
happens. An operator's own ``MALLOC_ARENA_MAX`` wins.
"""

from __future__ import annotations

import ctypes
import logging
import os
import threading

logger = logging.getLogger(__name__)

M_ARENA_MAX = -8  # malloc.h
POOLS = 2
#: Seconds between two rounds of handing freed memory back (some 10 ms each).
TRIM_EVERY = 600

_stop = threading.Event()


def _glibc():
    try:
        libc = ctypes.CDLL(None)
        libc.gnu_get_libc_version  # noqa: B018 - raises where it is not glibc
        return libc
    except (AttributeError, OSError, TypeError):
        return None


def limit_pools() -> bool:
    """Before any thread starts: pools that exist already stay."""
    libc = _glibc()
    if libc is None or os.environ.get("MALLOC_ARENA_MAX"):
        return False
    return bool(libc.mallopt(M_ARENA_MAX, POOLS))


def trim() -> bool:
    libc = _glibc()
    if libc is None:
        return False
    libc.malloc_trim.argtypes = [ctypes.c_size_t]
    return bool(libc.malloc_trim(0))


def _loop() -> None:
    while not _stop.wait(TRIM_EVERY):
        try:
            trim()
        except Exception:  # noqa: BLE001 - only housekeeping
            logger.exception("Handing memory back failed")
            return


def start() -> bool:
    if os.environ.get("EFW_WORKER") == "0" or _glibc() is None:
        return False
    _stop.clear()
    threading.Thread(target=_loop, name="furweather-trim", daemon=True).start()
    return True


def stop() -> None:
    _stop.set()
