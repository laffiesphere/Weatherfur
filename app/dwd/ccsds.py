"""CCSDS (AEC) decompression through libaec, for GRIB2 data template 5.42.

DWD packs its native ICON output (``opendata.dwd.de/weather/nwp/v1``) with
CCSDS, the lossless compression of GRIB2 template 5.42. libaec is the reference
implementation; it is tiny (Debian ``libaec0``, ~50 kB) and has no Python
binding we need, so it is called through ctypes. eccodes would do the same and
be fifty times the size.

The struct below is ``struct aec_stream`` from ``libaec.h``, unchanged since
libaec 1.0.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from typing import Optional

import numpy as np

# Flags of struct aec_stream (libaec.h). GRIB2 template 5.42 stores them as is.
AEC_DATA_SIGNED = 1
AEC_DATA_3BYTE = 2
AEC_DATA_MSB = 4
AEC_DATA_PREPROCESS = 8

AEC_OK = 0


class CcsdsError(RuntimeError):
    pass


class _Stream(ctypes.Structure):
    _fields_ = [
        ("next_in", ctypes.POINTER(ctypes.c_ubyte)),
        ("avail_in", ctypes.c_size_t),
        ("total_in", ctypes.c_size_t),
        ("next_out", ctypes.POINTER(ctypes.c_ubyte)),
        ("avail_out", ctypes.c_size_t),
        ("total_out", ctypes.c_size_t),
        ("bits_per_sample", ctypes.c_uint),
        ("block_size", ctypes.c_uint),
        ("rsi", ctypes.c_uint),
        ("flags", ctypes.c_uint),
        ("state", ctypes.c_void_p),
    ]


_library: Optional[ctypes.CDLL] = None
_load_error: Optional[str] = None


def _load() -> ctypes.CDLL:
    global _library, _load_error
    if _library is not None:
        return _library
    if _load_error is not None:
        raise CcsdsError(_load_error)
    candidates = [os.environ.get("EFW_LIBAEC"), ctypes.util.find_library("aec"), "libaec.so.0", "libaec.so", "libaec.dylib"]
    for name in candidates:
        if not name:
            continue
        try:
            library = ctypes.CDLL(name)
        except OSError:
            continue
        for function in (library.aec_buffer_decode, library.aec_buffer_encode):
            function.argtypes = [ctypes.POINTER(_Stream)]
            function.restype = ctypes.c_int
        _library = library
        return library
    _load_error = "libaec is not installed (Debian/Ubuntu: apt install libaec0)"
    raise CcsdsError(_load_error)


def available() -> bool:
    try:
        _load()
        return True
    except CcsdsError:
        return False


def _sample_bytes(bits: int) -> int:
    if bits <= 8:
        return 1
    if bits <= 16:
        return 2
    return 4  # 17-32: four bytes, never three (AEC_DATA_3BYTE is cleared)


def decode(payload: bytes, count: int, bits: int, flags: int, block_size: int, rsi: int) -> np.ndarray:
    """``count`` unsigned samples of ``bits`` width from a CCSDS stream.

    The output byte order and width are this side's choice, not the stream's:
    like eccodes, the 3-byte and MSB flags are cleared so the samples arrive as
    little-endian 1, 2 or 4-byte integers numpy reads directly."""
    if bits == 0:
        return np.zeros(count, dtype=np.int64)
    library = _load()
    width = _sample_bytes(bits)
    output = ctypes.create_string_buffer(count * width)
    source = (ctypes.c_ubyte * len(payload)).from_buffer_copy(payload)

    # from_buffer, not ctypes.cast: a cast ties the buffer to itself, and the
    # megabytes of every field then stayed until Python's next full collection.
    stream = _Stream()
    stream.next_in = ctypes.pointer(ctypes.c_ubyte.from_buffer(source))
    stream.avail_in = len(payload)
    stream.next_out = ctypes.pointer(ctypes.c_ubyte.from_buffer(output))
    stream.avail_out = count * width
    stream.bits_per_sample = bits
    stream.block_size = block_size
    stream.rsi = rsi
    stream.flags = flags & ~(AEC_DATA_3BYTE | AEC_DATA_MSB)
    status = library.aec_buffer_decode(ctypes.byref(stream))
    if status != AEC_OK:
        raise CcsdsError(f"libaec could not decode the data (status {status})")
    if stream.total_out != count * width:
        raise CcsdsError(f"libaec returned {stream.total_out} bytes for {count} samples")
    dtype = {1: "<u1", 2: "<u2", 4: "<u4"}[width]
    return np.frombuffer(output.raw, dtype=dtype).astype(np.int64)


def encode(samples: np.ndarray, bits: int, flags: int, block_size: int = 32, rsi: int = 128) -> bytes:
    """The other direction. Only the tests use it, to build GRIB messages."""
    library = _load()
    width = _sample_bytes(bits)
    data = np.asarray(samples, dtype={1: "<u1", 2: "<u2", 4: "<u4"}[width]).tobytes()
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    capacity = len(data) * 2 + 1024
    output = ctypes.create_string_buffer(capacity)
    stream = _Stream()
    stream.next_in = ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte))
    stream.avail_in = len(data)
    stream.next_out = ctypes.cast(output, ctypes.POINTER(ctypes.c_ubyte))
    stream.avail_out = capacity
    stream.bits_per_sample = bits
    stream.block_size = block_size
    stream.rsi = rsi
    stream.flags = flags & ~(AEC_DATA_3BYTE | AEC_DATA_MSB)
    status = library.aec_buffer_encode(ctypes.byref(stream))
    if status != AEC_OK:
        raise CcsdsError(f"libaec could not encode (status {status})")
    return output.raw[: stream.total_out]
