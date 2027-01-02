---
paths:
  - "app/admin.py"
  - "app/admin_ui/**"
---

# Admin

- `admin.py` is the API under `/admin/api`. The page is `app/admin_ui/admin.html` with one
  `admin-*.js` file for each section. `admin-core.js` comes first.
- Traps:
  - The admin answers only from the home network or through Cloudflare Access. Its files
    are not in `static/`, so that the public site cannot serve them.
  - A new file needs a line in `ADMIN_ASSETS` in `app/main.py`.
  - Each write needs the header `X-FW-Request: 1` (`app/auth.py`).
- Tests: `tests/test_admin.py`, `tests/test_access.py`, `tests/test_switches.py`.
- More: `docs/ARCHITECTURE.md`, "Admin".
