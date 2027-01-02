---
paths:
  - "app/{federation,hublink,verify,broadcast}.py"
  - "static/{verify,broadcast}.*"
---

# Hub: many instances, verified events, broadcast

- A hub reads each instance's `/api/v1/manifest` (`federation.py`). An instance sends
  nothing. `verify.py` gives the tick, `broadcast.py` the message to everybody.
- Traps:
  - Everything that the hub reads is hostile until it is checked. Read addresses only
    with `federation.fetch`.
  - The manifest is a contract with other instances. A new field is fine. A change of
    meaning needs a new `manifest_version`.
  - The admin side of the broadcast answers only from the home network.
- Tests: `tests/test_federation.py`, `tests/test_verify.py`, `tests/test_broadcast.py`.
- More: `docs/ARCHITECTURE.md`, "Hub and federation".
