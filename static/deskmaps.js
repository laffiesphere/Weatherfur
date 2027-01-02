/* Model maps on the furcaster desk (2026-11-28).

   The desk sees what the public sees plus the maps the admin keeps for the
   desk (/furcaster/api/maps, the "desk" level of app/mapping/maps.py). Same picker as
   the event page (mappick.js): what first, then the models that have it.

   Follows the event picked in the desk's bar (desk-core.js tells it). Since
   2026-12-13 the maps are a part of the desk of their own (desk-panes.js):
   beside the form on a wide screen, behind the Maps tab on a narrow one.
   Since 2026-12-26 the choice of parameter and model opens from a button
   over the map, which names both; the map has the room.
   Several maps can be open as tabs, each with its own parameter, model, hour
   and view, and any of them can be opened in a browser tab or popped out into
   a window of its own (2026-12-26, the browser tab 2026-12-31). Each tab has
   its own Leaflet map; "Group" shows them all at once, moving together (2027-01-01).
   With "Lock time" on, all of them show one hour (desk-clock.js, 2026-12-31).
   Natural Earth under the field (europe.js), no tile server. English only,
   like the rest of the desk. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const API = '/furcaster/api';
  const FRAME_MS = 800;
  const REFRESH_MS = 10 * 60000; // a new run comes every one to six hours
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
  // On the venue's clock (desk-zone.js), like the rest of the desk.
  const when = FW_DESK.formatter({ weekday: 'short', hour: '2-digit', minute: '2-digit' });
  // On a saved picture, which is read elsewhere and later: the year and the time zone too.
  const stamp = FW_DESK.formatter({ weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short' });
  const runFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  /** "12Z 28 Nov run", in UTC. */
  const runWords = (run) => `${String(run.getUTCHours()).padStart(2, '0')}Z ${runFmt.format(run)} run`;

  let info = null;
  let askedAt = 0; // when the server was last asked which maps there are
  let event = '';
  let playing = false;
  let timer = null;
  let clock = null; // the time all maps share while it is locked (desk-clock.js)
  let speed = 1; // playing at 1× or 2×
  let frameAt = 0; // when playing last moved on (performance.now)

  /* The tabs. What one shows:
       kind, model, own  own: the model the furcaster picked themselves
       step, lines       the hour's place in the model's list; isolines or not
       at, view          the hour and the view to start with, if any
     and what shows it, made when it first comes on show:
       tile, map         its place on the page and the Leaflet map there
       field             FW_FIELD: the page paints the numbers (2026-11-28)
       fence             holds the map inside the field (mapfence.js)
       steps             the hours loading in the background (FW_FIELD.steps)
       overlay, shownBox, credit, tabLink, wanted
     `it` is the selected one: the picker, the hours and the legend are its. */
  const MOST_TABS = 4;
  const TABS_KEY = 'fw.desk.maps';
  const asked = new URLSearchParams(location.search);
  const SOLO = Boolean(window.FW_DESK && FW_DESK.SOLO); // this window has nothing but maps
  const tabOf = (t) => ({ kind: t.kind || '', model: t.model || '', own: t.own || t.model || '', at: t.at || '', view: t.view || null, lines: t.lines !== false, step: 0 });
  let tabs = [tabOf({})];
  let it = tabs[0];
  let side = false; // "Group" is on: all maps side by side
  let lead = null; // the map under the hand: the others of the group follow its view
  let tabsDrawn = '';
  const wide = window.matchMedia('(min-width: 700px)');

  /** All maps on show at once: with two or more, and the room for them. */
  const beside = () => side && tabs.length > 1 && wide.matches;
  const onShow = () => (beside() ? tabs : [it]);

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
      // Its address has them all, the map and model of each in the same order.
      const models = asked.getAll('model');
      tabs = asked.getAll('map').slice(0, MOST_TABS).map((kind, i) => tabOf({ kind, model: models[i], at: asked.get('at') }));
      it = tabs[Number(asked.get('tab'))] || tabs[0];
      side = asked.has('side');
      return;
    }
    try {
      const saved = JSON.parse(localStorage.getItem(TABS_KEY) || 'null');
      if (saved && Array.isArray(saved.tabs) && saved.tabs.length) {
        tabs = saved.tabs.slice(0, MOST_TABS).map((t) => tabOf({ kind: String(t.kind || ''), model: String(t.model || '') }));
        it = tabs[Math.max(0, Math.min(tabs.length - 1, Number(saved.tab) || 0))];
        side = saved.side === true;
      }
    } catch (e) { /* private mode, or not ours */ }
  }

  /** The address of a page with only these maps, at the hour on show. */
  function pageOf(maps) {
    const m = current();
    const ask = new URLSearchParams();
    for (const t of maps) {
      ask.append('map', t.kind);
      ask.append('model', t.model);
    }
    ask.append('at', (m && m.times[it.step]) || '');
    if (maps.length > 1) ask.append('tab', maps.indexOf(it));
    if (maps.length > 1 && side) ask.append('side', 1);
    return `/furcaster?${ask}`;
  }

  function saveTabs() {
    if (it.tabLink) it.tabLink.href = pageOf([it]);
    if (SOLO) {
      // A reload shows the same maps again.
      history.replaceState(null, '', pageOf(tabs));
      return;
    }
    const now = tabs.map((t) => ({ kind: t.kind, model: t.model }));
    try {
      localStorage.setItem(TABS_KEY, JSON.stringify({ tab: tabs.indexOf(it), side, tabs: now }));
    } catch (e) { /* private mode */ }
  }

  /** Kind, model and hour of a tab, as far as this event has them. */
  function fit(t) {
    t.own = t.own || remembered();
    const kinds = FW_MAPPICK.kindsOf(offered(), info.order);
    if (kinds.indexOf(t.kind) < 0) t.kind = kinds[0];
    if (!t.model) t.model = t.own || info.default_model;
    fitModel(t);
    t.step = clock.time() ? nearest(clock.time(), t) : Math.max(0, ((current(t) || {}).times || []).indexOf(t.at));
    t.at = '';
  }

  /** Another tab is the selected one. */
  function showTab(t) {
    if (!clock.on()) play(false);
    openPicker(false);
    it = t;
    lead = t;
    if (clock.time()) t.step = nearest(clock.time(), t);
    picker();
    draw();
  }

  /** A copy of the selected map, with the choice open: what should it be? */
  function addTab() {
    const copy = tabOf(Object.assign({}, it, { view: it.map ? [it.map.getCenter(), it.map.getZoom()] : null }));
    copy.step = it.step;
    tabs.push(copy);
    showTab(copy);
    openPicker(true);
  }

  function closeTab(t) {
    const index = tabs.indexOf(t);
    tabs.splice(index, 1);
    drop(t);
    showTab(t === it ? tabs[Math.max(0, index - 1)] : it);
  }

  /** The tab's map off the page: closed, or another event. */
  function drop(t) {
    if (t.steps) t.steps.cancel();
    if (t.map) t.map.remove();
    if (t.credit) t.credit.remove();
    if (t.tile) t.tile.remove();
    for (const name of ['steps', 'map', 'credit', 'tile', 'overlay', 'field', 'fence', 'shownBox', 'tabLink', 'wanted']) t[name] = null;
  }

  /** A place on the page for every tab, those not on show hidden. */
  function arrange() {
    const host = $('dm-map');
    const shown = onShow();
    host.classList.toggle('is-side', shown.length > 1);
    host.dataset.maps = shown.length;
    for (const t of tabs) {
      if (!t.tile) makeTile(t, host);
      t.tile.hidden = shown.indexOf(t) < 0;
      t.tile.classList.toggle('is-on', t === it);
      if (t.credit) t.credit.hidden = t !== it;
      if (t.tile.hidden && t.steps) {
        t.steps.cancel();
        t.steps = null;
      }
    }
  }

  function makeTile(t, host) {
    t.tile = document.createElement('div');
    t.tile.className = 'dm-tile';
    const place = document.createElement('div');
    place.className = 'map';
    const name = document.createElement('p');
    name.className = 'dm-name';
    t.tile.append(place, name);
    // Before Leaflet sees the click: the map under the pointer is the selected one.
    t.tile.addEventListener('click', () => { if (t !== it && tabs.indexOf(t) >= 0) showTab(t); }, true);
    for (const hand of ['pointerdown', 'wheel', 'keydown']) t.tile.addEventListener(hand, () => { lead = t; }, { capture: true, passive: true });
    host.append(t.tile);
    // The legend and the hours come after the map and take from its height.
    if (window.ResizeObserver) new ResizeObserver(() => { if (t.map && place.offsetWidth) t.map.invalidateSize(); }).observe(place);
  }

  /** The map on show in a window of its own, for a second screen. */
  function popOut() {
    const opened = window.open(pageOf([it]), '_blank', 'popup,width=1100,height=800');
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
    const key = JSON.stringify([side, wide.matches, tabs.map((t) => (t === it ? '' : words(t)))]);
    if (key === tabsDrawn) return;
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
      box.className = `dm-tab${t === it ? ' is-on' : ''}`;
      if (t === it) {
        box.append($('dm-open'));
      } else {
        const [what, from] = words(t);
        const other = button('dm-other', '', `Show ${what}${from ? `, ${from}` : ''}`, () => {
          showTab(t);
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
      if (t === it && tabs.length > 1) box.append(button('dm-x', '\u00d7', `Close map ${i + 1}`, () => closeTab(t)));
      return box;
    });
    if (tabs.length < MOST_TABS) row.push(button('dm-add', '+', 'Another map', addTab));
    if (tabs.length > 1 && wide.matches) {
      const both = button('dm-side', 'Group', 'Group: show all maps at once', () => {
        side = !side;
        draw();
        together();
        $('dm-tabs').querySelector('.dm-side').focus();
      });
      both.setAttribute('aria-pressed', String(side));
      row.push(both);
    }
    $('dm-tabs').replaceChildren(...row);
  }

  /** The maps on show, to open again later: not the hour, which will be past. */
  const savedGroups = {
    suggest: () => [...new Set(tabs.map((t) => NAMES[t.kind] || t.kind))].join(', ').slice(0, 60),
    take: () => ({
      tab: tabs.indexOf(it),
      tabs: tabs.map((t) => ({ kind: t.kind, model: t.model, lines: t.lines })),
      event,
      view: it.map ? [it.map.getCenter(), it.map.getZoom()] : null,
    }),
    open(group) {
      play(false);
      tabs.forEach(drop);
      tabs = group.tabs.slice(0, MOST_TABS).map(tabOf);
      it = tabs[group.tab] || tabs[0];
      side = tabs.length > 1;
      tabs.forEach(fit);
      // The view belongs to the place: another event opens at its own.
      if (group.event === event) it.view = group.view;
      showTab(it);
    },
  };

  function offered() {
    return ((info && info.models) || []).filter((m) => (m.kinds || []).length);
  }

  function current(t = it) {
    return offered().find((m) => m.id === t.model) || null;
  }

  function times(t = it) {
    const m = current(t);
    return ((m && m.times) || []).map(
      (s) => new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13), +s.slice(13, 15)))
    );
  }

  /** The maps there are for the event; null without an answer. */
  async function ask() {
    askedAt = Date.now();
    try {
      return await fetch(`${API}/maps${event ? `?event=${encodeURIComponent(event)}` : ''}`, {
        credentials: 'same-origin',
        headers: { 'X-FW-Request': '1' },
        cache: 'no-store',
      });
    } catch (e) {
      return null;
    }
  }

  /** The newest runs and hours, while the desk stays open: every map keeps its
      place, its parameter and its hour. An hour that is over gives way to now. */
  async function refresh() {
    if (!info || document.hidden || Date.now() - askedAt < REFRESH_MS) return;
    const about = event;
    const response = await ask();
    if (!response || !response.ok) return; // what is on show is still good
    const fresh = await response.json();
    if (about !== event) return;
    // A model that is away for a moment stays on show as it was.
    const still = (t) => fresh.models.some((m) => m.id === t.model && (m.kinds || []).includes(t.kind) && (m.times || []).length);
    if (!tabs.every(still)) return;
    const hours = ({ models }) => JSON.stringify(models.map((m) => [m.id, m.run, m.times, m.kinds]));
    if (hours(fresh) === hours(info)) return;
    const at = tabs.map((t) => times(t)[t.step]);
    info = fresh;
    tabs.forEach((t, i) => { t.step = at[i] ? nearest(at[i].getTime(), t) : 0; });
    if (clock.time()) clock.set(timeOf(it.step));
    picker();
    draw();
  }

  async function load() {
    const chosen = window.FW_DESK ? FW_DESK.currentEvent() : null;
    const about = chosen ? chosen.slug : '';
    event = about;
    const response = await ask();
    if (about !== event) return; // another event was picked in the meantime
    const card = $('desk-maps');
    const none = (empty) => {
      card.hidden = empty;
      $('maps-none').hidden = !empty;
    };
    if (!response || !response.ok) {
      none(true);
      return;
    }
    const answer = await response.json();
    if (about !== event) return;
    info = answer;
    if (!offered().length) {
      none(true);
      return;
    }
    none(false);
    if (info.contours === false) for (const t of tabs) t.lines = false;
    // Another event is another place: every map starts afresh there. A map in
    // its own window starts at the hour it had at the desk (`at`).
    tabs.forEach(drop);
    fit(it);
    clock.start(timeOf(it.step));
    for (const t of tabs) if (t !== it) fit(t);
    lead = it;
    picker();
    draw();
    clock.resume();
  }

  /** The model on show lacks the kind: the furcaster's own if it has it, else the sharpest. */
  function fitModel(t = it) {
    const fits = FW_MAPPICK.modelsFor(offered(), t.kind);
    if (fits.length && !fits.some((m) => m.id === t.model)) {
      t.model = (fits.find((m) => m.id === t.own) || fits[0]).id;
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
        kind: it.kind,
        offered: info.models || [],
        catalogue: info.catalogue || [],
        model: it.model,
      },
      {
        kind: (key) => {
          const before = times()[it.step];
          it.kind = key;
          fitModel();
          realign(before);
          picker();
          draw();
          openPicker(false);
        },
        model: (id) => {
          const before = times()[it.step];
          it.model = id;
          it.own = id;
          // A greyed model (without the parameter on show) brings its first own.
          const chosen = offered().find((m) => m.id === id);
          if (chosen) it.kind = FW_MAPPICK.kindFor(chosen, it.kind, info.order);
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
    it.step = at ? nearest(at) : 0;
  }

  /** The step closest to a time in ms: models have different hours. */
  function nearest(at, t = it) {
    const off = times(t).map((x) => Math.abs(x.getTime() - at));
    return Math.max(0, off.indexOf(Math.min(...off)));
  }

  const timeOf = (index) => (times()[index] ? times()[index].getTime() : 0);

  /** Go to an hour, and take the other maps along when the time is locked. */
  function goTo(index) {
    it.step = index;
    clock.set(timeOf(index));
    draw();
  }

  /** The locked time changed elsewhere. */
  function follow() {
    playButton();
    lockBox();
    if (!clock.time() || !times().length || document.hidden) return;
    if (onShow().every((t) => t.map && t.step === nearest(clock.time(), t))) return;
    it.step = nearest(clock.time());
    draw();
  }

  function box(t) {
    const meta = info.kinds[t.kind] || {};
    return meta.bbox || info.bbox;
  }

  function ensureMap(t) {
    if (t.map) return;
    const host = t.tile.firstChild;
    if (!host.offsetWidth) return;
    t.map = L.map(host, { scrollWheelZoom: false, zoomSnap: 0, attributionControl: true });
    if (window.FW_EUROPE) {
      FW_EUROPE.addTo(t.map, { cities: true, land: !window.FW_FIELD });
      t.map.attributionControl.addAttribution(FW_EUROPE.ATTRIBUTION);
    }
    if (window.FW_FIELD) FW_FIELD.watermark(t.map);
    if (info.place && window.FW_FIELD && FW_FIELD.place) FW_FIELD.place(t.map, info.place.latitude, info.place.longitude);
    if (window.FW_MAPCREDIT) {
      t.credit = FW_MAPCREDIT.below(t.map, host);
      if (t.credit) t.credit.hidden = t !== it;
    }
    if (window.FW_FIELD) {
      t.field = FW_FIELD.create(t.map, {
        lines: t.lines,
        ground: groundOn(),
        format: (v) => `${Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)} ${(info.kinds[t.kind] || {}).unit || ''}`,
        label: () => NAMES[t.kind] || t.kind,
      });
      FW_FIELD.fullScreen(t.map, $('desk-maps'), {
        enter: () => 'Full screen',
        leave: () => 'Leave full screen',
        home: together, // the fence keeps a zoomed map's view, and opens any other anew
      });
      if (!SOLO) openButtons(t);
      L.DomEvent.on(cornerButton(t, 'button', 'dm-save', 'Save as an image', '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>'), 'click', saveImage);
    }
    const b = box(t);
    t.fence = FW_MAPFENCE.keep(t.map, info.place || { latitude: (b.min_lat + b.max_lat) / 2, longitude: (b.min_lon + b.max_lon) / 2 });
    linkViews(t);
  }

  /** The leading map moved: the others of the group go along, each as far
      as its own fence lets it. */
  function linkViews(t) {
    t.map.on('move', () => {
      if (t !== lead) return;
      for (const other of followers()) {
        if (!other.moving) other.map._moveStart(true, false);
        other.moving = true;
        // As Leaflet moves a map under a pinch: the picture painted rides along.
        other.map._move(t.map.getCenter(), zoomFor(other), { pinch: true, round: false });
      }
    });
    t.map.on('moveend', () => { if (t === lead) together(); });
  }

  const followers = () => (beside() ? tabs.filter((t) => t !== lead && t.map) : []);
  const zoomFor = (t) => Math.max(t.map.getMinZoom(), lead.map.getZoom());

  /** The whole group at the leading map's view. */
  function together() {
    if (!lead || !lead.map) return;
    for (const t of followers()) {
      t.moving = false;
      // `reset`: without it Leaflet only pans, and the event's dot stays where
      // it was before the maps moved.
      t.map.setView(lead.map.getCenter(), zoomFor(t), { animate: false, reset: true });
    }
  }

  /** Under the full-screen button: the map in a browser tab, and in its own
      window (not on a phone, which has no windows). The first is a link, so
      Ctrl + click and "copy link" work as on any other. */
  function openButtons(t) {
    t.tabLink = cornerButton(t, 'a', 'dm-newtab', 'Open in a new tab', '<path d="M10 5H5v14h14v-5M14 4h6v6M20 4l-9 9"/>');
    t.tabLink.target = '_blank';
    t.tabLink.rel = 'noopener';
    const popout = cornerButton(t, 'button', 'dm-popout', 'Open in its own window', '<path d="M8 8V4h12v11h-4M4 8h12v12H4zM4 11.5h12"/>');
    L.DomEvent.on(popout, 'click', popOut);
  }

  /** A button in the map's corner; the icon is drawn on 24 by 24. */
  function cornerButton(t, tag, name, title, icon) {
    const node = L.DomUtil.create(tag, `fw-full-btn dm-corner ${name}`);
    if (tag === 'button') node.type = 'button';
    node.title = title;
    node.setAttribute('aria-label', title);
    node.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>`;
    L.DomEvent.disableClickPropagation(node);
    const Control = L.Control.extend({ onAdd: () => node });
    t.map.addControl(new Control({ position: 'topright' }));
    return node;
  }

  /** The map on show as a picture. What it says comes from the field that is
      painted: the hour asked for may still be on its way. */
  async function saveImage() {
    const shown = it.field.field();
    if (!shown) return;
    const { kind: what, model: from, valid, run } = shown.header;
    const m = offered().find((x) => x.id === from) || { name: from };
    const at = new Date(valid);
    const lead = Math.round((at - new Date(run)) / 3600000);
    const about = FW_DESK.currentEvent();
    try {
      await FW_MAPSAVE.save(it.map, it.field, {
        what: `${NAMES[what] || what}, ${stamp.format(at)}, ${FW_MAPPICK.shortName(m)} ${runWords(new Date(run))}, T+${lead}`,
        source: m.attribution || m.name,
        name: ['weatherfur', about && about.slug, what, from, `${valid.slice(0, 13).replace('T', '-')}Z`].filter(Boolean).join('-'),
        spot: info.place ? [info.place.latitude, info.place.longitude] : null,
      });
    } catch (error) {
      $('dm-status').classList.add('is-error');
      $('dm-status').textContent = 'The image could not be saved.';
    }
  }

  /** The run in a map's address: the same hour of a newer run is another map. */
  const runOf = (m) => (m && m.run ? `&run=${encodeURIComponent(m.run)}` : '');

  function fieldUrl(at, t = it) {
    const m = current(t);
    const time = (m && m.times[at]) || '';
    return `${API}/map.field?model=${t.model}&kind=${t.kind}&time=${time}${runOf(m)}${event ? `&event=${encodeURIComponent(event)}` : ''}`;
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
  function loadSteps(t) {
    const urls = times(t).map((x, i) => fieldUrl(i, t));
    const key = urls.join(' ');
    if (t.steps && t.steps.key === key) {
      t.steps.from(t.step);
      return;
    }
    if (t.steps) t.steps.cancel();
    t.steps = FW_FIELD.steps(urls, {
      first: t.step,
      fetchOptions: HEADERS,
      concurrency: t === it ? 2 : 1,
      onChange: () => { if (t === it) syncHours(); },
    });
    t.steps.key = key;
    if (t === it) syncHours();
  }

  function stopSteps(t) {
    if (t.steps) t.steps.cancel();
    t.steps = null;
    if (t === it) syncHours();
  }

  /** 'waiting', 'loading', 'ready' or 'failed'; the server's picture loads as asked. */
  function stateOf(at, t = it) {
    return t.steps && t.field && drawsField() ? t.steps.state(at) : 'ready';
  }

  /** The same for playing: the maps beside this one come along, so wait for them. */
  function readyAt(at) {
    const own = stateOf(at);
    if (own !== 'ready' || !clock.on()) return own;
    const late = onShow().some((t) => t !== it && /waiting|loading/.test(stateOf(nearest(timeOf(at), t), t)));
    return late ? 'waiting' : own;
  }

  /** The event page's buttons: "now", then +1, +2, +3 ... (mappick.js). */
  function syncHours() {
    const list = times();
    FW_MAPPICK.hours($('dm-hours'), {
      count: list.length,
      step: it.step,
      label: (at) => FW_MAPPICK.lead(list, at, 'now'),
      title: (at) => when.format(list[at]),
      stateOf: (at) => stateOf(at),
      failed: 'did not load, click to try again',
    }, (at) => {
      play(false);
      goTo(at);
    });
  }

  function url(t) {
    const time = (current(t) && current(t).times[t.step]) || '';
    return `${API}/map.png?model=${t.model}&kind=${t.kind}&time=${time}&width=720&lines=${t.lines ? 1 : 0}${runOf(current(t))}${event ? `&event=${encodeURIComponent(event)}` : ''}`;
  }

  /** One tab's map, at its hour. */
  function paint(t) {
    ensureMap(t);
    if (!t.map) return;
    const b = box(t);
    const bounds = [[b.min_lat, b.min_lon], [b.max_lat, b.max_lon]];
    if (String(bounds) !== t.shownBox) {
      if (t.overlay) t.overlay.setBounds(bounds);
      t.shownBox = String(bounds);
    }
    // A regional model ends inside the box: held to its own part below.
    const partly = Boolean(t.field && drawsField() && current(t) && current(t).covers === 'part');
    t.fence.box(bounds, partly);
    if (t.view) t.map.setView(t.view[0], t.view[1], { animate: false });
    t.view = null;
    if (t.field) {
      t.field.lines(t.lines);
      t.field.ground(groundOn());
    }
    if (t.field && drawsField()) {
      if (t.overlay) t.map.removeLayer(t.overlay);
      t.overlay = null;
      const wanted = fieldUrl(t.step, t);
      t.wanted = wanted;
      t.field.show(wanted, HEADERS).then((drawn) => {
        if (partly && t.fence && wanted === t.wanted) t.fence.field(drawn);
        painted(t, wanted, true);
      }, () => painted(t, wanted, false));
      loadSteps(t); // then the other hours behind it
      return;
    }
    stopSteps(t);
    if (t.field) t.field.clear();
    if (t.overlay) {
      t.overlay.setUrl(url(t));
      return;
    }
    t.overlay = L.imageOverlay(url(t), bounds, {
      opacity: 0.78,
      interactive: false,
      pane: t.field && groundOn() ? 'fwfield' : 'overlayPane',
    }).addTo(t.map);
    t.overlay.on('load', () => painted(t, t.wanted, true));
    t.overlay.on('error', () => painted(t, t.wanted, false));
  }

  function painted(t, wanted, ok) {
    if (t === it) frameDone(ok);
    if (wanted !== t.wanted || !t.tile) return;
    if (!ok) t.wanted = ''; // asked for again at the next turn
    nameTile(t, ok);
  }

  /** On each of several maps: what it is, and the hour it is at. */
  function nameTile(t, ok) {
    const m = current(t);
    const at = times(t)[t.step];
    const name = document.createElement('b');
    name.textContent = NAMES[t.kind] || t.kind;
    const rest = [m ? FW_MAPPICK.shortName(m) : '', at ? when.format(at) : '', ok ? '' : 'did not load'].filter(Boolean).join(', ');
    t.tile.lastChild.replaceChildren(name, ` ${rest}`);
    t.tile.lastChild.classList.toggle('is-error', !ok);
  }

  function draw() {
    arrange();
    paint(it);
    nameTile(it, true);
    for (const t of onShow()) {
      if (t === it) continue;
      if (clock.time()) t.step = nearest(clock.time(), t);
      if (t.map && t.wanted === fieldUrl(t.step, t)) continue; // as it is
      const fresh = !t.map;
      paint(t);
      nameTile(t, true);
      if (fresh) together();
    }
    const list = times();
    const at = list[it.step];
    // The time alone: how far ahead it is stands on its button.
    $('dm-when').textContent = at ? when.format(at) : '';
    const m = current();
    // The button names the parameter and the model, the line beside it the
    // run: "12Z 28 Nov run, T+5", in UTC, the lead from it.
    $('dm-what').textContent = NAMES[it.kind] || it.kind;
    $('dm-model').textContent = m ? [FW_MAPPICK.shortName(m), FW_MAPPICK.km(m)].filter(Boolean).join(', ') : '';
    $('dm-open').title = m ? `${m.name}: choose another map or model` : '';
    const run = m && m.run ? new Date(m.run) : null;
    $('dm-status').textContent = run
      ? `${runWords(run)}${at ? `, T+${Math.round((at.getTime() - run.getTime()) / 3600000)}` : ''}`
      : '';
    if (at && clock.time() > at.getTime() && it.step === list.length - 1) {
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
    $('dm-lines').checked = it.lines;
    $('dm-lines').closest('label').hidden = !(info.kinds[it.kind] || {}).contours;
    legend();
  }

  function legend() {
    const host = $('dm-legend');
    const meta = info.kinds[it.kind] || {};
    host.innerHTML = '';
    const bands = meta.bands || [];
    if (it.kind === 'overview') {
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
      const at = (it.step + n) % count;
      const state = readyAt(at);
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
      was hidden has no size yet, so draw it now or let it measure again.
      Its fence keeps the view of a map the furcaster has moved. */
  function shown() {
    const card = $('desk-maps');
    if (!info || card.hidden || !card.offsetWidth) return;
    if (onShow().some((t) => !t.map)) {
      draw();
      return;
    }
    for (const t of onShow()) t.map.invalidateSize();
    together();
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
      clock.lock(lock.checked, timeOf(it.step), playing);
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
    FW_DESKGROUPS.button($('dm-saved'), savedGroups);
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
      it.lines = $('dm-lines').checked;
      draw();
    });
    wide.addEventListener('change', () => { if (info && it.map) draw(); });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        refresh();
        follow();
        clock.resume();
      } else if (playing && clock.on()) {
        play(false, true);
        clock.leave();
      } else if (playing) {
        play(false);
      }
    });
    setInterval(refresh, 60000); // asks the server when it is due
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
