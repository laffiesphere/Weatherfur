"""API tokens: a higher daily limit for developers an admin approved
(spec 2027-01-02-api-limits-and-tokens, ADR 0004).

``tokens`` makes, finds and changes the keys; ``usage`` counts their requests.
The limit middleware (``app/ratelimit.py``) is the only caller on the request
path.
"""
