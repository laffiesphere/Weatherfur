/* A map's credits on one quiet line under the map instead of in its corner
   (2026-11-29). Leaflet's own attribution control is kept and only moved, so
   every layer that brings a credit (the basemap, Natural Earth, the radar
   source, the DWD warnings) still adds and removes itself as it comes and
   goes. The full list with licences is at /attributions.

   FW_MAPCREDIT.below(map, container) -> the row element.
   ES2018 on purpose: see tests/test_frontend_syntax.py. */
(function () {
  'use strict';

  function say(key, fallback) {
    return window.EFW_I18N ? EFW_I18N.T(key) : fallback;
  }

  function below(map, container) {
    const control = map && map.attributionControl;
    if (!control || !container) return null;
    control.setPrefix(false); // Leaflet itself is credited on /attributions
    const row = document.createElement('div');
    row.className = 'map-credit';
    const label = document.createElement('span');
    label.className = 'map-credit-label';
    label.dataset.i18n = 'map.sources';
    label.textContent = say('map.sources', 'Sources');
    const more = document.createElement('a');
    more.className = 'map-credit-more';
    more.href = '/attributions';
    more.dataset.i18n = 'map.allCredits';
    more.textContent = say('map.allCredits', 'All attributions');
    row.append(label, control.getContainer(), more);
    // A model map (2026-12-04): at the foot of its card, after the legend and
    // the hours, out of the way of the map.
    const figure = container.closest && container.closest('.model-figure');
    const card = figure && figure.closest('.map-card');
    if (card) {
      row.classList.add('is-foot');
      card.append(row);
      return row;
    }
    // Under the map, after the two-finger hint when there is one.
    let after = container;
    const next = container.nextElementSibling;
    if (next && next.classList.contains('map-hint')) after = next;
    after.insertAdjacentElement('afterend', row);
    return row;
  }

  window.FW_MAPCREDIT = { below };
})();
