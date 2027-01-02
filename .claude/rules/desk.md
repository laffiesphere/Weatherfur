---
paths:
  - "app/{furcasters,furcards,forecasts,contacts,permissions,second}.py"
  - "static/{furcaster,furcaster-cards,furcasters,furcards,desk*,askcard,forecastcard}.*"
---

# Furcaster desk

- The desk is `/furcaster`: `static/furcaster.html` and the `static/desk-*.js` files, one for each
  part. `static/desk-core.js` comes first and explains the others.
- Server: `furcasters.py` (advisories), `forecasts.py` (signed texts), `contacts.py`,
  `furcards.py` (profiles), `permissions.py` (what a role may do), `second.py` (code).
- Traps:
  - The server decides the signature and the rights, never the browser. Each write asks
    `permissions.require`.
  - Changes to an advisory can need a second factor: see `furcasters._may`.
  - In Japan, mainland China and Taiwan, forecasts in own words are not allowed.
  - Furcasters give advisories, not warnings.
- Tests: `tests/test_forecasts.py`, `tests/test_permissions.py`, `tests/test_second.py`,
  `tests/test_signatures.py`, `tests/test_warnfeed.py`.
- More: `docs/ARCHITECTURE.md`, "Admin", from "Furcaster warnings" on.
