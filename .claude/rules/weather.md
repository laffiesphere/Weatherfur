---
paths:
  - "app/{fsi,verdict,meteo,weather_codes,allergy,service,point,observing,measurements,outages,warnfeed,freshness}.py"
  - "static/{chart,suit,sun,bring,warncard,longrange,regimes,climate,climdiagram}.*"
---

# Weather and score

- `fsi.py` works out the score, `verdict.py` the headline, `service.py` puts the
  answer of `/api/summary` together. `observing.py` chooses the station for "Right now".
- Traps:
  - The full-suit score is guarded by tests. A change to it needs a reason and a test.
  - A METAR report has no rain amount, so it never fills past hours.
- Tests: `tests/test_fsi.py`, `tests/test_verdict.py`, `tests/test_api.py`,
  `tests/test_now_and_nights.py`, `tests/test_climate.py`, `tests/test_longrange.py`.
- More: `docs/ARCHITECTURE.md`, "A change in the index" and "Right now".
