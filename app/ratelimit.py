"""A small per-client rate limit for the public API.

The data behind every endpoint is cached, so a burst costs us little -- but an
open API still needs a ceiling so one misbehaving consumer cannot crowd out the
ConOps board or the site itself.

This is an in-process sliding window. That is the honest scope: with several
uvicorn workers each holds its own counter, so the effective limit is the
configured value times the worker count. For a single-container deployment that
is exactly right; behind a load balancer, enforce limits there instead.

Two buckets per client (2026-12-21). The documented one, ``rate_limit_per_minute``,
is for the public API (/api/v1, /api/health) and for anyone calling the site's
own endpoints from outside its pages. The site's pages get a bucket of their
own with a much higher ceiling, ``site_rate_limit_per_minute``: one model-maps
page asks 28 times (25 map fields preloaded), a front page about 10, and a
convention's Wi-Fi puts hundreds of readers behind one address. A request only
counts as the site's when it is for an undocumented /api/ endpoint *and* the
browser says it comes from one of the site's own pages (``from_own_pages``).
That hint can be forged by a script, which is why it only moves the caller to
the other bucket rather than past every limit: a forger still meets a ceiling
per address, and the public API keeps its documented one whatever is sent.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import secrets
import threading
import time
import weakref
from collections import defaultdict, deque
from typing import Deque, Dict, Optional
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60

#: Regenerated on every start, never persisted, never logged. Shared with the
#: visitor counter next door: both need to talk about a client without holding
#: an address, and one salt for both keeps that promise in one place.
_SALT = secrets.token_bytes(16)


def anonymised(key: str) -> str:
    """An opaque, unlinkable handle for a client key.

    Not reversible, and not comparable across restarts. Anything that outlives
    the request -- a table that sticks around, a log line -- uses this rather
    than the address itself.
    """
    return hashlib.blake2s(key.encode("utf-8"), key=_SALT, digest_size=8).hexdigest()


#: Every limiter made, so the tests can start each from empty (reset_all). Weak:
#: a limiter nobody holds any more is not kept alive for this.
_ALL: "weakref.WeakSet[SlidingWindowLimiter]" = weakref.WeakSet()


class SlidingWindowLimiter:
    def __init__(self, limit: int, window: int = WINDOW_SECONDS) -> None:
        self.limit = limit
        self.window = window
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        _ALL.add(self)

    def check(self, key: str) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window

        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] < cutoff:
                hits.popleft()

            if len(hits) >= self.limit:
                retry_after = max(1, int(hits[0] + self.window - now) + 1)
                return False, 0, retry_after

            hits.append(now)
            remaining = self.limit - len(hits)

        # Keep the table from growing without bound on a long-lived process.
        if len(self._hits) > 4096:
            self._prune(cutoff)

        return True, remaining, 0

    def _prune(self, cutoff: float) -> None:
        with self._lock:
            stale = [key for key, hits in self._hits.items() if not hits or hits[-1] < cutoff]
            for key in stale:
                del self._hits[key]
        if stale:
            logger.debug("Rate limiter pruned %d idle clients", len(stale))

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def reset_all() -> None:
    """Forget every client of every limiter. For the tests: one shared limiter
    used to carry one test's calls into the next, which then met a 429."""
    for limiter in list(_ALL):
        limiter.reset()


def _from_proxy(request: Request) -> bool:
    """Whether the direct peer may speak for the client.

    The tunnel daemon (cloudflared) runs on the host and reaches the container
    over the Docker bridge, and any other reverse proxy sits on a private
    network too: those may set who the client is. A peer on a public address
    talks to us directly, past Cloudflare, and whatever "CF-Connecting-IP" it
    sends is its own invention -- a new identity per request, and a way past
    the limit. Its own address counts then. A peer that is no address at all
    (a Unix socket, the test client) is local.
    """
    host = request.client.host if request.client else ""
    try:
        peer = ipaddress.ip_address(host)
    except ValueError:
        return True
    return peer.is_private or peer.is_loopback or peer.is_link_local


