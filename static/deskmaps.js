/* Model maps on the furcaster desk (2026-11-28).

   The desk sees what the public sees plus the maps the admin keeps for the
   desk (/furcaster/api/maps, the "desk" level of app/maps.py). Same picker as
   the event page (mappick.js): what first, then the models that have it.

   Follows the event chosen in step 1 of the desk form. Natural Earth under the
   field (europe.js), no tile server. English only, like the rest of the desk.
   ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const API = '/furcaster/api';
  const FRAME_MS = 800;
  // The technical names (2026-11-28, round 2: "a tool for meteorologists").
  const NAMES = {
    temperature: '2 m temperature', dewpoint: '2 m dew point', feels: 'Apparent temperature',
    humidity: '2 m relative humidity', pressure: 'MSL pressure', wind: '10 m wind', gusts: '10 m gusts',
    sun: 'Global radiation', fog: 'Visibility', clouds: 'Total cloud amount', layers: 'Low, mid, high cloud',
    rain: 'Precipitation', snow: 'Snowfall', snowdepth: 'Snow depth', upper: '500 hPa geopotential + MSLP',
    t850: '850 hPa temperature + MSLP', jet: '300 hPa wind (jet)', freezing: 'Freezing level', cape: 'CAPE',
  };
  const GROUPS = { surface: 'Surface', precip: 'Clouds and precipitation', upper: 'Upper air', convection: 'Convection' };
  const when = new Intl.DateTimeFormat('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  const runFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });

  let info = null;
  let event = '';
  let kind = '';
  let model = '';
  let own = ''; // the model the furcaster picked themselves
  let step = 0;
  let lines = true;
  let map = null;
  let overlay = null;
  let shownBox = '';
  let playing = false;
  let timer = null;
  let field = null; // FW_FIELD: the page paints the numbers (2026-11-28)

  // Settled 2026-11-28: drawn by the page, borders on top.
  const drawsField = () => Boolean(window.FW_FIELD);
  const groundOn = () => true;

  function remembered() {
    try {
      return localStorage.getItem('fw.desk.mapModel') || '';
    } catch (e) {
      return '';
    }
  }

  function offered() {
    return ((info && info.models) || []).filter((m) => (m.kinds || []).length);
  }

  function current() {
    return offered().find((m) => m.id === model) || null;
  }

  function times() {
    const m = current();
    return ((m && m.times) || []).map(
      (t) => new Date(Date.UTC(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10), +t.slice(11, 13), +t.slice(13, 15)))
    );
  }

  function eventSelect() {
    return document.querySelector('#post-form [name=event], form [name=event]');
  }

  async function load() {
    const select = eventSelect();
    event = select ? select.value : '';
    let response;
    try {
      response = await fetch(`${API}/maps${event ? `?event=${encodeURIComponent(event)}` : ''}`, {
        credentials: 'same-origin',
        headers: { 'X-FW-Request': '1' },
        cache: 'no-store',
      });
    } catch (e) {
      response = null;
    }
    const card = $('desk-maps');
    if (!response || !response.ok) {
      card.hidden = true;
      return;
    }
    info = await response.json();
    if (!offered().length) {
      card.hidden = true;
      return;
    }
    card.hidden = false;
    below(card);
    lines = info.contours !== false && lines;
    own = own || remembered();
    const kinds = FW_MAPPICK.kindsOf(offered(), info.order);
    if (kinds.indexOf(kind) < 0) kind = kinds[0];
    if (!model) model = own || info.default_model;
    fitModel();
    step = 0;
    if (map) {
      map.remove();
      map = null;
      overlay = null;
      field = null;
      shownBox = '';
    }
    picker();
    draw();
  }

  /** The model on show lacks the kind: the furcaster's own if it has it, else the sharpest. */
  function fitModel() {
    const fits = FW_MAPPICK.modelsFor(offered(), kind);
    if (fits.length && !fits.some((m) => m.id === model)) {
      model = (fits.find((m) => m.id === own) || fits[0]).id;
    }
  }

  function picker() {
    // Every parameter and every model (2026-12-04, the side column), the
    // ones not here greyed out.
    const order = info.all_kinds || FW_MAPPICK.kindsOf(offered(), info.order);
    FW_MAPPICK.render(
      $('dm-pick'),
      {
        kinds: order.map((key) => {
          const meta = info.kinds[key] || {};
          const group = meta.group || (info.kind_groups || {})[key] || 'surface';
          return { key, label: NAMES[key] || key, group, note: meta.note || '', desk: Boolean(meta.desk_only) };
        }),
        kind,
        offered: info.models || [],
        catalogue: info.catalogue || [],
        model,
      },
      {
        kind: (key) => {
          const before = times()[step];
          kind = key;
          fitModel();
          realign(before);
          picker();
          draw();
        },
        model: (id) => {
          const before = times()[step];
          model = id;
          own = id;
          // A greyed model (without the parameter on show) brings its first own.
          const chosen = offered().find((m) => m.id === id);
          if (chosen) kind = FW_MAPPICK.kindFor(chosen, kind, info.order);
          try { localStorage.setItem('fw.desk.mapModel', id); } catch (e) { /* private mode */ }
          realign(before);
          picker();
          draw();
        },
      },
      {
        model: 'Model',
        what: 'Parameter',
        groups: GROUPS,
        why: {
          not_offered: 'not switched on by the admin (Maps tab)',
          unavailable: 'not available right now',
          lacks: 'no {what} in this model',
          needs: 'No model here has it: the admin can switch it on (Maps tab).',
        },
      }
    );
  }

  function realign(before) {
    const list = times();
    const same = before ? list.findIndex((t) => t.getTime() === before.getTime()) : -1;
    step = same >= 0 ? same : Math.min(step, Math.max(0, list.length - 1));
  }

  function box() {
    const meta = info.kinds[kind] || {};
    return meta.bbox || info.bbox;
  }

  function ensureMap() {
    if (map) return;
    const host = $('dm-map');
    if (!host.offsetWidth) return;
    map = L.map(host, { scrollWheelZoom: false, zoomSnap: 0, attributionControl: true });
    if (window.FW_EUROPE) {
      FW_EUROPE.addTo(map, { cities: true, land: !window.FW_FIELD });
      map.attributionControl.addAttribution(FW_EUROPE.ATTRIBUTION);
    }
    if (window.FW_FIELD) FW_FIELD.watermark(map);
    if (info.place && window.FW_FIELD && FW_FIELD.place) FW_FIELD.place(map, info.place.latitude, info.place.longitude);
    if (window.FW_MAPCREDIT) FW_MAPCREDIT.below(map, host);
    if (window.FW_FIELD) {
      field = FW_FIELD.create(map, {
        lines,
        ground: groundOn(),
        format: (v) => `${Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)} ${(info.kinds[kind] || {}).unit || ''}`,
        label: () => NAMES[kind] || kind,
      });
      FW_FIELD.fullScreen(map, $('desk-maps'), {
        enter: () => 'Full screen',
        leave: () => 'Leave full screen',
        fit: () => {
          const b = box();
          return [[b.min_lat, b.min_lon], [b.max_lat, b.max_lon]];
        },
      });
    }
  }

  function fieldUrl(at) {
    const m = current();
    const time = (m && m.times[at]) || '';
    return `${API}/map.field?model=${model}&kind=${kind}&time=${time}${event ? `&event=${encodeURIComponent(event)}` : ''}`;
  }

  const HEADERS = { headers: { 'X-FW-Request': '1' } };

  function frameDone(ok) {
    $('dm-status').classList.toggle('is-error', !ok);
    if (!ok) $('dm-status').textContent = 'This hour did not load. The model may not have it yet.';
    if (playing) timer = setTimeout(next, FRAME_MS);
  }

  function url() {
    const time = (current() && current().times[step]) || '';
    return `${API}/map.png?model=${model}&kind=${kind}&time=${time}&width=720&lines=${lines ? 1 : 0}${event ? `&event=${encodeURIComponent(event)}` : ''}`;
  }

  function draw() {
    ensureMap();
    const list = times();
    const range = $('dm-hour');
    range.max = String(Math.max(0, list.length - 1));
    range.value = String(step);
    const b = box();
    const bounds = [[b.min_lat, b.min_lon], [b.max_lat, b.max_lon]];
    if (map) {
      if (String(bounds) !== shownBox) {
        map.fitBounds(bounds, { padding: [0, 0] });
        if (overlay) overlay.setBounds(bounds);
        shownBox = String(bounds);
      }
      if (field) {
        field.lines(lines);
        field.ground(groundOn());
      }
      if (field && drawsField()) {
        if (overlay) {
          map.removeLayer(overlay);
          overlay = null;
        }
        field.show(fieldUrl(step), HEADERS).then(() => frameDone(true), () => frameDone(false));
        field.prefetch([1, 2, 3].map((n) => step + n).filter((n) => n < list.length).map(fieldUrl), HEADERS);
      } else if (overlay) {
        if (field) field.clear();
        overlay.setUrl(url());
      } else {
        if (field) field.clear();
        overlay = L.imageOverlay(url(), bounds, {
          opacity: 0.78,
          interactive: false,
          pane: field && groundOn() ? 'fwfield' : 'overlayPane',
        }).addTo(map);
        overlay.on('load', () => {
          $('dm-status').classList.remove('is-error');
          if (playing) timer = setTimeout(next, FRAME_MS);
        });
        overlay.on('error', () => {
          $('dm-status').classList.add('is-error');
          $('dm-status').textContent = 'This hour did not load. The model may not have it yet.';
          if (playing) timer = setTimeout(next, FRAME_MS);
        });
      }
    }
    const at = list[step];
    const ahead = at ? Math.round((at.getTime() - Date.now()) / 3600000) : 0;
    $('dm-when').textContent = at ? `${when.format(at)}${ahead > 0 ? `, +${ahead} h` : ', now'}` : '';
    const m = current();
    // "ICON-EU 12Z 28 Nov run, T+5": the run in UTC, the lead from it.
    const run = m && m.run ? new Date(m.run) : null;
    $('dm-status').textContent = run
      ? `${FW_MAPPICK.shortName(m)} ${String(run.getUTCHours()).padStart(2, '0')}Z ${runFmt.format(run)} run${at ? `, T+${Math.round((at.getTime() - run.getTime()) / 3600000)}` : ''}`
      : '';
    $('dm-lines').checked = lines;
    $('dm-lines').closest('label').hidden = !(info.kinds[kind] || {}).contours;
    legend();
  }

  function legend() {
    const host = $('dm-legend');
    const meta = info.kinds[kind] || {};
    host.innerHTML = '';
    const bands = meta.bands || [];
    if (bands.length) {
      const bar = document.createElement('div');
      bar.className = 'dm-bar';
      for (const band of bands) {
        const cell = document.createElement('span');
        cell.style.background = band.color;
        cell.title = band.label || (band.to === null || band.to === undefined ? `≥ ${band.from}` : `${band.from} to ${band.to}`);
        if (band.label) cell.textContent = band.label;
        bar.append(cell);
      }
      const ends = document.createElement('div');
      ends.className = 'dm-ends';
      if (!bands[0].label) {
        const first = document.createElement('span');
        first.textContent = `${bands[0].from}`;
        const last = document.createElement('span');
        const top = bands[bands.length - 1];
        last.textContent = top.to === null || top.to === undefined ? `${top.from}+` : `${top.to}`;
        ends.append(first, document.createTextNode(meta.unit || ''), last);
      }
      host.append(bar, ends);
    }
    const note = document.createElement('p');
    note.className = 'note';
    note.textContent = [meta.note, meta.desk_only ? 'Only the desk sees this map.' : ''].filter(Boolean).join(' ');
    host.append(note);
  }

  function next() {
    const last = times().length - 1;
    step = step >= last ? 0 : step + 1;
    draw();
  }

  function play(on) {
    playing = on;
    clearTimeout(timer);
    $('dm-play').textContent = on ? '❚❚' : '▶';
    $('dm-play').setAttribute('aria-pressed', String(on));
    if (on) next();
  }

  /* The quick desk's side column is sticky, and Chrome keeps a sticky box
     inside its parent, not its grid row: a card as wide as the desk under the
     form slid under it. So the maps (and the models card after it) move to a
     block of their own below the desk (2026-12-04). */
  function below(card) {
    const main = $('app-view');
    if (!main || !main.classList.contains('is-quick') || card.parentElement !== main) return;
    let wrap = $('desk-below');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.id = 'desk-below';
      wrap.className = 'console-main desk-below';
      main.after(wrap);
    }
    wrap.append(card);
    const models = $('desk-models');
    if (models && models.parentElement === main) wrap.append(models);
  }

  function boot() {
    if (!$('desk-maps') || !window.FW_MAPPICK || !window.L) return;
    $('dm-hour').addEventListener('input', () => {
      play(false);
      step = Number($('dm-hour').value) || 0;
      draw();
    });
    $('dm-play').addEventListener('click', () => play(!playing));
    $('dm-lines').addEventListener('change', () => {
      lines = $('dm-lines').checked;
      draw();
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) play(false);
    });
    const select = eventSelect();
    if (select) select.addEventListener('change', () => { play(false); load(); });
  }

  boot();
  // furcaster.js fills the event list after logging in.
  window.FW_DESKMAPS = { load };
})();
