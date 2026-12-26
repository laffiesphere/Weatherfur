"""``python -m app``: the server, on the address config.json asks for.

The image runs this rather than calling uvicorn directly so that
``network.bind_host`` (or ``EFW_BIND_HOST``) decides where it listens -- "::"
on an IPv6-only host -- instead of a fixed 0.0.0.0 in the Dockerfile.
"""

from __future__ import annotations

import os

import uvicorn

from app import memory
from app.config import settings


def main() -> None:
    memory.limit_pools()  # before the server's first thread
    uvicorn.run(
        "app.main:app",
        host=settings.network.bind_host,
        port=int(os.environ.get("EFW_PORT", "8000")),
        access_log=False,
    )


if __name__ == "__main__":
    main()
