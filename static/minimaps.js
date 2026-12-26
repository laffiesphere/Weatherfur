/* Three small maps under the event's forecast (2026-12-04): the radar with the
   lightning, the model's clouds and rain, what the stations around measure.

   Still pictures to look at, not to move: a click opens the full map. They use
   the same layers as the full maps (fieldlayer.js, lightning.js) and nothing is
   fetched until they are scrolled into view. The land is our own outline, so
   there are no basemap tiles to load.

   FW_MINIMAPS.render(host, { data, offer, paths, open })
     offer   /api/maps, once known
     paths   the addresses of the full maps { radar, maps }
     open    open(name) shows a full map without leaving the page

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_MINIMAPS = (function () {
  'use strict';

  const T = (key, vars) => EFW_I18N.T(key, vars);
  const STILL = {
    zoomControl: false, attributionControl: false, dragging: false, touchZoom: false, scrollWheelZoom: false,
    doubleClickZoom: false, boxZoom: false, keyboard: false, tap: false, zoomAnimation: false, fadeAnimation: false,
    zoomSnap: 0.25,
  };

  let state = null; // { slug, host, given, tiles, seen }

  function el(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content != null) node.textContent = content;
    return node;
  }

  function tile(name, path) {
    const node = el(path ? 'a' : 'div', `mini-map is-${name}`);
    if (path) {
      node.href = path;
      node.addEventListener('click', (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
        event.preventDefault();
        state.given.open(name);
      });
    }
    const view = el('div', 'mini-map-view');
    view.setAttribute('aria-hidden', 'true');
    const foot = el('span', 'mini-map-name');
    foot.append(el('b', null, T(`mini.${name}`)), el('small', 'mini-map-time'));
    node.append(view, foot);
    return { name, node, view, time: foot.lastChild, credit: '' };
  }

  function base(part, zoom, view) {
    const where = state.given.data.location;
    const map = L.map(part.view, STILL).setView([where.latitude, where.longitude], zoom);
    part.map = map;
    // Nothing past the data's edge here either (mapfence.js).
    if (view) {
      part.fence = FW_MAPFENCE.keep(map, { latitude: where.latitude, longitude: where.longitude, zoom });
      part.fence.set(view);
    }
    part.ground = FW_FIELD.create(map, { readout: false, lines: false });
    L.circleMarker([where.latitude, where.longitude], {
      radius: 5, color: '#f13ca3', weight: 2, fillColor: '#fff', fillOpacity: 1, interactive: false,
    }).addTo(map);
    return map;
  }

  /* ---------- the radar, with the lightning ---------- */

  function radar(part) {
    const info = state.given.data.radar || {};
    const source = (info.sources || []).find((s) => s.id === info.default) || (info.sources || [])[0];
    if (!part.map) {
      const v = source.view || source.bounds;
      base(part, 7, v && [[v[0], v[1]], [v[2], v[3]]]);
      if (info.lightning && window.FW_LIGHTNING) {
        part.lightning = FW_LIGHTNING.layer(part.map, info.lightning, () => {});
        part.lightning.show();
      }
    } else if (part.lightning) {
      part.lightning.refresh();
    }
    part.credit = [source.attribution, info.lightning && info.lightning.attribution].filter(Boolean).join(', ');
    const stamp = Math.floor(Date.now() / ((source.refresh_seconds || 240) * 1000));
    if (source.kind === 'wms') {
      if (part.layer) part.layer.setParams({ _t: stamp });
      else {
        part.layer = L.tileLayer.wms(source.url, {
          layers: source.layer, format: 'image/png', transparent: true, version: '1.3.0', opacity: 0.85, _t: stamp,
        }).addTo(part.map);
      }
      part.time.textContent = EFW_I18N.time(new Date());
      return Promise.resolve();
    }
    return fetch(source.info).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`radar ${r.status}`)))).then((scan) => {
      const b = source.bounds;
      if (part.layer) part.layer.setUrl(scan.tiles);
      else {
        part.layer = L.tileLayer(scan.tiles, {
          minNativeZoom: source.min_zoom, maxNativeZoom: source.max_zoom, bounds: L.latLngBounds([b[0], b[1]], [b[2], b[3]]), opacity: 0.9,
        }).addTo(part.map);
      }
      part.time.textContent = EFW_I18N.time(new Date(scan.valid));
    });
  }

  /* ---------- the model's clouds and rain, for the hour we are in ---------- */

  function modelOf(offer) {
    const able = ((offer && offer.models) || []).filter((m) => (m.kinds || []).length && (m.times || []).length && m.covers !== 'none');
    return able.find((m) => m.id === offer.default_model) || able[0] || null;
  }

  const hourOf = (t) => new Date(Date.UTC(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10), +t.slice(11, 13), +t.slice(13, 15)));

  function maps(part) {
    const model = modelOf(state.given.offer);
    const kind = model.kinds.indexOf('clouds') >= 0 ? 'clouds' : model.kinds[0];
    const b = ((state.given.offer.kinds || {})[kind] || {}).bbox || state.given.offer.bbox;
    if (!part.map) base(part, 5.5, b && [[b.min_lat, b.min_lon], [b.max_lat, b.max_lon]]);
    const now = Date.now();
    const time = model.times.reduce((a, b) => (Math.abs(hourOf(b) - now) < Math.abs(hourOf(a) - now) ? b : a));
    part.credit = model.attribution || model.name;
    const q = new URLSearchParams({ model: model.id, kind, time, event: state.slug });
    return part.ground.show(`/api/map.field?${q}`).then((field) => {
      if (model.covers === 'part' && part.fence) part.fence.field(field);
      part.time.textContent = EFW_I18N.time(hourOf(time));
    });
  }

  /* ---------- what the stations measure ---------- */

  /* Each station as a small card (2026-12-07, the user): the temperature on
     its colour, the wind as an arrow blowing the way it blows with its speed,
     the dew point, the last hour's rain. Only as many as fit the frame whole,
     the nearest first: a card cut by the edge or lying on another is left
     out rather than squeezed. */
  const CARD = { w: 120, h: 40, gap: 6 }; // a card's size, measured again before each layout (fit)
  const CALM_KMH = 1;

  const ARROW = '<svg class="ms-arrow" viewBox="-6 -7 12 14" aria-hidden="true" style="transform:rotate({deg}deg)"><path d="M0 6.5V-4M-3.6-1.6 0-5.6l3.6 4"/></svg>';

  function cardHtml(s) {
    const parts = [`<b class="ms-temp">${EFW_I18N.tempShort(s.temperature)}</b>`];
    const speed = s.wind_speed_kmh;
    if (speed !== null && speed !== undefined) {
      if (speed < CALM_KMH) parts.push(`<span class="ms-wind">${T('mini.calm')}</span>`);
      else {
        // The weather's "from" turned round: the arrow points where it blows.
        const turn = s.wind_direction === null || s.wind_direction === undefined ? '' : ARROW.replace('{deg}', String((s.wind_direction + 180) % 360));
        parts.push(`<span class="ms-wind">${turn}${EFW_I18N.wind(speed)}</span>`);
      }
    }
    if (s.dewpoint !== null && s.dewpoint !== undefined) parts.push(`<span class="ms-dew">${T('mini.dew', { t: EFW_I18N.tempShort(s.dewpoint) })}</span>`);
    if (s.rain_1h !== null && s.rain_1h !== undefined) parts.push(`<span class="ms-rain${s.rain_1h > 0 ? ' is-wet' : ''}">${EFW_I18N.rain(s.rain_1h)}</span>`);
    return `<span class="ms-card" style="--c:${EFW.tempColor(s.temperature)}">${parts.join('')}</span>`;
  }

  /** How many cards the tile has room for. */
  function room(map) {
    const size = map.getSize();
    return Math.max(1, Math.min(6, Math.floor((size.x * size.y) / (CARD.w * CARD.h * 2.4))));
  }

  /** The stations whose cards fit whole, apart from each other, off the
      event's dot and off the map's name in the corner; the nearest first. */
  function apart(map, list, label) {
    const size = map.getSize();
    const where = state.given.data.location;
    const dot = map.latLngToContainerPoint([where.latitude, where.longitude]);
    const hits = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
    const taken = [{ x0: dot.x - 8, y0: dot.y - 8, x1: dot.x + 8, y1: dot.y + 8 }];
    const most = room(map);
    const out = [];
    for (const s of list) {
      if (out.length >= most) break;
      const p = map.latLngToContainerPoint([s.lat, s.lon]);
      const box = { x0: p.x - CARD.w / 2, y0: p.y - CARD.h / 2, x1: p.x + CARD.w / 2, y1: p.y + CARD.h / 2 };
      if (box.x0 < 4 || box.y0 < 4 || box.x1 > size.x - 4 || box.y1 > size.y - 4) continue;
      const grown = { x0: box.x0 - CARD.gap, y0: box.y0 - CARD.gap, x1: box.x1 + CARD.gap, y1: box.y1 + CARD.gap };
      if (hits(grown, label) || taken.some((t) => hits(grown, t))) continue;
      taken.push(box);
      out.push(s);
    }
    return out;
  }

  /** The size of the largest of these cards as the page draws them (units
      and language change it): drawn out of sight in the tile, then gone. */
  function fit(part, list) {
    const probe = el('div', 'mini-station');
    probe.style.cssText = 'position:absolute;left:0;top:0;visibility:hidden;pointer-events:none';
    probe.innerHTML = list.slice(0, 8).map(cardHtml).join('');
    part.view.append(probe);
    let w = 0;
    let h = 0;
    for (const card of probe.children) {
      w = Math.max(w, card.offsetWidth);
      h = Math.max(h, card.offsetHeight);
    }
    probe.remove();
    if (w && h) {
      CARD.w = w;
      CARD.h = h;
    }
  }

  /** Around the event, as close as still lets the most cards stand apart:
      stations a few kilometres from each other need a wider view. */
  function frame(part, list) {
    const map = part.map;
    fit(part, list);
    const where = state.given.data.location;
    const centre = [where.latitude, where.longitude];
    const view = map.getContainer().getBoundingClientRect();
    const name = part.node.querySelector('.mini-map-name').getBoundingClientRect();
    const label = { x0: name.left - view.left - 4, y0: name.top - view.top - 4, x1: name.right - view.left + 4, y1: name.bottom - view.top + 4 };
    const want = Math.min(room(map), list.length);
    let best = null;
    for (let zoom = 10; zoom >= 5.5; zoom -= 0.5) {
      map.setView(centre, zoom, { animate: false });
      const shown = apart(map, list, label);
      if (!best || shown.length > best.shown.length) best = { zoom, shown };
      if (shown.length >= want) break;
    }
    map.setView(centre, best.zoom, { animate: false });
    return best.shown;
  }

  function stations(part) {
    return fetch(`/api/stations?event=${encodeURIComponent(state.slug)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`stations ${r.status}`))))
      .then((body) => {
        const list = body.stations || [];
        part.node.hidden = !list.length;
        if (part.node.hidden) return;
        if (!part.map) base(part, 8);
        if (part.marks) part.marks.remove();
        const shown = frame(part, list);
        part.marks = L.layerGroup(shown.map((s) => L.marker([s.lat, s.lon], {
          interactive: false,
          icon: L.divIcon({ className: 'mini-station', iconSize: null, html: cardHtml(s) }),
        }))).addTo(part.map);
        const newest = Math.max(...(shown.length ? shown : list).map((s) => Date.parse(s.time)));
        part.time.textContent = EFW_I18N.time(new Date(newest));
        const names = { dwd: 'Deutscher Wetterdienst', noaa: 'NOAA aviationweather.gov' };
        part.credit = Object.keys(names).filter((k) => shown.some((s) => s.source === k)).map((k) => names[k]).join(', ');
      });
  }

  /** A credit's words without its links' markup; nothing in it is loaded or run. */
  function plainText(markup) {
    return new DOMParser().parseFromString(markup, 'text/html').body.textContent;
  }

  const DRAW = { radar, maps, stations };

  function draw() {
    const work = state.tiles.map((part) => Promise.resolve()
      .then(() => DRAW[part.name](part))
      .catch((error) => {
        console.warn(`Weatherfur: small map ${part.name}`, error);
        if (!part.map) part.node.hidden = true; // never an empty frame
      }));
    const mine = state;
    Promise.all(work).then(() => {
      if (mine !== state) return;
      mine.host.hidden = mine.tiles.every((part) => part.node.hidden);
      const credits = mine.tiles.filter((part) => !part.node.hidden && part.credit).map((part) => part.credit);
      mine.credit.textContent = credits.filter((c, i) => credits.indexOf(c) === i).map(plainText).join(' · ');
    });
  }

  function render(host, given) {
    if (!host || !window.L || !window.FW_FIELD) return;
    const data = given.data;
    const slug = data.event && data.event.slug;
    const offer = given.offer;
    if (!slug || !offer) return; // again once the offer is known
    if (state && state.slug === slug && state.lang === EFW_I18N.getLang()) {
      state.given = given;
      // Moved to the other column, they are another size.
      for (const part of state.tiles) if (part.map) part.map.invalidateSize({ animate: false });
      if (state.seen) draw();
      return;
    }
    if (state) for (const part of state.tiles) if (part.map) part.map.remove();
    state = { slug, host, given, lang: EFW_I18N.getLang(), tiles: [], seen: false };
    if (offer.radar !== false && data.radar && (data.radar.sources || []).length) state.tiles.push(tile('radar', given.paths.radar));
    if (modelOf(offer)) state.tiles.push(tile('maps', given.paths.maps));
    state.tiles.push(tile('stations', ''));
    const grid = el('div', 'mini-maps-grid');
    for (const part of state.tiles) grid.append(part.node);
    state.credit = el('p', 'mini-maps-credit');
    host.textContent = '';
    host.append(grid, state.credit);
    host.hidden = false;
    const start = () => {
      state.seen = true;
      draw();
    };
    if (!window.IntersectionObserver) {
      start();
      return;
    }
    const mine = state;
    const watch = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      watch.disconnect();
      if (mine === state) start();
    }, { rootMargin: '120px' });
    watch.observe(host);
  }

  return { render };
})();
