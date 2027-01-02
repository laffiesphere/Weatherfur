/* The map tuner: sliders on the right, the site's own map on the left.

   `config` holds every map's settings by map (the shape of build.py's
   current()); "all" is what all maps share. resolve.js turns them into what
   app/mapping/maps.py puts in a field's header, and fieldlayer.js paints from that
   header as it does on the site.
   The result is only what differs from the site: {"maps": 4,
   "changes": {"wind.colours.opacity": 0.6}}. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const NOW = TUNER.current;
  // One up whenever the site's own look changes: a result only makes sense on
  // the look it was made from. 2: the owner's overview of 2026-12-26, with the
  // overview alone. 3: the same look, all maps.
  // 4: the owner's cloud layers of 2026-12-27.
  const ROUND = 4;
  const KEEP = `weatherfur.map-tuner.${ROUND}`;
  const copy = (v) => JSON.parse(JSON.stringify(v));
  const get = (from, path) => path.split('.').reduce((o, k) => (o === undefined || o === null ? undefined : o[k]), from);
  function put(into, path, value) {
    const keys = path.split('.');
    const last = keys.pop();
    keys.reduce((o, k) => o[k], into)[last] = value;
  }
  const el = (tag, props, ...children) => {
    const node = Object.assign(document.createElement(tag), props || {});
    node.append(...children);
    return node;
  };

  const { rgb, edgesOf } = TUNE_RESOLVE;
  const MAPS = Object.keys(NOW).filter((k) => k !== 'all');
  const nameOf = (key) => TUNER.fixed[key].name;

  let config = copy(NOW);
  let kind = 'overview'; // the map on show
  let place = '';
  let wanted = ''; // the place picked by hand, kept from map to map
  let field = null;
  let control = null;
  let map = null;
  let fence = null;
  let dot = null;
  let comparing = false;

  /* ------------------------------------------------------------ the key */

  function legend(c) {
    const host = $('legend');
    host.textContent = '';
    const paint = field.header.paint;
    const land = getComputedStyle(document.documentElement).getPropertyValue('--map-land').trim();
    const paper = rgb(paint.paper || land);
    const row = (name, set, words) => {
      const cells = el('div', { className: 'cells' });
      set.colors.forEach((col, i) => {
        const a = col[3] / 255;
        const cell = el('span', { textContent: words(i) });
        const mixed = paper.map((p, k) => Math.round(col[k] * a + p * (1 - a)));
        cell.style.background = `rgb(${mixed.join(', ')})`;
        cell.style.color = mixed[0] * 0.3 + mixed[1] * 0.59 + mixed[2] * 0.11 > 110 ? '#101218' : '#fff';
        cells.append(cell);
      });
      host.append(el('span', { textContent: name }), cells);
    };
    const mm = (set) => (i) => +(set.edges[i] + 0.05).toFixed(2);
    if (kind === 'overview') {
      if (c.temperature.show) row('°C', paint.temperature, (i) => (paint.temperature.colors.length <= 30 ? paint.temperature.edges[i] : ''));
      if (c.clouds.show) row('Cloud', paint.clouds, (i) => `from ${c.clouds.from_eighths[i]}/8`);
      if (c.precip.show) {
        row('Rain mm/h', paint.precip.rain, mm(paint.precip.rain));
        row('Snow mm/h', paint.precip.snow_bands, mm(paint.precip.snow_bands));
      }
    } else if (kind === 'clouds') {
      row('Cloud', day() ? paint.cloud.day : paint.cloud.night, (i) => `from ${c.clouds.from_eighths[i]}/8`);
      if (c.precip.show) row('Rain mm/h', paint.rain, mm(paint.rain));
    } else if (kind === 'layers') {
      const names = { high: 'High', mid: 'Mid', low: 'Low' };
      for (const l of paint.layers) row(names[l.layer], l, (i) => `from ${l.edges[i]} %`);
    } else {
      row(field.header.unit, paint, (i) => (paint.colors.length <= 30 ? paint.shown[i] : ''));
    }
  }

  const day = () => document.documentElement.getAttribute('data-theme') === 'light';

  /* ------------------------------------------------------ the controls */

  const pct = (v) => `${Math.round(v * 100)} %`;
  const px = (v) => `${+v.toFixed(1)} px`;
  const km = (v) => `${v} km`;
  const signed = (v) => `${v > 0 ? '+' : ''}${Math.round(v * 100)}`;
  const range = (path, label, min, max, step, say) => ({ path, label, min, max, step, say });
  const pick = (path, label, options) => ({ path, label, options });
  const colour = (path, label) => ({ path, label, colour: true });
  const tick = (path, label) => ({ path, label, tick: true });
  const number = (path, label, unit) => ({ path, label, number: true, unit });
  const list = (path, label) => ({ path, label, list: true });
  const swatches = (path, names) => ({ path, names });
  const button = (label, press) => ({ label, press });
  const numbersOn = (path) => pick(path, 'Numbers on', [[0, 'no line'], [1, 'every line'], [2, 'every 2nd line'], [3, 'every 3rd line'], [5, 'every 5th line']]);
  const strength = (key, most) => [
    range(`${key}.opacity`, 'Opacity', 0, 1, 0.02, pct),
    range(`${key}.saturation`, 'Saturation', 0, most || 1.6, 0.05, pct),
    range(`${key}.lightness`, 'Lighter / darker', -0.5, 0.7, 0.02, signed),
  ];

  const lineControls = (key, unit, steps) => [
    colour(`${key}.ink`, 'Colour'),
    range(`${key}.width`, 'Thickness', 0.4, 4, 0.1, px),
    pick(`${key}.step`, 'A line every', steps.map((s) => [s, `${s} ${unit}`])),
    tick(`${key}.dash`, 'Dashed'),
    range(`${key}.halo_alpha`, 'Rim strength', 0, 1, 0.02, pct),
    colour(`${key}.halo`, 'Rim colour'),
    range(`${key}.halo_width`, 'Rim width', 0.4, 5, 0.2, px),
    range(`${key}.smooth_km`, 'Smoothing', 0, 150, 5, km),
    numbersOn(`${key}.label_every`),
    range(`${key}.label_size`, 'Number size', 8, 18, 1, px),
    range(`${key}.label_cell`, 'Number spacing', 120, 600, 20, px),
  ];

  const OVERVIEW = [
    ['temperature', 'Temperature', [
      range('overview.temperature.alpha', 'Opacity', 0, 1, 0.02, pct),
      ...strength('overview.temperature').slice(1),
      pick('overview.temperature.step', 'Steps of', [1, 2, 3, 4, 5].map((s) => [s, `${s} °C`])),
      swatches('overview.temperature.stops', () => NOW.overview.temperature.stops.map((s) => `${s[0]}°`)),
    ]],
    ['clouds', 'Clouds', [
      ...['Light', 'Medium', 'Overcast'].flatMap((name, i) => [
        range(`overview.clouds.alphas.${i}`, `${name}: opacity`, 0, 1, 0.02, pct),
        range(`overview.clouds.from_eighths.${i}`, `${name}: from`, 1, 8, 1, (v) => `${v}/8`),
        colour(`overview.clouds.colours.${i}`, `${name}: colour`),
      ]),
    ]],
    ['precip', 'Rain and snow', [
      range('overview.precip.rain_alpha', 'Rain opacity', 0, 1, 0.02, pct),
      range('overview.precip.snow_alpha', 'Snow opacity', 0, 1, 0.02, pct),
      pick('overview.precip.from_mm', 'Shown from', [0.1, 0.2, 0.3, 0.5, 1].map((s) => [s, `${s} mm/h`])),
      swatches('overview.precip.rain_colours', () => TUNER.rain_edges.slice(0, -1).map((e) => `${e}`)),
      swatches('overview.precip.snow_colours', () => TUNER.snow_edges.slice(0, -1).map((e) => `${e}`)),
    ]],
    ['isobars', 'Isobars', lineControls('overview.isobars', 'hPa', [2, 4, 5, 8, 10])],
    ['heights', '500 hPa lines', lineControls('overview.heights', 'gpdm', [2, 4, 6, 8, 12])],
    ['centres', 'H and L', [
      range('overview.centres.size', 'Size', 14, 60, 1, px),
      colour('overview.centres.high', 'High'),
      colour('overview.centres.low', 'Low'),
    ]],
    ['paper', 'Paper', [colour('overview.paper.colour', 'Colour')]],
  ];

  const CLOUD_NAMES = ['Few', 'Scattered', 'Broken', 'Overcast'];
  const cloudLook = (key) => CLOUD_NAMES.flatMap((name, i) => [
    range(`clouds.${key}.alphas.${i}`, `${name}: opacity`, 0, 1, 0.02, pct),
    colour(`clouds.${key}.colours.${i}`, `${name}: colour`),
  ]);
  const CLOUDS = [
    ['day', 'Clouds by day', cloudLook('day')],
    ['night', 'Clouds by night', cloudLook('night')],
    ['clouds', 'Cloud steps', CLOUD_NAMES.map((name, i) => range(`clouds.clouds.from_eighths.${i}`, `${name} from`, 1, 8, 1, (v) => `${v}/8`))],
    ['precip', 'Rain', [
      range('clouds.precip.strength', 'Opacity, × now', 0, 1.08, 0.02, (v) => `× ${v.toFixed(2)}`),
      pick('clouds.precip.from_mm', 'Shown from', [0.1, 0.2, 0.3, 0.5, 1].map((s) => [s, `${s} mm/h`])),
      swatches('clouds.precip.colours', () => TUNER.rain_edges.slice(0, -1).map(String)),
    ]],
  ];
  const LAYERS = [
    ...[['low', 'Low cloud'], ['mid', 'Middle cloud'], ['high', 'High cloud']].map(([key, title]) => [key, title, [
      colour(`layers.${key}.colour`, 'Colour'), range(`layers.${key}.alpha`, 'Opacity', 0, 1, 0.02, pct),
    ]]),
    ['steps', 'Steps', [
      range('layers.steps.some', 'Some cloud from', 5, 60, 5, (v) => `${v} %`),
      range('layers.steps.much', 'Much cloud from', 30, 100, 5, (v) => `${v} %`),
      range('layers.steps.thin', 'Some, of much', 0.1, 1, 0.05, pct),
    ]],
  ];

  /** The maps in one ramp of colours. */
  function rampGroups(key) {
    const now = NOW[key];
    const { unit, ramp, why } = TUNER.fixed[key];
    const same = MAPS.filter((k) => k !== key && TUNER.fixed[k].ramp && TUNER.fixed[k].ramp === ramp);
    // What each colour stop stands for on the scale as it is set.
    const values = () => {
      const edges = edgesOf(config[key].scale) || edgesOf(now.scale);
      return now.colours.stops.map((s) => {
        const at = s.at[0] * (edges.length - 1);
        const k = Math.min(edges.length - 2, Math.floor(at));
        const v = edges[k] + (edges[k + 1] - edges[k]) * (at - k);
        return `${Math.abs(v) >= 10 ? Math.round(v) : +v.toFixed(1)}`;
      });
    };
    const groups = [['colours', 'Colours', [
      ...strength(`${key}.colours`),
      swatches(`${key}.colours.stops`, values),
      ...(same.length ? [button(`Same colours for: ${same.map(nameOf).join(', ')}`, () => {
        for (const k of same) config[k].colours = copy(config[key].colours);
      })] : []),
    ]]];
    if (why) groups[0][2].push({ note: why });
    else {
      groups.push(['scale', `Steps, ${unit}`, 'edges' in now.scale ? [list(`${key}.scale.edges`, 'Steps at')] : [
        number(`${key}.scale.from`, 'From', unit), number(`${key}.scale.to`, 'To', unit), number(`${key}.scale.step`, 'Steps of', unit),
      ]]);
    }
    if (now.lines) {
      groups.push(['lines', 'Lines', [
        'levels' in now.lines ? list(`${key}.lines.levels`, 'Lines at') : number(`${key}.lines.step`, 'A line every', ''),
        colour(`${key}.lines.ink`, 'Colour'),
        range(`${key}.lines.alpha`, 'Opacity', 0, 1, 0.02, pct),
        range(`${key}.lines.thin`, 'Thickness', 0.2, 4, 0.1, px),
        range(`${key}.lines.thick`, 'With a number', 0.2, 4, 0.1, px),
        range(`${key}.lines.smooth_km`, 'Smoothing', 0, 150, 1, km),
        numbersOn(`${key}.lines.label_every`),
        range(`${key}.lines.label_size`, 'Number size', 8, 18, 1, px),
        range(`${key}.lines.label_cell`, 'Number spacing', 100, 600, 10, px),
        button('This line style for all maps with such lines', () => {
          for (const k of MAPS) {
            if (!config[k].lines) continue;
            for (const part of ['ink', 'alpha', 'thin', 'thick', 'smooth_km', 'label_size', 'label_cell']) config[k].lines[part] = config[key].lines[part];
          }
        }),
      ]]);
    }
    if (now.arrows) {
      groups.push(['arrows', 'Arrows', [
        colour(`${key}.arrows.ink`, 'Colour'),
        range(`${key}.arrows.alpha`, 'Opacity', 0, 1, 0.02, pct),
        range(`${key}.arrows.width`, 'Thickness', 0.5, 5, 0.1, px),
        range(`${key}.arrows.length`, 'Length', 0.4, 1.8, 0.05, pct),
        range(`${key}.arrows.spacing`, 'Spacing', 24, 140, 2, px),
        colour(`${key}.arrows.rim`, 'Rim colour'),
        range(`${key}.arrows.rim_alpha`, 'Rim strength', 0, 1, 0.05, pct),
      ]]);
    }
    return groups;
  }

  const ALL = ['borders', 'Coasts and borders, on all maps', [
    colour('all.borders.ink', 'Colour'),
    range('all.borders.alpha', 'Opacity', 0, 1, 0.02, pct),
    range('all.borders.width', 'Thickness', 0.3, 3, 0.1, px),
    range('all.borders.halo_alpha', 'White rim', 0, 1, 0.05, pct),
  ]];

  const groupsOf = (key) => (key === 'overview' ? OVERVIEW : key === 'clouds' ? CLOUDS : key === 'layers' ? LAYERS : rampGroups(key));

  let refreshers = [];

  function input(type, path, read, write) {
    const node = el('input', { type });
    node.addEventListener('input', () => { put(config, path, read(node)); changed(); });
    refreshers.push(() => { if (document.activeElement !== node || type === 'range') write(node, get(config, path)); });
    return node;
  }

  function build(c) {
    if (c.note) return el('p', { className: 'note', textContent: c.note });
    if (c.press) {
      const b = el('button', { type: 'button', textContent: c.label, className: 'wide' });
      b.addEventListener('click', () => { c.press(); changed(); $('said').textContent = 'Done.'; });
      return b;
    }
    if (c.names) {
      const host = el('div', { className: 'swatches' });
      get(NOW, c.path).forEach((was, i) => {
        // A stop is [°C, colour] or {at, colour}, the others only the colour.
        const path = `${c.path}.${i}${Array.isArray(was) ? '.1' : was.colour ? '.colour' : ''}`;
        const words = el('span');
        refreshers.push(() => { words.textContent = c.names()[i]; });
        host.append(el('label', {}, input('color', path, (n) => n.value, (n, v) => { n.value = v; }), words));
      });
      return host;
    }
    const row = el('label', { className: 'ctl' }, el('span', { textContent: c.label }));
    if (c.options) {
      const node = el('select');
      for (const [value, text] of c.options) node.add(new Option(text, value));
      node.addEventListener('input', () => { put(config, c.path, Number(node.value)); changed(); });
      refreshers.push(() => { node.value = String(get(config, c.path)); });
      row.append(node);
    } else if (c.colour) {
      row.append(input('color', c.path, (n) => n.value, (n, v) => { n.value = v; }));
    } else if (c.tick) {
      row.append(input('checkbox', c.path, (n) => n.checked, (n, v) => { n.checked = v; }));
    } else if (c.list || c.number) {
      // Typed: a half-typed value that makes no sense is marked and not used.
      const node = el('input', { type: 'text', className: c.list ? 'list' : '', spellcheck: false });
      if (c.number) node.inputMode = 'decimal';
      node.addEventListener('input', () => {
        const value = c.list ? node.value : Number(node.value.replace(',', '.'));
        const was = get(config, c.path);
        put(config, c.path, value);
        const group = get(config, c.path.split('.').slice(0, -1).join('.'));
        const fine = c.list ? edgesOf({ edges: value }) : node.value.trim() !== '' && Number.isFinite(value) && edgesOf(group);
        node.classList.toggle('bad', !fine);
        if (!fine) put(config, c.path, was);
        else changed();
      });
      node.addEventListener('change', () => { node.classList.remove('bad'); node.value = get(config, c.path); });
      refreshers.push(() => { if (document.activeElement !== node) node.value = get(config, c.path); });
      row.append(node);
      if (c.number) row.append(el('output', { textContent: c.unit }));
    } else {
      const out = el('output');
      const node = input('range', c.path, (n) => Number(n.value), (n, v) => { n.value = v; });
      Object.assign(node, { min: c.min, max: c.max, step: c.step });
      refreshers.push(() => { out.textContent = c.say(get(config, c.path)); });
      row.append(node, out);
    }
    return row;
  }

  function buildControls() {
    refreshers = [];
    $('controls').textContent = '';
    [...groupsOf(kind), ALL].forEach(([key, title, controls], index) => {
      const group = el('details', { open: index < 3 && key !== 'borders' });
      const head = el('summary', {}, title);
      const path = key === 'borders' ? 'all.borders' : `${kind}.${key}`;
      if ('show' in get(NOW, path)) {
        head.append(el('label', {}, input('checkbox', `${path}.show`, (n) => n.checked, (n, v) => { n.checked = v; }), ' show'));
      }
      group.append(head, ...controls.map(build));
      $('controls').append(group);
    });
    $('presets').textContent = '';
    for (const [name, change] of presetsOf(kind)) {
      const b = el('button', { type: 'button', textContent: name });
      b.addEventListener('click', () => {
        config[kind] = copy(NOW[kind]);
        for (const [path, value] of Object.entries(change)) put(config[kind], path, value);
        changed();
      });
      $('presets').append(b);
    }
  }

  function presetsOf(key) {
    const now = NOW[key];
    if (key === 'overview') {
      return [
        ['Now on the site', {}],
        ['Thinner clouds', { 'clouds.alphas.0': 0.4, 'clouds.alphas.1': 0.55, 'clouds.alphas.2': 0.65 }],
        ['Calmer lines', {
          'isobars.ink': '#2a3240', 'isobars.width': 1, 'isobars.halo': '#ffffff', 'isobars.halo_alpha': 0.4,
          'heights.dash': true, 'heights.width': 1.4, 'heights.step': 8, 'heights.label_every': 1,
        }],
      ];
    }
    if (!now.colours) return [['Now on the site', {}]];
    const out = [
      ['Now on the site', {}],
      ['Softer', { 'colours.opacity': 0.6 }],
      ['Stronger', { 'colours.saturation': 1.3, 'colours.opacity': 0.94 }],
    ];
    if (now.lines) out.push(['Finer lines', { 'lines.alpha': 0.6, 'lines.thin': 0.5, 'lines.thick': 1 }]);
    return out;
  }

  /* ------------------------------------------------ the result */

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
  function withChanges(changed) {
    const next = copy(NOW);
    const unknown = [];
    for (const [path, value] of Object.entries(changed || {})) {
      const was = get(NOW, path);
      const fits = typeof value === typeof was && typeof was !== 'object'
        && (typeof was !== 'string' || (was[0] === '#' ? /^#[0-9a-f]{6}$/i.test(value) : Boolean(edgesOf({ edges: value }))));
      if (fits) put(next, path, value);
      else unknown.push(path);
    }
    return { next, unknown };
  }

  function paint() {
    if (!control || !field) return;
    const all = comparing ? NOW : config;
    TUNE_RESOLVE.apply(field, kind, all, NOW);
    legend(all[kind]);
    control.redraw();
  }

  function changed() {
    for (const refresh of refreshers) refresh();
    const now = changes();
    const paths = Object.keys(now);
    const touched = new Set(paths.map((p) => p.split('.')[0]));
    const names = [...touched].map((k) => (k === 'all' ? 'coasts and borders' : nameOf(k)));
    $('count').textContent = paths.length ? `${paths.length} setting${paths.length === 1 ? '' : 's'} changed: ${names.join(', ')}` : 'Nothing changed yet';
    for (const option of $('kind').options) option.textContent = `${touched.has(option.value) ? '● ' : ''}${nameOf(option.value)}`;
    $('result').value = JSON.stringify({ maps: ROUND, changes: now });
    $('said').textContent = '';
    try { localStorage.setItem(KEEP, $('result').value); } catch (e) { /* no storage here */ }
    paint();
  }

  /** Take a result's text as the settings; false if it is not one. */
  function take(text) {
    let got = null;
    try { got = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)); } catch (e) { return false; }
    if (!got || !got.changes || typeof got.changes !== 'object') return false;
    let list = got.changes;
    if (got.overview === 2) {
      // From when the page had the overview alone: the same look, other paths.
      list = {};
      for (const [path, value] of Object.entries(got.changes)) {
        list[path === 'paper' ? 'overview.paper.colour' : path.startsWith('borders.') ? `all.${path}` : `overview.${path}`] = value;
      }
    } else if (got.maps !== ROUND && got.maps !== 3) return false; // 3 names the same paths
    const { next, unknown } = withChanges(list);
    config = next;
    changed();
    if (unknown.length) $('said').textContent = `Not understood: ${unknown.join(', ')}`;
    return true;
  }

  function buttons() {
    $('resetmap').addEventListener('click', () => { config[kind] = copy(NOW[kind]); changed(); });
    $('reset').addEventListener('click', () => { config = copy(NOW); changed(); });
    $('load').addEventListener('click', () => {
      if (!take($('result').value)) $('said').textContent = 'That is not a result from this page, or from before the last change of the look.';
      else if (!$('said').textContent) $('said').textContent = 'Loaded.';
    });
    $('copy').addEventListener('click', async () => {
      const text = $('result');
      let ok = false;
      try {
        await navigator.clipboard.writeText(text.value);
        ok = true;
      } catch (e) {
        text.select();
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
    $('theme').addEventListener('change', () => {
      document.documentElement.setAttribute('data-theme', $('theme').value);
      window.dispatchEvent(new Event('fw-theme'));
      paint();
    });
    $('kind').addEventListener('change', () => {
      kind = $('kind').value;
      show();
      buildControls();
      changed();
    });
    $('place').addEventListener('change', () => { wanted = $('place').value; show(); });
  }

  /* ------------------------------------------------------------ the map */

  // One map for all of them: the fence reads the place each time it goes home.
  const at = { latitude: 0, longitude: 0 };
  let shown = '';

  /** The places that have this map; the one on show if it is among them. */
  function places() {
    const having = TUNER.places.filter((p) => p.kinds.includes(kind));
    $('place').textContent = '';
    for (const p of having) $('place').add(new Option(p.name, p.id));
    // Until one is picked: Berlin, or where there was some of it.
    const some = { cape: 'brisbane', snow: 'seattle', snowdepth: 'seattle' };
    const first = [wanted, some[kind] || 'berlin'].find((id) => having.some((p) => p.id === id));
    place = first || having[0].id;
    $('place').value = place;
    return having.find((p) => p.id === place);
  }

  async function show() {
    const here = places();
    const url = `sample:${place}.${kind}`;
    shown = url;
    field = null; // the last map's field knows nothing of this one's settings
    const got = await FW_FIELD.load(url);
    if (shown !== url) return; // another one was picked meanwhile
    const [south, west, north, east] = got.bbox;
    at.latitude = here.lat;
    at.longitude = here.lon;
    if (!map) {
      map = L.map($('map'), { scrollWheelZoom: true, zoomSnap: 0, attributionControl: true });
      fence = FW_MAPFENCE.keep(map, at);
    }
    // A regional model ends inside the box: held to its own part.
    const partly = Object.values(got.layers).some((values) => values.some((v) => v !== v)) && kind !== 'overview';
    fence.box([[south, west], [north, east]], partly);
    if (partly) fence.field(got);
    if (!control) {
      FW_EUROPE.addTo(map, { cities: true, land: false });
      map.attributionControl.addAttribution(`${FW_EUROPE.ATTRIBUTION}, model data: DWD, NOAA via Open-Meteo`);
      dot = FW_FIELD.place(map, here.lat, here.lon);
      control = FW_FIELD.create(map, {
        label: () => nameOf(kind),
        format: (v) => `${Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)} ${TUNER.fixed[kind].unit}`,
      });
    }
    dot.setLatLng([here.lat, here.lon]);
    field = got;
    paint();
    control.show(url); // the same field, from the cache
  }

  const GROUP_NAMES = { overview: 'Overview', surface: 'Surface', precip: 'Clouds and precipitation', upper: 'Upper air', convection: 'Convection', pollen: 'Pollen' };
  for (const [group, title] of Object.entries(GROUP_NAMES)) {
    const host = el('optgroup', { label: title });
    for (const key of MAPS) if (TUNER.fixed[key].group === group) host.append(new Option(nameOf(key), key));
    $('kind').append(host);
  }
  buildControls();
  buttons();
  let kept = '';
  try {
    kept = localStorage.getItem(KEEP) || localStorage.getItem('weatherfur.map-tuner.3') || localStorage.getItem('weatherfur.overview-tuner.2') || '';
  } catch (e) { /* no storage here */ }
  if (!kept || !take(kept)) changed();
  show().catch((e) => { $('said').textContent = `The map did not load: ${e.message}`; });
})();
