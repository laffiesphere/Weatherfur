---
paths:
  - "app/{events,places,placeinfo,look,profiles,instance,howdemo}.py"
  - "static/{index,app,evlook,overview,stillmap,world,stars,display,kiosk-layout,embed,widget,tips,mascot}.*"
---

# Cons: event pages, front page, kiosk, widget

- `events.py` holds the catalogue and the weather of each event. `look.py` gives an
  event its colours. `instance.py` holds the area and the models of this instance.
- Pages: `static/index.html` with `app.js` and `evlook.js` is the event page,
  `overview.*` the front page, `display.*` the kiosk, `embed.*` the widget.
- Traps:
  - `/e/<slug>`, `/display` and `/embed` are on printed QR codes and on other sites.
    Their addresses and parameters must stay.
  - `events.catalogue()` includes events of other instances. Use
    `events.local_catalogue()` for everything that downloads model data.
  - Kiosk blocks are known to the server and to `static/kiosk-layout.js` (ADR 0002).
- Tests: `tests/test_events.py`, `tests/test_event_api.py`, `tests/test_look.py`,
  `tests/test_instance_models.py`, `tests/test_kiosk_settings.py`.
