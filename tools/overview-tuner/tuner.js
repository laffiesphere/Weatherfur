/* The overview tuner: sliders on the right, the site's own map on the left.

   A setting is one value in `config` (the shape of build.py's current()).
   resolve() turns it into what app/maps.py puts in a field's header, and
   fieldlayer.js paints from that header as it does on the site.
   The result is only what differs from the site: {"overview": 2,
   "changes": {"temperature.alpha": 0.6}}. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const NOW = TUNER.current;
  // One up whenever the site's own look changes: a result only makes sense on
  // the look it was made from. 2: the owner's settings of 2026-12-26.
  const ROUND = 2;
  const KEEP = `weatherfur.overview-tuner.${ROUND}`;
  const copy = (v) => JSON.parse(JSON.stringify(v));
  const get = (from, path) => path.split('.').reduce((o, k) => (o === undefined || o === null ? undefined : o[k]), from);
  function put(into, path, value) {
    const keys = path.split('.');
    const last = keys.pop();
    keys.reduce((o, k) => o[k], into)[last] = value;
  }

  const EDGES = { rain: TUNER.rain_edges, snow: TUNER.snow_edges };
  const { rgb } = TUNE_RESOLVE;
  /** The settings into the field on show, and the key under the map. */
  function apply(c) {
    TUNE_RESOLVE.apply(field, c, NOW, EDGES);
    legend(field.header.paint, c);
  }

  let config = copy(NOW);
  let field = null;
  let control = null;
  let map = null;
  let fence = null;
  let dot = null;
  let comparing = false;

  /* ------------------------------------------------------------ the key */

  function legend(paint, c) {
    const host = $('legend');
    host.textContent = '';
    const paper = rgb(c.paper);
    const row = (name, set, words) => {
      const label = document.createElement('span');
      label.textContent = name;
      const cells = document.createElement('div');
      cells.className = 'cells';
      set.colors.forEach((col, i) => {
        const cell = document.createElement('span');
        const a = col[3] / 255;
        cell.style.background = `rgb(${paper.map((p, k) => Math.round(col[k] * a + p * (1 - a))).join(', ')})`;
        cell.textContent = words(i);
        cells.append(cell);
      });
      host.append(label, cells);
    };
    if (c.temperature.show) row('°C', paint.temperature, (i) => (paint.temperature.colors.length <= 30 ? paint.temperature.edges[i] : ''));
    if (c.clouds.show) row('Cloud', paint.clouds, (i) => `from ${c.clouds.from_eighths[i]}/8`);
    if (c.precip.show) {
      const mm = (set) => (i) => +(set.edges[i] + 0.05).toFixed(2);
      row('Rain mm/h', paint.precip.rain, mm(paint.precip.rain));
      row('Snow mm/h', paint.precip.snow_bands, mm(paint.precip.snow_bands));
    }
  }

  /* ------------------------------------------------------ the controls */

  const pct = (v) => `${Math.round(v * 100)} %`;
  const px = (v) => `${+v.toFixed(1)} px`;
  const km = (v) => `${v} km`;
  const range = (path, label, min, max, step, say) => ({ path, label, min, max, step, say });
  const pick = (path, label, options) => ({ path, label, options });
  const colour = (path, label) => ({ path, label, colour: true });
  const tick = (path, label) => ({ path, label, tick: true });
  const swatches = (path, names) => ({ path, names });

  const lineControls = (key, unit, steps) => [
    colour(`${key}.ink`, 'Colour'),
    range(`${key}.width`, 'Thickness', 0.4, 4, 0.1, px),
    pick(`${key}.step`, 'A line every', steps.map((s) => [s, `${s} ${unit}`])),
    tick(`${key}.dash`, 'Dashed'),
    range(`${key}.halo_alpha`, 'Rim strength', 0, 1, 0.02, pct),
    colour(`${key}.halo`, 'Rim colour'),
    range(`${key}.halo_width`, 'Rim width', 0.4, 5, 0.2, px),
    range(`${key}.smooth_km`, 'Smoothing', 0, 150, 5, km),
    pick(`${key}.label_every`, 'Numbers on', [[0, 'no line'], [1, 'every line'], [2, 'every 2nd line'], [3, 'every 3rd line']]),
    range(`${key}.label_size`, 'Number size', 8, 18, 1, px),
    range(`${key}.label_cell`, 'Number spacing', 120, 600, 20, px),
  ];

  const GROUPS = [
    ['temperature', 'Temperature', [
      range('temperature.alpha', 'Opacity', 0, 1, 0.02, pct),
      range('temperature.saturation', 'Saturation', 0, 1.6, 0.05, pct),
      range('temperature.lightness', 'Lighter / darker', -0.5, 0.7, 0.02, (v) => `${v > 0 ? '+' : ''}${Math.round(v * 100)}`),
      pick('temperature.step', 'Steps of', [1, 2, 3, 4, 5].map((s) => [s, `${s} °C`])),
      swatches('temperature.stops', NOW.temperature.stops.map((s) => `${s[0]}°`)),
    ]],
    ['clouds', 'Clouds', [
      ...['Light', 'Medium', 'Overcast'].flatMap((name, i) => [
        range(`clouds.alphas.${i}`, `${name}: opacity`, 0, 1, 0.02, pct),
        range(`clouds.from_eighths.${i}`, `${name}: from`, 1, 8, 1, (v) => `${v}/8`),
        colour(`clouds.colours.${i}`, `${name}: colour`),
      ]),
    ]],
    ['precip', 'Rain and snow', [
      range('precip.rain_alpha', 'Rain opacity', 0, 1, 0.02, pct),
      range('precip.snow_alpha', 'Snow opacity', 0, 1, 0.02, pct),
      pick('precip.from_mm', 'Shown from', [0.1, 0.2, 0.3, 0.5, 1].map((s) => [s, `${s} mm/h`])),
      swatches('precip.rain_colours', TUNER.rain_edges.slice(0, -1).map((e) => `${e}`)),
      swatches('precip.snow_colours', TUNER.snow_edges.slice(0, -1).map((e) => `${e}`)),
    ]],
    ['isobars', 'Isobars', lineControls('isobars', 'hPa', [2, 4, 5, 8, 10])],
    ['heights', '500 hPa lines', lineControls('heights', 'gpdm', [2, 4, 6, 8, 12])],
    ['centres', 'H and L', [
      range('centres.size', 'Size', 14, 60, 1, px),
      colour('centres.high', 'High'),
      colour('centres.low', 'Low'),
    ]],
    ['borders', 'Coasts, borders, paper', [
      colour('borders.ink', 'Line colour'),
      range('borders.alpha', 'Line opacity', 0, 1, 0.02, pct),
      range('borders.width', 'Line thickness', 0.3, 3, 0.1, px),
      range('borders.halo_alpha', 'White rim', 0, 1, 0.05, pct),
      colour('paper', 'Paper'),
    ]],
  ];

  const refreshers = [];

  function input(type, set) {
    const el = document.createElement('input');
    el.type = type;
    el.addEventListener('input', () => { set(el); changed(); });
    return el;
  }

  function build(c) {
    if (c.names) {
      const host = document.createElement('div');
      host.className = 'swatches';
      c.names.forEach((name, i) => {
        // Temperature stops are [°C, colour], the others only the colour.
        const path = Array.isArray(get(NOW, c.path)[i]) ? `${c.path}.${i}.1` : `${c.path}.${i}`;
        const label = document.createElement('label');
        const el = input('color', () => put(config, path, el.value));
        refreshers.push(() => { el.value = get(config, path); });
        label.append(el, name);
        host.append(label);
      });
      return host;
    }
    const row = document.createElement('label');
    row.className = 'ctl';
    const name = document.createElement('span');
    name.textContent = c.label;
    row.append(name);
    if (c.options) {
      const el = document.createElement('select');
      for (const [value, text] of c.options) el.add(new Option(text, value));
      el.addEventListener('input', () => { put(config, c.path, Number(el.value)); changed(); });
      refreshers.push(() => { el.value = String(get(config, c.path)); });
      row.append(el);
    } else if (c.colour) {
      const el = input('color', () => put(config, c.path, el.value));
      refreshers.push(() => { el.value = get(config, c.path); });
      row.append(el);
    } else if (c.tick) {
      const el = input('checkbox', () => put(config, c.path, el.checked));
      refreshers.push(() => { el.checked = get(config, c.path); });
      row.append(el);
    } else {
      const out = document.createElement('output');
      const el = input('range', () => put(config, c.path, Number(el.value)));
      Object.assign(el, { min: c.min, max: c.max, step: c.step });
      refreshers.push(() => {
        el.value = get(config, c.path);
        out.textContent = c.say(get(config, c.path));
      });
      row.append(el, out);
    }
    return row;
  }

  function buildControls() {
    GROUPS.forEach(([key, title, controls], index) => {
      const group = document.createElement('details');
      group.open = index < 3;
      const head = document.createElement('summary');
      head.append(title);
      if ('show' in NOW[key]) {
        const label = document.createElement('label');
        const el = input('checkbox', () => put(config, `${key}.show`, el.checked));
        refreshers.push(() => { el.checked = config[key].show; });
        label.append(el, ' show');
        head.append(label);
      }
      group.append(head, ...controls.map(build));
      $('controls').append(group);
    });
  }

  /* ------------------------------------------------ result and presets */

  /** Every setting that differs, by path; the numbered ones one by one. */
  function changes() {
    const out = {};
    const walk = (now, own, path) => {
      if (now !== null && typeof now === 'object') {
        for (const k of Object.keys(now)) walk(now[k], own[k], path ? `${path}.${k}` : k);
      } else if (now !== own) out[path] = own;
    };
    walk(NOW, config, '');
    return out;
  }

  /** Only paths the tuner knows, of the kind it has there. */
  function withChanges(list) {
    const next = copy(NOW);
    const unknown = [];
    for (const [path, value] of Object.entries(list || {})) {
      const was = get(NOW, path);
      const fits = typeof value === typeof was && typeof was !== 'object'
        && (typeof was !== 'string' || /^#[0-9a-f]{6}$/i.test(value));
      if (fits) put(next, path, value);
      else unknown.push(path);
    }
    return { next, unknown };
  }

  const PRESETS = [
    ['Now in the code', {}],
    ['Thinner clouds', { 'clouds.alphas.0': 0.4, 'clouds.alphas.1': 0.55, 'clouds.alphas.2': 0.65 }],
    ['Calmer lines', {
      'isobars.ink': '#2a3240', 'isobars.width': 1, 'isobars.halo': '#ffffff', 'isobars.halo_alpha': 0.4,
      'heights.dash': true, 'heights.width': 1.4, 'heights.step': 8, 'heights.label_every': 1,
    }],
  ];

  function paint() {
    if (!control || !field) return;
    apply(comparing ? NOW : config);
    control.redraw();
  }

  function changed() {
    for (const refresh of refreshers) refresh();
    const list = changes();
    const count = Object.keys(list).length;
    $('count').textContent = count ? `${count} setting${count === 1 ? '' : 's'} changed` : 'Nothing changed yet';
    $('result').value = JSON.stringify({ overview: ROUND, changes: list });
    $('said').textContent = '';
    try { localStorage.setItem(KEEP, $('result').value); } catch (e) { /* no storage here */ }
    paint();
  }

  /** Take a result's text as the settings; false if it is not one. */
  function take(text) {
    let got = null;
    try { got = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)); } catch (e) { return false; }
    if (!got || got.overview !== ROUND || typeof got.changes !== 'object') return false;
    const { next, unknown } = withChanges(got.changes);
    config = next;
    changed();
    if (unknown.length) $('said').textContent = `Not understood: ${unknown.join(', ')}`;
    return true;
  }

  function buttons() {
    for (const [name, list] of PRESETS) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = name;
      b.addEventListener('click', () => { config = withChanges(list).next; changed(); });
      $('presets').append(b);
    }
    $('reset').addEventListener('click', () => { config = copy(NOW); changed(); });
    $('load').addEventListener('click', () => {
      if (!take($('result').value)) $('said').textContent = 'That is not a result from this page, or from before the last change of the look.';
      else if (!$('said').textContent) $('said').textContent = 'Loaded.';
    });
    $('copy').addEventListener('click', async () => {
      const box = $('result');
      let ok = false;
      try {
        await navigator.clipboard.writeText(box.value);
        ok = true;
      } catch (e) {
        box.select();
        ok = Boolean(document.execCommand) && document.execCommand('copy');
      }
      $('said').textContent = ok ? 'Copied. Paste it into the thread.' : 'Copying is blocked here: select the text and copy it.';
    });
    const hold = (on) => () => { if (comparing !== on) { comparing = on; paint(); } };
    const compare = $('compare');
    compare.addEventListener('pointerdown', hold(true));
    for (const type of ['pointerup', 'pointercancel', 'pointerleave', 'blur']) compare.addEventListener(type, hold(false));
    compare.addEventListener('keydown', (e) => { if (e.key === ' ' || e.key === 'Enter') hold(true)(); });
    compare.addEventListener('keyup', hold(false));
    compare.addEventListener('contextmenu', (e) => e.preventDefault());
    $('size').addEventListener('change', () => {
      $('frame').style.width = $('size').value ? `${$('size').value}px` : '';
      map.invalidateSize();
    });
    $('sample').addEventListener('change', () => show($('sample').value));
  }

  /* ------------------------------------------------------------ the map */

  // One map for all of them: the fence reads the place each time it goes home.
  const at = { latitude: 0, longitude: 0 };
  let shown = '';

  function ensureMap() {
    if (map) return;
    map = L.map($('map'), { scrollWheelZoom: true, zoomSnap: 0, attributionControl: true });
    fence = FW_MAPFENCE.keep(map, at);
  }

  async function show(id) {
    shown = id;
    const sample = TUNER.samples.find((s) => s.id === id);
    const [south, west, north, east] = sample.bbox;
    at.latitude = sample.lat;
    at.longitude = sample.lon;
    ensureMap();
    fence.box([[south, west], [north, east]], false);
    if (!control) {
      FW_EUROPE.addTo(map, { cities: true, land: false });
      map.attributionControl.addAttribution(`${FW_EUROPE.ATTRIBUTION}, model data: DWD, NOAA via Open-Meteo`);
      dot = FW_FIELD.place(map, sample.lat, sample.lon);
      control = FW_FIELD.create(map, { label: () => 'Overview' });
    }
    dot.setLatLng([sample.lat, sample.lon]);
    const url = `sample:${id}`;
    const got = await FW_FIELD.load(url);
    if (shown !== id) return; // another one was picked meanwhile
    field = got;
    apply(comparing ? NOW : config);
    control.show(url); // the same field, from the cache
  }

  for (const s of TUNER.samples) $('sample').add(new Option(s.name, s.id));
  buildControls();
  buttons();
  let kept = '';
  try { kept = localStorage.getItem(KEEP) || ''; } catch (e) { /* no storage here */ }
  if (!kept || !take(kept)) changed();
  show(TUNER.samples[0].id).catch((e) => { $('said').textContent = `The map did not load: ${e.message}`; });
})();
