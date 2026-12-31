/* Model maps on the furcaster desk (2026-11-28).

   The desk sees what the public sees plus the maps the admin keeps for the
   desk (/furcaster/api/maps, the "desk" level of app/maps.py). Same picker as
   the event page (mappick.js): what first, then the models that have it.

   Follows the event picked in the desk's bar (desk-core.js tells it). Since
   2026-12-13 the maps are a part of the desk of their own (desk-panes.js):
   beside the form on a wide screen, behind the Maps tab on a narrow one.
   Since 2026-12-26 the choice of parameter and model opens from a button
   over the map, which names both; the map has the room.
   Several maps can be open as tabs, each with its own parameter, model, hour
   and view, and any of them can be opened in a browser tab or popped out into
   a window of its own (2026-12-26, the browser tab 2026-12-31). There is one
   Leaflet map: a tab is what it should show.
   With "Lock time" on, all of them show one hour (desk-clock.js, 2026-12-31).
   Natural Earth under the field (europe.js), no tile server. English only,
   like the rest of the desk. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const API = '/furcaster/api';
  const FRAME_MS = 800;
  const WAIT_MS = 250; // playing caught up with the hours loaded: look again
  // The technical names (2026-11-28, round 2: "a tool for meteorologists").
  const NAMES = {
    overview: 'Overview',
    temperature: '2 m temperature', dewpoint: '2 m dew point', feels: 'Apparent temperature',
    humidity: '2 m relative humidity', pressure: 'MSL pressure', wind: '10 m wind', gusts: '10 m gusts',
    sun: 'Global radiation', fog: 'Visibility', clouds: 'Total cloud amount', layers: 'Low, mid, high cloud',
    rain: 'Precipitation', snow: 'Snowfall', snowdepth: 'Snow depth', upper: '500 hPa geopotential + MSLP',
    t850: '850 hPa temperature + MSLP', jet: '300 hPa wind (jet)', freezing: 'Freezing level', cape: 'CAPE',
    alder: 'Alder', birch: 'Birch', grasses: 'Grasses', mugwort: 'Mugwort', olive: 'Olive', ragweed: 'Ragweed',
  };
  const GROUPS = { overview: 'Overview', surface: 'Surface', precip: 'Clouds and precipitation', upper: 'Upper air', convection: 'Convection', pollen: 'Pollen' };
  const when = new Intl.DateTimeFormat('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  // On a saved picture, which is read elsewhere and later: the year and the time zone too.
  const stamp = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' });
  const runFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  /** "12Z 28 Nov run", in UTC. */
  const runWords = (run) => `${String(run.getUTCHours()).padStart(2, '0')}Z ${runFmt.format(run)} run`;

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
  let tabLink = null; // the map's link to itself in a browser tab
  let fence = null; // holds the map inside the field (mapfence.js)
  let steps = null; // the hours loading in the background (FW_FIELD.steps, 2026-12-13)
  let clock = null; // the time all maps share while it is locked (desk-clock.js)
  let speed = 1; // playing at 1× or 2×
  let frameAt = 0; // when playing last moved on (performance.now)

  /* The tabs. The one on show lives in the variables above and is put back
     into its place here (keep) before another takes over (take). */
  const MOST_TABS = 4;
  const TABS_KEY = 'fw.desk.maps';
  const asked = new URLSearchParams(location.search);
  const SOLO = Boolean(window.FW_DESK && FW_DESK.SOLO); // this window is one popped-out map
  let tabs = [{}];
  let tab = 0;
  let tabsDrawn = '';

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

  /** The tabs of last time: which maps, not which hour. */
  function restoreTabs() {
    if (SOLO) {
      tabs = [{ kind: asked.get('map') || '', model: asked.get('model') || '', own: asked.get('model') || '', at: asked.get('at') || '' }];
    } else {
      try {
        const saved = JSON.parse(localStorage.getItem(TABS_KEY) || 'null');
        if (saved && Array.isArray(saved.tabs) && saved.tabs.length) {
          tabs = saved.tabs.slice(0, MOST_TABS).map((t) => ({ kind: String(t.kind || ''), model: String(t.model || ''), own: String(t.model || '') }));
          tab = Math.max(0, Math.min(tabs.length - 1, Number(saved.tab) || 0));
        }
      } catch (e) { /* private mode, or not ours */ }
    }
    take(tabs[tab]);
  }

  /** The address of the map on show, alone on its page. */
  function ownPage() {
    const m = current();
    return `/furcaster?${new URLSearchParams({ map: kind, model, at: (m && m.times[step]) || '' })}`;
  }

  function saveTabs() {
    if (tabLink) tabLink.href = ownPage();
    if (SOLO) {
      // A reload shows the same map again.
      history.replaceState(null, '', ownPage());
      return;
    }
    const now = tabs.map((t, i) => (i === tab ? { kind, model } : { kind: t.kind, model: t.model }));
    try {
      localStorage.setItem(TABS_KEY, JSON.stringify({ tab, tabs: now }));
    } catch (e) { /* private mode */ }
  }

  /** What is on show, as a tab. */
  function keep() {
    const m = current();
    return { kind, model, own, lines, at: (m && m.times[step]) || '', view: map ? [map.getCenter(), map.getZoom()] : null };
  }

  function take(t) {
    kind = t.kind || '';
    model = t.model || '';
    own = t.own || '';
    if (t.lines !== undefined) lines = t.lines;
  }

  /** Kind, model and hour of the tab on show, as far as this event has them. */
  function fit(at) {
    own = own || remembered();
    const kinds = FW_MAPPICK.kindsOf(offered(), info.order);
    if (kinds.indexOf(kind) < 0) kind = kinds[0];
    if (!model) model = own || info.default_model;
    fitModel();
    step = clock.time() ? nearest(clock.time()) : Math.max(0, at ? ((current() || {}).times || []).indexOf(at) : 0);
  }

  /** Another tab on the map; the one before is already kept. */
  function showTab(index) {
    if (!clock.on()) play(false);
    openPicker(false);
    tab = index;
    const t = tabs[tab];
    take(t);
    fit(t.at);
    picker();
    draw();
    if (map && t.view) map.setView(t.view[0], t.view[1], { animate: false });
  }

  /** A copy of the map on show, with the choice open: what should it be? */
  function addTab() {
    tabs[tab] = keep();
    tabs.push(Object.assign({}, tabs[tab]));
    showTab(tabs.length - 1);
    openPicker(true);
  }

  function closeTab(index) {
    tabs[tab] = keep();
    tabs.splice(index, 1);
    showTab(index < tab || tab === tabs.length ? tab - 1 : tab);
  }

  /** The map on show in a window of its own, for a second screen. */
  function popOut() {
    const opened = window.open(ownPage(), '_blank', 'popup,width=1100,height=800');
    if (!opened) {
      $('dm-status').classList.add('is-error');
      $('dm-status').textContent = 'The browser blocked the window: allow pop-ups for this page.';
    }
  }

  /** The tabs in a row: the one on show is the button that opens the choice. */
  function drawTabs() {
    const words = (t) => {
      const m = ((info && info.models) || []).find((x) => x.id === t.model);
      return [NAMES[t.kind] || t.kind, m ? FW_MAPPICK.shortName(m) : ''];
    };
    const key = JSON.stringify([tab, tabs.map((t, i) => (i === tab ? '' : words(t)))]);
    if (SOLO || key === tabsDrawn) return;
    tabsDrawn = key;
    const button = (cls, text, title, run) => {
      const node = document.createElement('button');
      node.type = 'button';
      node.className = cls;
      node.textContent = text;
      node.title = title;
      node.setAttribute('aria-label', title);
      node.addEventListener('click', run);
      return node;
    };
    const row = tabs.map((t, i) => {
      const box = document.createElement('span');
      box.className = `dm-tab${i === tab ? ' is-on' : ''}`;
      if (i === tab) {
        box.append($('dm-open'));
      } else {
        const [what, from] = words(t);
        const other = button('dm-other', '', `Show ${what}${from ? `, ${from}` : ''}`, () => {
          tabs[tab] = keep();
          showTab(i);
          $('dm-open').focus();
        });
        const name = document.createElement('b');
        name.textContent = what;
        const source = document.createElement('span');
        source.textContent = from;
        other.append(name, source);
        box.append(other);
      }
      // Only the one on show can be closed: the others keep to their names.
      if (i === tab && tabs.length > 1) box.append(button('dm-x', '\u00d7', `Close map ${i + 1}`, () => closeTab(i)));
      return box;
    });
    if (tabs.length < MOST_TABS) row.push(button('dm-add', '+', 'Another map', addTab));
    $('dm-tabs').replaceChildren(...row);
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

  async function load() {
    const chosen = window.FW_DESK ? FW_DESK.currentEvent() : null;
    event = chosen ? chosen.slug : '';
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
    const none = (empty) => {
      card.hidden = empty;
      $('maps-none').hidden = !empty;
    };
    if (!response || !response.ok) {
      none(true);
      return;
    }
    info = await response.json();
    if (!offered().length) {
      none(true);
      return;
    }
    none(false);
    lines = info.contours !== false && lines;
    // A popped-out map starts at the hour it had at the desk.
    fit(SOLO && !map ? tabs[0].at : '');
    clock.start(timeOf(step));
    // Another event is another place: the other tabs start afresh there too.
    tabs = tabs.map((t) => ({ kind: t.kind, model: t.model, own: t.own, lines: t.lines }));
    if (map) {
      map.remove();
      map = null;
      tabLink = null;
      overlay = null;
      field = null;
      shownBox = '';
    }
    picker();
    draw();
    clock.resume();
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
          // What the overview is made of stands in its legend, nowhere else.
          return { key, label: NAMES[key] || key, group, note: key === 'overview' ? '' : meta.note || '', desk: Boolean(meta.desk_only) };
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
          openPicker(false);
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
          openPicker(false);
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

  /** The choice of parameter and model, over the map. */
  function openPicker(open) {
    const had = $('dm-panel').contains(document.activeElement);
    $('dm-panel').hidden = !open;
    $('dm-open').setAttribute('aria-expanded', String(open));
    if (!open && had) $('dm-open').focus();
  }

  /** Another map keeps the time: the locked one, else the hour on show. */
  function realign(before) {
    const at = clock.time() || (before ? before.getTime() : 0);
    step = at ? nearest(at) : 0;
  }

  /** The step closest to a time in ms: models have different hours. */
  function nearest(at) {
    const off = times().map((t) => Math.abs(t.getTime() - at));
    return Math.max(0, off.indexOf(Math.min(...off)));
  }

  const timeOf = (index) => (times()[index] ? times()[index].getTime() : 0);

  /** Go to an hour, and take the other maps along when the time is locked. */
  function goTo(index) {
    step = index;
    clock.set(timeOf(index));
    draw();
  }

  /** The locked time changed elsewhere. */
  function follow() {
    playButton();
    lockBox();
    if (!clock.time() || !times().length || document.hidden) return;
    const at = nearest(clock.time());
    if (at === step && map) return;
    step = at;
    draw();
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
        home: () => fence.home(),
      });
      if (!SOLO) openButtons();
      L.DomEvent.on(cornerButton('button', 'dm-save', 'Save as an image', '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>'), 'click', saveImage);
    }
    const b = box();
    fence = FW_MAPFENCE.keep(map, info.place || { latitude: (b.min_lat + b.max_lat) / 2, longitude: (b.min_lon + b.max_lon) / 2 });
  }

  /** Under the full-screen button: the map in a browser tab, and in its own
      window (not on a phone, which has no windows). The first is a link, so
      Ctrl + click and "copy link" work as on any other. */
  function openButtons() {
    tabLink = cornerButton('a', 'dm-newtab', 'Open in a new tab', '<path d="M10 5H5v14h14v-5M14 4h6v6M20 4l-9 9"/>');
    tabLink.target = '_blank';
    tabLink.rel = 'noopener';
    const popout = cornerButton('button', 'dm-popout', 'Open in its own window', '<path d="M8 8V4h12v11h-4M4 8h12v12H4zM4 11.5h12"/>');
    L.DomEvent.on(popout, 'click', popOut);
  }

  /** A button in the map's corner; the icon is drawn on 24 by 24. */
  function cornerButton(tag, name, title, icon) {
    const node = L.DomUtil.create(tag, `fw-full-btn dm-corner ${name}`);
    if (tag === 'button') node.type = 'button';
    node.title = title;
    node.setAttribute('aria-label', title);
    node.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>`;
    L.DomEvent.disableClickPropagation(node);
    const Control = L.Control.extend({ onAdd: () => node });
    map.addControl(new Control({ position: 'topright' }));
    return node;
  }

  /** The map on show as a picture. What it says comes from the field that is
      painted: the hour asked for may still be on its way. */
  async function saveImage() {
    const shown = field.field();
    if (!shown) return;
    const { kind: what, model: from, valid, run } = shown.header;
    const m = offered().find((x) => x.id === from) || { name: from };
    const at = new Date(valid);
    const lead = Math.round((at - new Date(run)) / 3600000);
    const about = FW_DESK.currentEvent();
    try {
      await FW_MAPSAVE.save(map, field, {
        left: `${NAMES[what] || what}, ${stamp.format(at)}, ${FW_MAPPICK.shortName(m)} ${runWords(new Date(run))}, T+${lead}`,
        right: `Data: ${m.attribution || m.name}`,
        name: ['weatherfur', about && about.slug, what, from, `${valid.slice(0, 13).replace('T', '-')}Z`].filter(Boolean).join('-'),
        spot: info.place ? [info.place.latitude, info.place.longitude] : null,
      });
    } catch (error) {
      $('dm-status').classList.add('is-error');
      $('dm-status').textContent = 'The image could not be saved.';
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
    // One timer, also when the map changed while the hour before was loading.
    clearTimeout(timer);
    if (playing) timer = setTimeout(next, frameLeft());
  }

  /** The frame's time counted from when the hour was asked for: the painting is inside it. */
  const frameLeft = () => Math.max(0, FRAME_MS / speed - (performance.now() - frameAt));

  /* The hours load in the background (2026-12-13), as on the event page
     (app.js loadModelSteps): the hour on show first, then the others nearest
     to it, two at a time. An hour's button is grey until it is in, and playing
     waits at the edge of them. A new model, parameter or run starts the
     queue afresh. */
  function loadSteps() {
    const urls = times().map((t, i) => fieldUrl(i));
    const key = urls.join(' ');
    if (steps && steps.key === key) {
      steps.from(step);
      return;
    }
    if (steps) steps.cancel();
    steps = FW_FIELD.steps(urls, { first: step, fetchOptions: HEADERS, onChange: syncHours });
    steps.key = key;
    syncHours();
  }

  function stopSteps() {
    if (steps) steps.cancel();
    steps = null;
    syncHours();
  }

  /** 'waiting', 'loading', 'ready' or 'failed'; the server's picture loads as asked. */
  function stateOf(at) {
    return steps && field && drawsField() ? steps.state(at) : 'ready';
  }

  /** The event page's buttons: "now", then +1, +2, +3 ... (mappick.js). */
  function syncHours() {
    const list = times();
    FW_MAPPICK.hours($('dm-hours'), {
      count: list.length,
      step,
      label: (at) => FW_MAPPICK.lead(list, at, 'now'),
      title: (at) => when.format(list[at]),
      stateOf,
      failed: 'did not load, click to try again',
    }, (at) => {
      play(false);
      goTo(at);
    });
  }

  function url() {
    const time = (current() && current().times[step]) || '';
    return `${API}/map.png?model=${model}&kind=${kind}&time=${time}&width=720&lines=${lines ? 1 : 0}${event ? `&event=${encodeURIComponent(event)}` : ''}`;
  }

  function draw() {
    ensureMap();
    const list = times();
    const b = box();
    const bounds = [[b.min_lat, b.min_lon], [b.max_lat, b.max_lon]];
    if (map) {
      if (String(bounds) !== shownBox) {
        if (overlay) overlay.setBounds(bounds);
        shownBox = String(bounds);
      }
      // A regional model ends inside the box: held to its own part below.
      const partly = Boolean(field && drawsField() && current() && current().covers === 'part');
      fence.box(bounds, partly);
      if (field) {
        field.lines(lines);
        field.ground(groundOn());
      }
      if (field && drawsField()) {
        if (overlay) {
          map.removeLayer(overlay);
          overlay = null;
        }
        const wanted = fieldUrl(step);
        field.show(wanted, HEADERS).then((drawn) => {
          if (partly && drawsField() && wanted === fieldUrl(step)) fence.field(drawn);
          frameDone(true);
        }, () => frameDone(false));
        loadSteps(); // then the other hours behind it
      } else if (overlay) {
        stopSteps();
        if (field) field.clear();
        overlay.setUrl(url());
      } else {
        stopSteps();
        if (field) field.clear();
        overlay = L.imageOverlay(url(), bounds, {
          opacity: 0.78,
          interactive: false,
          pane: field && groundOn() ? 'fwfield' : 'overlayPane',
        }).addTo(map);
        overlay.on('load', () => {
          $('dm-status').classList.remove('is-error');
          if (playing) timer = setTimeout(next, frameLeft());
        });
        overlay.on('error', () => {
          $('dm-status').classList.add('is-error');
          $('dm-status').textContent = 'This hour did not load. The model may not have it yet.';
          if (playing) timer = setTimeout(next, frameLeft());
        });
      }
    }
    const at = list[step];
    // The time alone: how far ahead it is stands on its button.
    $('dm-when').textContent = at ? when.format(at) : '';
    const m = current();
    // The button names the parameter and the model, the line beside it the
    // run: "12Z 28 Nov run, T+5", in UTC, the lead from it.
    $('dm-what').textContent = NAMES[kind] || kind;
    $('dm-model').textContent = m ? [FW_MAPPICK.shortName(m), FW_MAPPICK.km(m)].filter(Boolean).join(', ') : '';
    $('dm-open').title = m ? `${m.name}: choose another map or model` : '';
    const run = m && m.run ? new Date(m.run) : null;
    $('dm-status').textContent = run
      ? `${runWords(run)}${at ? `, T+${Math.round((at.getTime() - run.getTime()) / 3600000)}` : ''}`
      : '';
    if (at && clock.time() > at.getTime() && step === list.length - 1) {
      $('dm-status').textContent += `, ends before ${when.format(clock.time())}`;
    }
    if (SOLO) {
      const about = FW_DESK.currentEvent();
      const name = [$('dm-what').textContent, m ? FW_MAPPICK.shortName(m) : ''].filter(Boolean).join(', ');
      document.title = about ? `${name}: ${about.name}` : name;
      if (about) $('dm-status').textContent = [about.name, $('dm-status').textContent].filter(Boolean).join(', ');
    }
    syncHours();
    drawTabs();
    saveTabs();
    $('dm-lines').checked = lines;
    $('dm-lines').closest('label').hidden = !(info.kinds[kind] || {}).contours;
    legend();
  }

  function legend() {
    const host = $('dm-legend');
    const meta = info.kinds[kind] || {};
    host.innerHTML = '';
    const bands = meta.bands || [];
    if (kind === 'overview') {
      overviewLegend(host, meta);
      return;
    }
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

  /** One scale: its name and unit, the colours, the numbers along them. */
  function scale(name, colours, ticks) {
    const row = document.createElement('div');
    row.className = 'dm-scale';
    const label = document.createElement('span');
    label.textContent = name;
    const bar = document.createElement('span');
    bar.className = 'dm-scale-bar';
    bar.style.background = colours;
    for (const tick of ticks) {
      const mark = document.createElement('i');
      mark.style.left = `${tick.at * 100}%`;
      mark.textContent = String(tick.value).replace('-', '\u2212');
      bar.append(mark);
    }
    row.append(label, bar);
    return row;
  }

  /** The overview is five fields in one: this is the one place that says
      which colour and which line is what. */
  function overviewLegend(host, meta) {
    const bands = meta.bands || [];
    const count = bands.length;
    const steps = bands.map((b, i) => `${b.color} ${(i / count) * 100}% ${((i + 1) / count) * 100}%`);
    const ticks = bands.map((b, i) => ({ value: b.from, at: i / count })).filter((t) => t.value % 10 === 0);
    host.append(scale('Temperature, °C', `linear-gradient(to right, ${steps.join(', ')})`, ticks));
    const wet = document.createElement('div');
    wet.className = 'dm-wet';
    for (const o of meta.overlays || []) {
      const ramp = o.ramp.map(([at, colour]) => `${colour} ${at * 100}%`);
      wet.append(scale(`${o.label}, ${o.unit}`, `linear-gradient(to right, ${ramp.join(', ')})`, o.ticks || []));
    }
    host.append(wet);
    const keys = document.createElement('p');
    keys.className = 'dm-keys';
    for (const [look, words] of [['cloud', 'Cloud from 1/8'], ['white', 'Pressure, hPa'], ['black', '500 hPa height, gpdm']]) {
      const key = document.createElement('span');
      const sign = document.createElement('i');
      sign.className = `is-${look}`;
      key.append(sign, words);
      keys.append(key);
    }
    if (meta.desk_only) keys.append('Only the desk sees this map.');
    host.append(keys);
  }

  /** The next hour in, passing over any that failed, round to the start
      after the last; at the edge of what has loaded, wait for it. */
  function next() {
    const count = times().length;
    for (let n = 1; n <= count; n++) {
      const at = (step + n) % count;
      const state = stateOf(at);
      if (state === 'ready') {
        frameAt = performance.now();
        goTo(at);
        return;
      }
      if (state !== 'failed') break;
    }
    clearTimeout(timer);
    if (playing) timer = setTimeout(next, WAIT_MS);
  }

  /** `quiet`: another page plays on, or it already knows. */
  function play(on, quiet) {
    playing = on;
    clearTimeout(timer);
    if (!quiet) clock.played(on);
    playButton();
    if (on) next();
  }

  /** Pause while any map plays that this one follows. */
  function playButton() {
    const on = playing || clock.playing();
    // Drawn, not typed: iOS shows the pause character as a coloured emoji.
    $('dm-play').innerHTML = on
      ? '<svg viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false" style="display:block;margin:auto"><rect x="3.4" y="2.6" width="3.3" height="10.8" rx="0.8" fill="currentColor"/><rect x="9.3" y="2.6" width="3.3" height="10.8" rx="0.8" fill="currentColor"/></svg>'
      : '<svg viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false" style="display:block;margin:auto"><path d="M4.5 2.6v10.8L13.2 8z" fill="currentColor"/></svg>';
    $('dm-play').setAttribute('aria-pressed', String(on));
  }

  /** The maps part came into view (desk-panes.js): a map drawn while it
      was hidden has no size yet, so draw it now or let it measure again. */
  function shown() {
    const card = $('desk-maps');
    if (!info || card.hidden || !card.offsetWidth) return;
    if (!map) {
      draw();
      return;
    }
    map.invalidateSize();
    fence.home();
  }

  const lockBox = () => { $('dm-lock').checked = clock.on(); };

  /** 1× / 2× beside play, "Lock time" beside "Lines". */
  function addControls() {
    if (!$('dm-speed')) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'press is-small';
      button.id = 'dm-speed';
      const label = () => {
        button.textContent = `${speed}\u00d7`;
        button.title = `Playback speed ${speed}× (click to change)`;
        button.setAttribute('aria-label', button.title);
      };
      button.addEventListener('click', () => {
        speed = speed === 1 ? 2 : 1;
        label();
      });
      label();
      $('dm-play').after(button);
    }
    const label = document.createElement('label');
    label.className = 'dm-lines';
    label.title = 'All maps show the same time, in every tab and window';
    const lock = document.createElement('input');
    lock.type = 'checkbox';
    lock.id = 'dm-lock';
    lock.addEventListener('change', () => {
      clock.lock(lock.checked, timeOf(step), playing);
      playButton();
      draw();
    });
    label.append(lock, ' Lock time');
    $('dm-lines').closest('label').before(label);
    lockBox();
  }

  function boot() {
    if (!$('desk-maps') || !window.FW_MAPPICK || !window.L || !window.FW_DESK) return;
    clock = FW_DESKCLOCK.join({
      ready: () => times().length > 0,
      play: () => play(true),
      halt: () => play(false, true),
      follow,
    });
    addControls();
    restoreTabs();
    if (SOLO) FW_DESK.show('maps');
    $('dm-play').addEventListener('click', () => play(!(playing || clock.playing())));
    $('dm-open').addEventListener('click', () => openPicker($('dm-panel').hidden));
    document.addEventListener('click', (event) => {
      // Not when the click redrew the list it was in: that button is gone.
      if (!event.target.isConnected || $('dm-panel').hidden) return;
      if (!$('dm-panel').contains(event.target) && !$('dm-open').contains(event.target)) openPicker(false);
    });
    // Before the full screen's own Esc (fieldlayer.js): the choice closes first.
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape' || $('dm-panel').hidden) return;
      event.stopImmediatePropagation();
      openPicker(false);
    }, true);
    $('dm-lines').addEventListener('change', () => {
      lines = $('dm-lines').checked;
      draw();
    });
    // The legend and the hours come after the map and take from its height.
    if (window.ResizeObserver) new ResizeObserver(() => { if (map) map.invalidateSize(); }).observe($('dm-map'));
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        follow();
        clock.resume();
      } else if (playing && clock.on()) {
        play(false, true);
        clock.leave();
      } else if (playing) {
        play(false);
      }
    });
    // A new event in the bar: its maps (also the first one, after the login).
    FW_DESK.on('event', () => {
      if (playing) play(false);
      load();
    }, true);
    FW_DESK.on('pane', shown, true);
  }

  boot();
  window.FW_DESKMAPS = { load, shown };
})();
