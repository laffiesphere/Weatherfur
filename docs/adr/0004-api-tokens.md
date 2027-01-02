# ADR 0004: API tokens are random keys, and we keep only their hash

- Status: proposed
- Date: 2027-01-02
- Decided by: the maintainer

## Problem

Developers with an approved request get a higher limit in the API. The server must know
who asks. The format of a token and its place in a request are hard to change later,
because other people's programs depend on them.

## Decision

- A token is `wf_` and 32 random bytes as text. The start makes a leaked token easy to
  find.
- A program sends it in the header `Authorization: Bearer ...`.
- The admin database keeps a SHA-256 hash, the name, the purpose, the limit, and the
  count for each of the last 30 days. It does not keep the token or a caller's address.
- The developer's email address is encrypted, as for the applications of cons
  (`app/signup/vault.py`).
- A token has no end date. An admin can stop it at any time.

## Options

| Option | Good | Bad |
|---|---|---|
| **Random key, hash in the database** | Simple. Stops at once. A stolen database gives no tokens. | One look into the database for each request. A short memory makes this cheap. |
| Signed token (JWT) | No look into the database | Cannot be stopped without a list, and we need the count in any case. |
| Token in the address (`?key=`) | Easy to try in a browser | Addresses end up in logs and in shared links. |
| Limit at Cloudflare only | No code | Self-hosted instances do not have it, and it has no overview in the admin. |

## Results

- A program in a browser shows its token to all readers. The API page tells developers to
  keep the token on a server.
- An instance with several server processes must count in the database, not in memory.
- To go back, remove the check. Requests with a token then get the limit without one.
