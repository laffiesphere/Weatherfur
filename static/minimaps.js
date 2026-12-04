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

  function base(part, zoom) {
    const where = state.given.data.location;
    const map = L.map(part.view, STILL).setView([where.latitude, where.longitude], zoom);
    part.map = map;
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
      base(part, 7);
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
    if (!part.map) base(part, 5.5);
    const now = Date.now();
    const time = model.times.reduce((a, b) => (Math.abs(hourOf(b) - now) < Math.abs(hourOf(a) - now) ? b : a));
    part.credit = model.attribution || model.name;
    const q = new URLSearchParams({ model: model.id, kind, time, event: state.slug });
    return part.ground.show(`/api/map.field?${q}`).then(() => {
      part.time.textContent = EFW_I18N.time(hourOf(time));
    });
  }

  /* ---------- what the stations measure ---------- */

  /** The stations whose numbers fit beside each other, the nearest first, off
      the map's name in the corner. */
  function apart(map, list) {
    const size = map.getSize();
    const taken = [];
    return list.filter((s) => {
      const p = map.latLngToContainerPoint([s.lat, s.lon]);
      if (p.x < 20 || p.y < 14 || p.x > size.x - 20 || p.y > size.y - 14) return false;
      if (p.y > size.y - 52 && p.x < 205) return false;
      if (taken.some((q) => Math.abs(p.x - q.x) < 42 && Math.abs(p.y - q.y) < 25)) return false;
      taken.push(p);
      return true;
    });
  }

  function stations(part) {
    return fetch(`/api/stations?event=${encodeURIComponent(state.slug)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`stations ${r.status}`))))
      .then((body) => {
        const list = body.stations || [];
        part.node.hidden = list.length < 2; // one number is not a map
        if (part.node.hidden) return;
        if (!part.map) base(part, 8);
        if (part.marks) part.marks.remove();
        part.map.fitBounds(L.latLngBounds(list.slice(0, 8).map((s) => [s.lat, s.lon])), { padding: [30, 34], maxZoom: 10, animate: false });
        part.marks = L.layerGroup(apart(part.map, list).map((s) => L.marker([s.lat, s.lon], {
          interactive: false,
          icon: L.divIcon({
            className: 'mini-station',
            iconSize: null,
            html: `<b style="--c:${EFW.tempColor(s.temperature)}">${EFW_I18N.tempShort(s.temperature)}</b>`,
          }),
        }))).addTo(part.map);
        const newest = Math.max(...list.map((s) => Date.parse(s.time)));
        part.time.textContent = EFW_I18N.time(new Date(newest));
        const names = { dwd: 'Deutscher Wetterdienst', noaa: 'NOAA aviationweather.gov' };
        part.credit = Object.keys(names).filter((k) => list.some((s) => s.source === k)).map((k) => names[k]).join(', ');
      });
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
      mine.credit.textContent = credits.filter((c, i) => credits.indexOf(c) === i).join(' · ').replace(/<[^>]+>/g, '');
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