def client_key(request: Request) -> str:
    """Identify the caller, preferring the header the proxy in front actually sets.

    ``CF-Connecting-IP`` first, because the deployment is a Cloudflare Tunnel and
    that header is written by Cloudflare itself -- a client cannot forge it,
    since anything it sends under that name is overwritten.

    ``X-Forwarded-For`` is the fallback for any other proxy, and its first entry
    is *not* trustworthy: Cloudflare and most proxies append to whatever the
    client sent, so a caller who invents a first entry would get a fresh
    identity on every request. That is only acceptable for a limit whose job is
    politeness, and it is why the header above is tried first.

    Both headers are believed only from a proxy on this machine or network
    (``_from_proxy``): "a client cannot forge it" holds for traffic through
    Cloudflare, not for a caller who reaches the port directly.
    """
    if _from_proxy(request):
        cloudflare = request.headers.get("cf-connecting-ip")
        if cloudflare:
            return cloudflare.strip()
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def is_public_path(path: str) -> bool:
    """The documented API: what outside users build against, at the
    documented limit, whoever asks."""
    return path == "/api/v1" or path.startswith("/api/v1/") or path == "/api/health"


#: What ``Sec-Fetch-Site`` says for a request from the site's own pages.
#: "same-site" covers www. and the bare domain; "none" (typed into the address
#: bar) and "cross-site" (another site's page or widget) are not the site's.
OWN_FETCH_SITES = frozenset({"same-origin", "same-site"})


def from_own_pages(request: Request) -> bool:
    """Whether the browser says this request comes from one of our pages.

    ``Sec-Fetch-Site`` first: every current browser sends it and a page cannot
    change it. Without it (an old browser), an ``Origin`` or ``Referer`` naming
    the host the request was sent to. All of these are a hint, not a proof --
    a script can send any header -- see the module notes for why that is
    enough here.
    """
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site:
        return fetch_site.strip().lower() in OWN_FETCH_SITES
    host = (request.headers.get("host") or "").strip().lower()
    if not host:
        return False
    for name in ("origin", "referer"):
        value = request.headers.get(name)
        if value:
            try:
                return urlsplit(value.strip()).netloc.lower() == host
            except ValueError:
                return False
    return False


def bucket_for(
    request: Request, public: SlidingWindowLimiter, site: Optional[SlidingWindowLimiter]
) -> SlidingWindowLimiter:
    """Which limit a request counts against: the site's own pages' for an
    undocumented endpoint asked from one of them, the public one otherwise."""
    if site is not None and not is_public_path(request.url.path) and from_own_pages(request):
        return site
    return public


def build_middleware(
    limiter: SlidingWindowLimiter,
    path_prefix: str = "/api/",
    site_limiter: Optional[SlidingWindowLimiter] = None,
):
    """ASGI middleware limiting only the API surface, not the pages or media.

    ``limiter`` is the public, documented limit; ``site_limiter`` the higher
    one for the site's own pages (see ``bucket_for``). Without it every /api/
    call counts against the public limit, as before. A site limiter whose
    ``limit`` is 0 or less is no limit at all."""

    async def middleware(request: Request, call_next):
        if not request.url.path.startswith(path_prefix):
            return await call_next(request)

        limiter_here = bucket_for(request, limiter, site_limiter)
        if limiter_here is site_limiter and limiter_here.limit <= 0:
            return await call_next(request)
        allowed, remaining, retry_after = limiter_here.check(client_key(request))
        if not allowed:
            # The hash, not the address: this line is the one piece of the
            # system that would otherwise write a visitor's IP to disk, and
            # nothing here is meant to. It still tells one persistent offender
            # apart from a crowd, which is all it was for.
            logger.info(
                "Rate limit hit by client %s on %s",
                anonymised(client_key(request))[:8],
                request.url.path,
            )
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. The data is cached; please poll less often.",
                    "retry_after_seconds": retry_after,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limiter_here.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limiter_here.limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    return middleware
