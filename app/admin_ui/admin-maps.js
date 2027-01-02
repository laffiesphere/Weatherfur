/* Model maps (clean round 2026-12-13; was the Maps tab in admin.js).

   /admin/api/maps (app/mapping/maps.py): which models' maps the instance offers,
   who sees each map (everyone, only the furcaster desk, nobody), contour
   lines, the radar page and pollen, and a test build of any map.

   Saved with Forecast models: the save panel and its data use belong to
   admin-models.js, which asks this file through A.maps (at the end) what
   changed and what it costs. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, info, mb } = A;
  const refreshBar = () => A.models.refreshBar();

  /* ------------------------------------------------------------ maps (2026-11-25) */

  const STATE_WORDS = { off: 'Off', desk: 'Desk', public: 'Public' };
  const mp = { data: null, models: [], kinds: {}, radar: true, pollen: true, contours: true, first: '', saved: { models: [], kinds: {} }, baseline: '' };

  async function loadMaps() {
    try {
      const data = await api('/maps');
      mapsIn(data);
    } catch (problem) {
      say($('maps-message'), `Could not read the map settings: ${problem.message}`, 'error');
    }
  }

  function mapsIn(data) {
    mp.data = data;
    const cur = data.settings;
    mp.models = (cur.models || []).slice();
    mp.kinds = Object.assign({}, cur.kinds);
    mp.radar = cur.radar !== false;
    mp.pollen = cur.pollen !== false;
    mp.contours = cur.contours !== false;
    mp.first = cur.default_model || ''; // '': the best for each event
    mp.saved = { models: mp.models.slice(), kinds: Object.assign({}, mp.kinds) };
    $('maps-radar').checked = mp.radar;
    $('maps-pollen').checked = mp.pollen;
    $('maps-pollen').disabled = !data.pollen_available;
    $('maps-contours').checked = mp.contours;
    const pick = $('maps-test-model');
    const kindPick = $('maps-test-kind');
    const was = pick.value;
    pick.innerHTML = '';
    for (const row of data.models) {
      const option = el('option', '', `${row.name}${row.grid_km ? ` (${row.grid_km} km)` : ''}`);
      option.value = row.id;
      pick.append(option);
    }
    pick.value = was || mp.first || (data.models[0] && data.models[0].id) || '';
    if (!kindPick.options.length) {
      for (const kind of data.kinds) {
        const option = el('option', '', kind.name);
        option.value = kind.key;
        kindPick.append(option);
      }
      kindPick.value = 'temperature';
    }
    mp.baseline = JSON.stringify(mapsBody());
    renderMaps();
  }

  /** MB a day for one model with the maps switched on now (saved or not). */
  function mapsDayMb(row, kindsState) {
    const data = mp.data;
    const state = kindsState || mp.kinds;
    const kinds = Object.keys(state).filter((k) => state[k] !== 'off' && (row.kinds || []).includes(k));
    if (!kinds.length || !row.cost) return 0;
    const fields = kinds.reduce((sum, k) => sum + ((data.fields_per_kind || {})[k] || 1), 0);
    return ((row.cost.open_kb + fields * row.cost.field_kb) * row.cost.hours * row.cost.runs_per_day) / 1000;
  }

  /** MB a day at most for a set of map models and kinds (saved or not). */
  function mapsTotal(models, kinds) {
    if (!mp.data) return 0;
    return mp.data.models.filter((row) => models.includes(row.id)).reduce((sum, row) => sum + mapsDayMb(row, kinds), 0);
  }

  function mapsDirty() {
    return Boolean(mp.data) && JSON.stringify(mapsBody()) !== mp.baseline;
  }

  function mapsBody() {
    return {
      models: mp.models,
      kinds: mp.kinds,
      radar: mp.radar,
      pollen: mp.pollen,
      contours: mp.contours,
      default_model: mp.models.includes(mp.first) ? mp.first : '',
    };
  }

  /* A model's map parameters as chips (2026-11-28, was a comma list): short
     technical names, coloured by what the instance does with each now. */
  const KIND_SHORT = {
    temperature: 'T 2 m', dewpoint: 'Td 2 m', feels: 'Apparent T', humidity: 'RH 2 m', pressure: 'MSLP',
    wind: 'Wind 10 m', gusts: 'Gusts 10 m', sun: 'Global rad.', fog: 'Visibility', clouds: 'Total cloud',
    layers: 'Low/mid/high', rain: 'Precip.', snow: 'Snowfall', snowdepth: 'Snow depth', upper: '500 hPa Z',
    t850: '850 hPa T', jet: '300 hPa wind', freezing: '0 °C level', cape: 'CAPE',
    alder: 'Alder', birch: 'Birch', grasses: 'Grass', mugwort: 'Mugwort', olive: 'Olive', ragweed: 'Ragweed',
  };

  /* Small line icons for the maps and for who sees them (2026-11-29). */
  const SVG = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const DROP = 'M12 3c3 4 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 3-7 6-11Z';
  const CLOUD = 'M7 15h10a4 4 0 0 0 .5-8 5.5 5.5 0 0 0-10.5 1.5A3.3 3.3 0 0 0 7 15Z';
  const THERMO = 'M10 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0Z';
  const ICONS = {
    temperature: THERMO,
    dewpoint: `${DROP} M9 15h6`,
    feels: 'M8 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0Z M16 8c1.5 1 1.5 3 0 4 M19 6c2.5 2 2.5 6 0 8',
    humidity: `${DROP} M9.5 16.5l5-5`,
    pressure: 'M4 16a8 8 0 1 1 16 0 M12 16l4-5 M4 20h16',
    wind: 'M3 8h10a3 3 0 1 0-3-3 M3 12h15a3 3 0 1 1-3 3 M3 16h8',
    gusts: 'M3 8h10a3 3 0 1 0-3-3 M3 12h15 M4 19l3-3 3 3 3-3 3 3',
    sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8Z M12 2.5v2.4M12 19.1v2.4M4.6 4.6l1.7 1.7M17.7 17.7l1.7 1.7M2.5 12h2.4M19.1 12h2.4M4.6 19.4l1.7-1.7M17.7 6.3l1.7-1.7',
    fog: 'M4 8h16 M6 12h12 M4 16h16 M7 20h10',
    clouds: 'M7 18h10a4 4 0 0 0 .5-8 5.5 5.5 0 0 0-10.5 1.5A3.3 3.3 0 0 0 7 18Z',
    layers: 'M12 4l9 4-9 4-9-4z M3 12l9 4 9-4 M3 16l9 4 9-4',
    rain: `${CLOUD} M8 18l-1 3 M12 18l-1 3 M16 18l-1 3`,
    snow: 'M12 3v18 M4.2 7.5l15.6 9 M4.2 16.5l15.6-9',
    snowdepth: 'M3 20h18 M5 20c1-4 4-6 7-6s6 2 7 6 M12 4v6 M9 7h6',
    upper: 'M3 9c4-4 8 4 12 0s4-2 6-1 M3 15c4-4 8 4 12 0s4-2 6-1',
    t850: 'M3 20l6-10 4 6 3-4 5 8Z M17 3v5',
    jet: 'M3 12h14 M13 7l5 5-5 5 M3 7h6 M3 17h6',
    freezing: 'M3 14h18 M12 3v8 M8.5 5l7 4 M15.5 5l-7 4',
    cape: 'M13 3L5 14h6l-1 7 8-11h-6z',
    // Pollen: a twig with catkins, a grass ear, a flower.
    alder: 'M5 20L19 4 M9 15.5c-2-.5-3-2-3-4 M13 11c-2-.5-3-2-3-4 M12 16c.5 2 2 3 4 3 M16 12c.5 2 2 3 4 3',
    birch: 'M5 20L19 4 M9 15.5c-2-.5-3-2-3-4 M13 11c-2-.5-3-2-3-4 M12 16c.5 2 2 3 4 3 M16 12c.5 2 2 3 4 3',
    grasses: 'M12 21V8 M12 8c-2-1-2-4 0-5 2 1 2 4 0 5Z M12 13c-2.5-.5-4-2-4-4 M12 13c2.5-.5 4-2 4-4 M12 17c-2.5-.5-4-2-4-4 M12 17c2.5-.5 4-2 4-4',
    mugwort: 'M12 21V5 M12 9l-4-3 M12 9l4-3 M12 13l-5-3 M12 13l5-3 M12 17l-5-3 M12 17l5-3',
    olive: 'M4 20c5-2 10-7 16-16 M9 15c-3 0-4-2-4-4 3 0 4 2 4 4Z M14 10c0-3 2-4 4-4 0 3-2 4-4 4Z M15 15a2 2 0 1 0 .1 0Z',
    ragweed: 'M12 21V6 M12 9c-3 0-5-2-5-4 3 0 5 2 5 4Z M12 9c3 0 5-2 5-4-3 0-5 2-5 4Z M12 14c-3 0-5-2-5-4 3 0 5 2 5 4Z M12 14c3 0 5-2 5-4-3 0-5 2-5 4Z',
    public: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18Z M3 12h18 M12 3c3 3 3 15 0 18 M12 3c-3 3-3 15 0 18',
    desk: 'M4 5h16v10H4z M9 19h6 M12 15v4',
    off: 'M12 4a8 8 0 1 0 0 16 8 8 0 1 0 0-16Z M6.3 6.3l11.4 11.4',
  };
  function icon(name) {
    const box = el('span', 'ico');
    box.innerHTML = SVG(ICONS[name] || ICONS.clouds);
    return box;
  }

  function kindChips(row, data) {
    const box = el('span', 'mt-kinds');
    box.append(el('span', 'mt-count', `${row.kinds.length} of ${data.kinds.length} parameters`));
    const chips = el('span', 'pchips');
    for (const kind of data.kinds) {
      if (!(row.kinds || []).includes(kind.key)) continue;
      const state = mp.kinds[kind.key] || 'off';
      const chip = el('span', `pchip is-${state}`, KIND_SHORT[kind.key] || kind.name);
      chip.title = `${kind.name} (${kind.unit}): ${STATE_WORDS[state].toLowerCase()}`;
      chips.append(chip);
    }
    box.append(chips);
    return box;
  }

  $('maps-first-auto').addEventListener('change', () => { mp.first = ''; renderMaps(); });

  function renderMaps() {
    const data = mp.data;
    if (!data) return;
    $('maps-first-auto').checked = !mp.first;
    const host = $('maps-models');
    host.innerHTML = '';
    // Models this site may not use fold away below (2026-12-26).
    const others = $('maps-models-other');
    others.innerHTML = '';
    for (const row of data.models) {
      const on = mp.models.includes(row.id);
      const tile = el('label', `model-tile${on ? ' is-on' : ''}${row.allowed ? '' : ' is-off'}`);
      const head = el('div', 'mt-head');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = on;
      box.disabled = !row.allowed && !on;
      box.addEventListener('change', () => {
        if (box.checked) mp.models.push(row.id);
        else mp.models = mp.models.filter((id) => id !== row.id);
        if (!mp.models.includes(mp.first)) mp.first = '';
        renderMaps();
      });
      head.append(box, el('b', '', row.name));
      if (row.note) head.append(info(row.note));
      const cov = { full: ['cov-full', 'reaches the box'], part: ['cov-partial', 'reaches part of the box'], none: ['cov-none', 'outside the box'] }[row.covers] || ['cov-none', ''];
      const dot = el('span', `cov ${cov[0]}`);
      dot.title = cov[1];
      head.append(dot);
      tile.append(head);
      tile.append(el('span', '', [row.origin, row.grid_km ? `${row.grid_km} km` : '', row.run ? `run ${row.run.slice(5, 16).replace('T', ' ')}` : ''].filter(Boolean).join(', ')));
      if (row.error) tile.append(el('span', 'mt-warn', `No data now: ${row.error}`));
      else tile.append(kindChips(row, data));
      if (!row.allowed) tile.append(el('span', 'mt-warn', 'Not among the models this site may use'));
      const cost = el('span', 'mt-cost');
      const day = mapsDayMb(row);
      cost.append(el('span', '', `${mb(day)}/day at most`));
      cost.title = `If every map switched on is looked at for all ${data.hours_ahead + 1} hours of every run (${row.cost.runs_per_day} runs a day). All ${data.kinds.length} maps would be ${mb(row.cost_all.per_day_mb)}/day.`;
      tile.append(cost);
      // Pollen models have no weather map to open with.
      if (on && row.allowed && mp.models.length > 1 && (row.kinds || []).includes('temperature')) {
        const first = el('label', 'mt-first');
        first.title = 'Where it does not reach an event, or ends right beside it, the best model for the region opens.';
        const radio = el('input');
        radio.type = 'radio';
        radio.name = 'maps-first';
        radio.checked = mp.first === row.id;
        radio.addEventListener('change', () => { mp.first = row.id; renderMaps(); });
        first.append(radio, document.createTextNode('open every event with it'));
        first.addEventListener('click', (event) => event.stopPropagation());
        tile.append(first);
      }
      (row.allowed || on ? host : others).append(tile);
    }
    $('maps-other').hidden = !others.children.length;
    $('maps-other').querySelector('summary').textContent = `${others.children.length} more, once ticked under Forecast models, Models`;

    const kinds = $('maps-kinds');
    kinds.innerHTML = '';
    const chosen = data.models.filter((row) => mp.models.includes(row.id));
    for (const kind of data.kinds) {
      const state = mp.kinds[kind.key] || 'off';
      const tile = el('div', `kind-tile is-${state}`);
      const head = el('div', 'mt-head');
      head.append(icon(kind.key), el('b', '', kind.name), el('span', 'kt-unit', kind.unit));
      if (kind.note) head.append(info(kind.note));
      tile.append(head);
      const have = chosen.filter((row) => (row.kinds || []).includes(kind.key)).map((row) => row.name);
      const weather = chosen.filter((row) => (row.kinds || []).includes('temperature')).length;
      if (!chosen.length) tile.append(el('span', 'kt-none', 'Choose a model above'));
      else if (!have.length) tile.append(el('span', 'kt-none', 'None of the chosen models has it'));
      else tile.append(el('span', 'kt-who', have.length > 1 && have.length === weather ? 'From every weather model above' : `From ${have.join(', ')}`));
      const seg = el('div', 'seg');
      seg.setAttribute('role', 'group');
      for (const each of ['off', 'desk', 'public']) {
        const button = el('button', each === state ? 'is-on' : '');
        button.append(icon(each), document.createTextNode(STATE_WORDS[each]));
        button.type = 'button';
        button.dataset.state = each;
        button.setAttribute('aria-pressed', String(each === state));
        button.title = { off: 'Not built', desk: 'Only on the furcaster desk', public: 'On the maps page for everyone' }[each];
        button.addEventListener('click', () => { mp.kinds[kind.key] = each; renderMaps(); });
        seg.append(button);
      }
      tile.append(seg);
      kinds.append(tile);
    }

    // The total, for the maps switched on, on the models chosen.
    const on = Object.keys(mp.kinds).filter((k) => mp.kinds[k] !== 'off');
    const perDay = chosen.reduce((sum, row) => sum + mapsDayMb(row), 0);
    const pub = on.filter((k) => mp.kinds[k] === 'public').length;
    const desk = on.length - pub;
    const used = data.usage && data.usage.today_mb !== undefined ? ` Read today so far: ${data.usage.today_mb} MB.` : '';
    $('maps-use').textContent = chosen.length
      ? `${pub} public and ${desk} desk maps from ${chosen.length} model${chosen.length === 1 ? '' : 's'}: at most about ${mb(perDay)} a day, if every hour of every run is looked at; only what someone opens is read.${used}`
      : `No model chosen: the maps page shows only the radar and pollen, if on.${used}`;
    refreshBar();
  }

  // Every map at once (2026-11-29).
  for (const button of document.querySelectorAll('#maps-quick button')) {
    const each = button.dataset.all;
    button.append(icon(each), document.createTextNode(STATE_WORDS[each]));
    button.title = { off: 'Switch every map off', desk: 'Every map on the furcaster desk only', public: 'Every map on the maps page for everyone' }[each];
    button.addEventListener('click', () => {
      if (!mp.data) return;
      for (const kind of mp.data.kinds) mp.kinds[kind.key] = each;
      renderMaps();
    });
  }

  $('maps-radar').addEventListener('change', () => { mp.radar = $('maps-radar').checked; refreshBar(); });
  $('maps-pollen').addEventListener('change', () => { mp.pollen = $('maps-pollen').checked; refreshBar(); });
  $('maps-contours').addEventListener('change', () => { mp.contours = $('maps-contours').checked; refreshBar(); });

  $('maps-reset').addEventListener('click', async () => {
    try {
      mapsIn(await api('/maps', { method: 'DELETE' }));
      say($('maps-message'), 'Back to the usual maps: clouds, temperature and wind, radar and pollen.', 'ok');
    } catch (problem) {
      say($('maps-message'), problem.message, 'error');
    }
  });

  /** Six hours from now, in the maps' own short form, or the run's first. */
  function testTime(row) {
    const times = (row && row.times) || [];
    if (!times.length) return '';
    return times[Math.min(times.length - 1, 6)];
  }

  let testRun = 0;

  async function testBuild(pairs) {
    const run = ++testRun;
    const host = $('maps-test');
    host.innerHTML = '';
    const frames = pairs.map(([row, kind]) => {
      const figure = el('figure');
      const img = el('img', 'mt-img');
      img.alt = `${row.name}: ${kind.name}`;
      const caption = el('figcaption');
      caption.append(el('b', '', `${row.name}: ${kind.name}`), el('span', '', 'waiting'));
      figure.append(img, caption);
      host.append(figure);
      return { row, kind, img, caption };
    });
    // One after another: the times are honest, and the bucket is not hammered.
    for (const frame of frames) {
      if (run !== testRun) return;
      const status = frame.caption.lastChild;
      status.textContent = 'building';
      const started = performance.now();
      try {
        const query = `model=${frame.row.id}&kind=${frame.kind.key}&time=${testTime(frame.row)}&width=480&lines=${mp.contours ? 1 : 0}`;
        const response = await fetch(`/admin/api/maps/test.png?${query}`, { credentials: 'same-origin' });
        if (!response.ok) {
          let why = `HTTP ${response.status}`;
          try { why = (await response.json()).detail || why; } catch (e) { /* not JSON */ }
          throw new Error(why);
        }
        const blob = await response.blob();
        frame.img.src = URL.createObjectURL(blob);
        const kb = response.headers.get('X-Read-Kb');
        const ms = response.headers.get('X-Render-Ms');
        const valid = (response.headers.get('X-Valid') || '').slice(5, 16).replace('T', ' ');
        status.textContent = `${valid} UTC, read ${kb} kB, ${(Number(ms) / 1000).toFixed(1)} s`;
        status.title = `Round trip ${((performance.now() - started) / 1000).toFixed(1)} s`;
      } catch (problem) {
        status.textContent = problem.message;
        status.className = 'is-error';
      }
    }
  }

  $('maps-test-go').addEventListener('click', () => {
    const data = mp.data;
    if (!data) return;
    const row = data.models.find((r) => r.id === $('maps-test-model').value);
    if (!row) return;
    testBuild(data.kinds.filter((k) => (row.kinds || []).includes(k.key)).map((k) => [row, k]));
  });

  $('maps-test-all').addEventListener('click', () => {
    const data = mp.data;
    if (!data) return;
    const kind = data.kinds.find((k) => k.key === $('maps-test-kind').value);
    if (!kind) return;
    testBuild(data.models.filter((r) => (r.kinds || []).includes(kind.key)).map((r) => [r, kind]));
  });

  /* ------------------------------------------------------------ the section */

  A.section('maps', {
    shares: 'forecast',
    show: () => A.models.openShared('maps'),
    unsaved: () => A.models.unsaved(),
    drop: () => A.models.drop(),
  });

  // What Forecast models' save panel needs from here.
  A.maps = {
    load: loadMaps,
    render: renderMaps,
    loaded: () => Boolean(mp.data),
    dirty: mapsDirty,
    /** MB a day at most: 'saved' as it is on the server, 'now' with the changes. */
    perDay(which) {
      if (!mp.data) return 0;
      return which === 'saved' ? mapsTotal(mp.saved.models, mp.saved.kinds) : mapsTotal(mp.models, mp.kinds);
    },
    async save() {
      mapsIn(await api('/maps', { method: 'PUT', body: mapsBody() }));
    },
    /** Leaving without saving: read afresh next time. */
    forget() {
      mp.data = null;
    },
  };
})(window.FW_ADMIN);
