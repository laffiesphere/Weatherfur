# The mascot page (removed 2026-12-20)

The page `/mascot` (first called Fanart): reference sheets, shared art with an
edit token, and the team's check in the admin. The owner took it off the site.
Nothing here is loaded. The mascot drawing on the forecast card is a different
thing and stays (`static/mascot.js`).

Where the files were: `app/fanart.py`, `app/admin_ui/fanart.js` (here `admin-fanart.js`),
`static/fanart.html`, `.css`, `.js`, `tests/test_fanart.py` (here `fanart_tests.py`).
The tables `fanart_refs` and `fanart_pieces` in `admin.sqlite` are left as they
are, and `app/content.py` still keeps their pictures.
