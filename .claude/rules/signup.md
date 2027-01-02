---
paths:
  - "app/{applications,applinks,applook,letters,mail,vault,discord_connect}.py"
  - "static/{add-event,add-discord,my-event,coords}.*"
---

# Applications: a con asks to be listed

- `/add-event` is the form, and with a key in the address the con's own page
  (`static/my-event.js`). `applications.py` holds both sides, the con's and the admin's.
- Traps:
  - Strangers write here. Nothing is public before the admin approves it.
  - The key stays in the address after `#`. The server keeps only its hash.
  - Email addresses are encrypted (`vault.py`, key from `auth.json`). Never log one.
  - A letter carries no text of the applicant except a plain name.
- Tests: `tests/test_applications.py`, `tests/test_discord_connect.py`.
- More: `docs/ARCHITECTURE.md`, "Admin", from "Applications" on.
