/* Forecast models (clean round 2026-12-13; was "Area and models" in admin.js).

   The instance's own setup, /admin/api/instance (app/cons/instance.py):
     - your convention (one of the events) and the hub listing,
     - four short parts since 2026-12-26 (#models-parts): Forecast, Region,
       Models, Pollen and data; the save panel holds for all of them,
     - the site's forecast: automatic, the best chain for each event's region
       (app/providers/recommend.py, "recommended" in /instance), or one by hand,
     - the areas (boxes on a map) the events are in,
     - the models it may use (tiles, sortable, the domain on hover),
     - the forecast chain: which model the page shows, hour by hour, plus
       rain probability and fill-in; whether furcasters may switch it,
     - chains per event (saved into each event, /admin/api/events),
     - the pollen source, the data use, a connection test, the changes.

   One save panel (#models-bar) for this page and Model maps
   (admin-maps.js): it moves into whichever of the two is shown and lists
   what is unsaved, with the data use before -> after. ES2018. */
(function (A) {
  'use strict';

  const { $, el, clone, has, api, say, tag, info, number, whenTime, mb, baseLayers, germanBasemap, pinIcon } = A;

  /* ------------------------------------------------------------ dragging (2026-11-28) */

  /**
   * Drag something into an ordered list (the forecast chains): a row of the
   * list to a new place, or a "+ model" button to the place it should go.
   * Pointer events, so mouse, pen and finger alike. Nothing happens until
   * the pointer has moved a few pixels, so a click on a button still adds
   * at the end. onDrop(index) gets the place among the other rows.
   */
  function dragInto(event, source, list, onDrop, isRow) {
    if (event.button) return; // the main button, or a finger
    const x0 = event.clientX;
    const y0 = event.clientY;
    let started = false;
    let ghost = null;
    let marker = null;
    let index = -1;
    const rows = () => Array.prototype.filter.call(list.children, (li) =>
      li.tagName === 'LI' && !li.classList.contains('chain-drop') && !li.classList.contains('chain-empty') && li !== source);
    function move(e) {
      if (!started) {
        if (Math.hypot(e.clientX - x0, e.clientY - y0) < 6) return;
        started = true;
        const box = source.getBoundingClientRect();
        ghost = source.cloneNode(true);
        ghost.classList.add('drag-ghost');
        ghost.style.width = `${box.width}px`;
        document.body.append(ghost);
        marker = el('li', 'chain-drop');
        if (isRow) source.classList.add('is-dragging');
        document.documentElement.classList.add('is-dragging-chain');
      }
      e.preventDefault();
      ghost.style.transform = `translate(${e.clientX - 18}px, ${e.clientY - 16}px)`;
      const box = list.getBoundingClientRect();
      const near = e.clientX > box.left - 60 && e.clientX < box.right + 60 && e.clientY > box.top - 50 && e.clientY < box.bottom + 50;
      if (!near) {
        marker.remove();
        index = -1;
        return;
      }
      const others = rows();
      index = others.length;
      for (let i = 0; i < others.length; i++) {
        const b = others[i].getBoundingClientRect();
        if (e.clientY < b.top + b.height / 2) {
          index = i;
          break;
        }
      }
      list.insertBefore(marker, others[index] || null);
    }
    function swallow(e) {
      e.stopPropagation();
      e.preventDefault();
    }
    function end(e) {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', end);
      window.removeEventListener('pointercancel', end);
      if (!started) return;
      ghost.remove();
      marker.remove();
      source.classList.remove('is-dragging');
      document.documentElement.classList.remove('is-dragging-chain');
      // The click that follows a drag is not a click on the button.
      window.addEventListener('click', swallow, true);
      setTimeout(() => window.removeEventListener('click', swallow, true), 0);
      if (e.type === 'pointerup' && index >= 0) onDrop(index);
    }
    window.addEventListener('pointermove', move, { passive: false });
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
  }

  /** A row drags from its handle, or with a mouse from anywhere but its fields. */
  function draggableRow(row, list, items, index, done) {
    const grip = el('span', 'chain-grip', '⠿');
    grip.title = 'Drag to reorder';
    grip.setAttribute('aria-hidden', 'true');
    row.prepend(grip);
    row.addEventListener('pointerdown', (event) => {
      const onGrip = event.target === grip;
      if (!onGrip && (event.pointerType !== 'mouse' || event.target.closest('input, button, select, a'))) return;
      dragInto(event, row, list, (to) => {
        items.splice(to, 0, items.splice(index, 1)[0]);
        done();
      }, true);
    });
  }

  /** A "+ model" button can be dragged into the list at a place. */
  function draggablePick(button, list, items, make, done) {
    button.title = `${button.title ? `${button.title}. ` : ''}Click to add at the end, or drag into place.`;
    button.addEventListener('pointerdown', (event) => {
      dragInto(event, button, list, (to) => {
        items.splice(to, 0, make());
        done();
      }, false);
    });
  }

  /* ------------------------------------------------------------ one event's chain */

  /* Each event's own chain (2026-11-29): set here, saved with the save
     panel. pending: slug -> sources (null: the default). */
  const evForm = $('sec-models');
  const evc = { slug: '', want: '', pending: {}, byHand: false };
  evForm.addEventListener('submit', (event) => event.preventDefault());

  // The model catalogue as seen from the event being edited (/models?lat=&lon=):
  // which ones cover its place. `at` is the place it was read for.
  const evModels = { list: null, at: '' };

  function modelInfo(id) {
    return evModels.list ? evModels.list.models.find((m) => m.id === id) : null;
  }

  /* ---------- the chain ---------- */

  const chainState = { forecast: [], probability: [], fill: [], rest: {} };

  function chainFrom(sources) {
    const s = sources || {};
    const link = (item) => (typeof item === 'string' ? { model: item } : { model: item.model, until_h: item.until_h });
    chainState.forecast = (s.forecast || []).map(link);
    chainState.probability = (s.probability || []).map(link);
    chainState.fill = (s.fill || []).map((item) => (typeof item === 'string' ? item : item.model));
    chainState.rest = {};
    for (const key of Object.keys(s)) {
      if (['forecast', 'probability', 'fill'].indexOf(key) === -1) chainState.rest[key] = s[key];
    }
    if (!chainState.forecast.length) chainState.forecast = [{ model: 'mosmix' }];
  }

  function chainTo() {
    const link = (item) => (item.until_h ? { model: item.model, until_h: item.until_h } : item.model);
    const out = Object.assign({}, chainState.rest, { forecast: chainState.forecast.map(link) });
    if (chainState.probability.length) out.probability = chainState.probability.map(link);
    if (chainState.fill.length) out.fill = chainState.fill.slice();
    return out;
  }

  function renderList(host, items, part) {
    host.innerHTML = '';
    items.forEach((item, index) => {
      const id = typeof item === 'string' ? item : item.model;
      const info = modelInfo(id);
      const row = el('li');
      if (info && info.covers === false) row.classList.add('is-out');
      const name = el('div', 'name');
      name.append(el('b', null, info ? info.name : id));
      const bits = [];
      if (info) {
        bits.push(info.origin);
        if (info.grid_km) bits.push(`${info.grid_km} km grid`);
        bits.push(`${info.horizon_h} h ahead`);
        if (info.members) bits.push(`${info.members} members`);
        if (info.covers === false) bits.push(info.why);
      }
      name.append(el('small', null, bits.join(', ')));
      row.append(name);
      draggableRow(row, host, items, index, () => { renderChain(); chainTouched(); });
      if (part !== 'fill') {
        const until = el('label', 'until');
        until.append('until');
        const input = el('input');
        input.type = 'number';
        input.min = '1';
        input.max = '400';
        input.placeholder = 'end';
        input.value = item.until_h || '';
        input.addEventListener('change', () => {
          const n = parseInt(input.value, 10);
          item.until_h = n > 0 ? n : undefined;
          checkChain();
          chainTouched();
        });
        until.append(input, 'h');
        row.append(until);
      } else {
        row.append(el('span'));
      }
      const moves = el('div', 'moves');
      const button = (label, title, run) => {
        const b = el('button', null, label);
        b.type = 'button';
        b.title = title;
        b.setAttribute('aria-label', title);
        b.addEventListener('click', () => {
          run();
          chainTouched();
        });
        moves.append(b);
      };
      if (index > 0) button('↑', 'Earlier', () => { items.splice(index - 1, 0, items.splice(index, 1)[0]); renderChain(); });
      if (index < items.length - 1) button('↓', 'Later', () => { items.splice(index + 1, 0, items.splice(index, 1)[0]); renderChain(); });
      button('×', 'Take out', () => { items.splice(index, 1); renderChain(); });
      row.append(moves);
      host.append(row);
    });
  }

  function renderPicks(host, items, part) {
    host.innerHTML = '';
    if (!evModels.list) return;
    const taken = items.map((item) => (typeof item === 'string' ? item : item.model));
    for (const info of evModels.list.models) {
      if (taken.indexOf(info.id) !== -1 || info.retired || info.allowed === false) continue;
      const fits = part === 'probability' ? info.ensemble : !info.ensemble && (part === 'forecast' || info.id !== 'mosmix');
      if (!fits) continue;
      const add = el('button', info.covers === false ? 'is-out' : '', `+ ${info.name}`);
      add.type = 'button';
      add.title = info.covers === false ? info.why : `${info.origin}, ${info.horizon_h} h ahead`;
      add.addEventListener('click', () => {
        items.push(part === 'fill' ? info.id : { model: info.id });
        renderChain();
        chainTouched();
      });
      draggablePick(add, $(`chain-${part}`), items, () => (part === 'fill' ? info.id : { model: info.id }), () => { renderChain(); chainTouched(); });
      host.append(add);
    }
  }

  function renderChain() {
    const links = evForm.chain_mode.value === 'default' ? evDefault(evc.slug).forecast : chainState.forecast;
    chainBar($('ev-chain-bar'), links, instModel, { reaches: reachOf(evc.slug) });
    renderList($('chain-forecast'), chainState.forecast, 'forecast');
    renderList($('chain-probability'), chainState.probability, 'probability');
    renderList($('chain-fill'), chainState.fill, 'fill');
    renderPicks($('pick-forecast'), chainState.forecast, 'forecast');
    renderPicks($('pick-probability'), chainState.probability, 'probability');
    renderPicks($('pick-fill'), chainState.fill, 'fill');
    checkChain();
  }

  let checkTimer = 0;
  function checkChain() {
    clearTimeout(checkTimer);
    checkTimer = setTimeout(async () => {
      const host = $('chain-check');
      if (evForm.chain_mode.value !== 'own') {
        host.textContent = '';
        return;
      }
      if (!chainState.forecast.length) {
        host.textContent = 'The forecast needs at least one model.';
        return;
      }
      try {
        const result = await api('/sources/check', { method: 'POST', body: { sources: chainTo() } });
        host.textContent = result.ok
          ? result.warnings.length ? `Note: ${result.warnings.join(' ')}` : 'This chain is fine.'
          : `Not valid: ${result.error}`;
      } catch (problem) {
        host.textContent = problem.message;
      }
    }, 300);
  }

  for (const radio of evForm.querySelectorAll('input[name="chain_mode"]')) {
    radio.addEventListener('change', () => {
      const mode = evForm.chain_mode.value;
      if (mode === 'recommended') chainFrom(recFor(evc.slug));
      // By hand starts from what the event shows now, not from nothing.
      if (mode === 'own' && !evc.byHand) chainFrom(evShown(evc.slug));
      evc.byHand = mode === 'own';
      $('chain-own').hidden = mode !== 'own';
      renderChain();
      chainTouched();
    });
  }

  /* ------------------------------------------------------------ area and models (2026-11-24) */

  const inst = {
    data: null,
    areas: [],
    sel: 0,
    boxes: [],
    allowed: [],
    // Automatic: the best chain per region; `chain` counts only by hand.
    auto: true,
    chain: { forecast: [], probability: [], fill: [] },
    mayswitch: false,
    venue: { event: '', name: '', latitude: '', longitude: '', image: '' },
    venueChanged: false,
    events: [],
    hub: true,
    pollen: 'auto',
    // Low spec mode (2026-12-21, app/switches.py): the choice and what is saved.
    lowSpec: false,
    lowSpecSaved: false,
    pin: null,
    map: null,
    domain: null,
    placesLayer: null,
    timer: 0,
    dirty: false,
  };


  const COVER_WORD = { full: 'covers the area', partial: 'part of the area', none: 'outside' };


  /* ---------- the four parts (2026-12-26) ---------- */

  function showPart(name) {
    for (const part of document.querySelectorAll('#tab-models .sub-part')) part.hidden = part.dataset.part !== name;
    for (const button of document.querySelectorAll('#models-parts [data-part-go]')) {
      const on = button.dataset.partGo === name;
      button.setAttribute('aria-selected', String(on));
      button.tabIndex = on ? 0 : -1;
    }
    if (!inst.data) return;
    // Drawn while hidden, both had no width to go by.
    if (name === 'region' && inst.map) {
      inst.map.invalidateSize();
      fitAreas();
    }
    if (name === 'forecast') renderChainParts();
  }
  $('models-parts').addEventListener('click', (event) => {
    const button = event.target.closest('[data-part-go]');
    if (button) showPart(button.dataset.partGo);
  });
  $('models-parts').addEventListener('keydown', (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const all = Array.from(document.querySelectorAll('#models-parts [data-part-go]'));
    const next = all[(all.indexOf(document.activeElement) + step + all.length) % all.length];
    next.focus();
    showPart(next.dataset.partGo);
  });

  /* ---------- the recommended chains ---------- */

  const recommended = () => (inst.data && inst.data.recommended) || { default: null, events: {} };
  const recFor = (slug) => (recommended().events[slug] || {}).sources || null;
  /** The models that reach an event; null when not known (then all count). */
  const reachOf = (slug) => (recommended().events[slug] || {}).reaches || null;

  /* Two chains that show an event the same: models that do not reach it and
     backups that never get an hour within its 14 days make no difference. */
  const SHOWN_H = 336;
  function shownAt(slug, sources) {
    const reaches = reachOf(slug);
    const there = (id) => !reaches || reaches.indexOf(id) !== -1;
    const parts = spans((sources && sources.forecast) || [], instModel, reaches).parts
      .filter((p) => p.from < SHOWN_H).map((p) => [p.id, p.from, Math.min(p.to, SHOWN_H)]);
    const rain = ((sources && sources.probability) || []).map(linkId).filter(there);
    return JSON.stringify([parts, rain]);
  }
  const linkId = (item) => (typeof item === 'string' ? item : item.model);

  /** What an event shows now, saved or not: its own chain or the site's. */
  function evShown(slug) {
    const raw = inst.events.find((item) => item.slug === slug);
    return (raw && evSources(raw)) || evDefault(slug);
  }
  /** Events that show something else than is best for their region. */
  function evBetter() {
    return inst.events.filter((raw) => recFor(raw.slug) && shownAt(raw.slug, recFor(raw.slug)) !== shownAt(raw.slug, evShown(raw.slug)));
  }

  /** Every model in the forecast now: the chain by hand, or each event's. */
  function usedIds() {
    const chains = inst.auto ? inst.events.map((raw) => evShown(raw.slug)) : [instChainOut()];
    const ids = [];
    for (const src of chains) {
      for (const part of ['forecast', 'probability', 'fill']) ids.push(...(src[part] || []).map(linkId));
    }
    return ids.filter((id, i) => ids.indexOf(id) === i);
  }

  /** The models of a chain a person took over count as allowed. */
  function allowAll(src) {
    for (const part of ['forecast', 'probability', 'fill']) {
      for (const id of (src[part] || []).map(linkId)) if (inst.allowed.indexOf(id) === -1) { inst.allowed.push(id); inst.dirty = true; }
    }
  }

  /** "ICON-D2, then ICON-EU to 78 h, then IFS HRES" */
  function inWords(forecast) {
    return forecast.map((link) => {
      const m = instModel(linkId(link));
      return `${m ? m.name.replace(/^(DWD|NOAA|ECMWF|Météo-France|Met Office) /, '') : linkId(link)}${link.until_h ? ` to ${link.until_h} h` : ''}`;
    }).join(', then ');
  }

  /** The site's choice: automatic by region, or one chain by hand. */
  function renderSiteMode() {
    for (const radio of document.querySelectorAll('input[name="site_mode"]')) radio.checked = (radio.value === 'auto') === inst.auto;
    $('site-auto').hidden = !inst.auto;
    $('site-hand').hidden = inst.auto;
    const list = $('region-list');
    if (!list.childNodes.length) {
      for (const region of recommended().regions || []) list.append(el('dt', null, region.name), el('dd', null, inWords(region.forecast)));
    }
    const better = evBetter();
    $('ev-rec-box').hidden = !better.length;
    if (better.length) {
      $('ev-rec-title').textContent = better.length === 1 ? 'One event does not have the best models for its region' : `${better.length} events do not have the best models for their region`;
      $('ev-rec-why').textContent = better.map((raw) => raw.short_name || raw.name).join(', ');
    }
  }

  for (const radio of document.querySelectorAll('input[name="site_mode"]')) {
    radio.addEventListener('change', () => {
      inst.auto = radio.value === 'auto';
      // By hand starts from the main event's chain, not from nothing.
      if (!inst.auto && !inst.chain.forecast.length && recommended().default) {
        instChainIn(recommended().default);
        allowAll(recommended().default);
      }
      instChanged();
    });
  }

  $('ev-rec-use').addEventListener('click', () => {
    for (const raw of evBetter()) {
      const rec = recFor(raw.slug);
      // Where the site's own chain does the same, no chain of its own.
      const want = shownAt(raw.slug, rec) === shownAt(raw.slug, evDefault(raw.slug)) ? null : clone(rec);
      if (want) allowAll(want);
      if (chainKey(want) === chainKey(raw.sources || null)) delete evc.pending[raw.slug];
      else evc.pending[raw.slug] = want;
    }
    if (evc.slug) openEvChain(evc.slug);
    instChanged();
    refreshBar();
  });

  function instModel(id) {
    const list = (inst.data && inst.data.models) || [];
    for (const m of list) if (m.id === id) return m;
    return null;
  }

  function instChainOut() {
    const link = (item) => (item.until_h ? { model: item.model, until_h: item.until_h } : item.model);
    const out = { forecast: inst.chain.forecast.map(link) };
    if (inst.chain.probability.length) out.probability = inst.chain.probability.map(link);
    if (inst.chain.fill.length) out.fill = inst.chain.fill.slice();
    return out;
  }

  function instChainIn(sources) {
    const s = sources || {};
    const link = (item) => (typeof item === 'string' ? { model: item } : { model: item.model, until_h: item.until_h });
    inst.chain.forecast = (s.forecast || []).map(link);
    inst.chain.probability = (s.probability || []).map(link);
    inst.chain.fill = (s.fill || []).map((item) => (typeof item === 'string' ? item : item.model));
  }

  function venueOut() {
    const v = inst.venue;
    const lat = parseFloat(v.latitude);
    const lon = parseFloat(v.longitude);
    if (!v.name.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) return null;
    const out = { name: v.name.trim(), latitude: lat, longitude: lon, image: v.image || '' };
    if (v.event) out.event = v.event;
    return out;
  }

  function instBody() {
    return {
      areas: inst.areas,
      allowed: inst.allowed,
      // None: the best chain per region.
      sources: inst.auto ? {} : instChainOut(),
      furcasters_may_switch: inst.mayswitch,
      venue: venueOut(),
      hub_listed: inst.hub,
      pollen: inst.pollen,
      // For the review's estimate only; saved through /switches.
      low_spec: inst.lowSpec,
      note: $('inst-note').value.trim(),
    };
  }

  /* The venue is one of the events (2026-11-28): the admin picks it, and
     its name, place and picture come from the event. With no events at all
     the tab sends the admin to "Add an event" first. */
  function uploaded(url) {
    return typeof url === 'string' && /^\/uploads\/.+\.webp$/.test(url) ? url : '';
  }

  function venueFrom(raw) {
    const loc = raw.location || {};
    const cover = raw.cover && typeof raw.cover === 'object' ? raw.cover.image : raw.cover;
    const logo = raw.partner && raw.partner.logo;
    return {
      event: raw.slug,
      name: `${raw.name}${loc.name ? `, ${loc.name}` : ''}`.slice(0, 80),
      latitude: loc.latitude === undefined ? '' : String(loc.latitude),
      longitude: loc.longitude === undefined ? '' : String(loc.longitude),
      image: uploaded(cover) || uploaded(logo),
    };
  }

  function venueEvent() {
    return inst.events.find((raw) => raw.slug === inst.venue.event) || null;
  }

  /* No venue saved yet: the biggest convention that is not a sample, else
     the first convention, else the first event. */
  function firstVenue(areas) {
    const inside = (raw) => {
      const loc = raw.location || {};
      return (areas || []).some((a) => loc.latitude >= a[0] && loc.latitude <= a[2] && loc.longitude >= a[1] && loc.longitude <= a[3]);
    };
    // Inside the saved area first: a venue outside it cannot be saved.
    const list = inst.events.some(inside) ? inst.events.filter(inside) : inst.events;
    const cons = list.filter((raw) => (raw.kind || raw.tier) === 'convention');
    const real = cons.filter((raw) => !raw.sample);
    const pick = (real.length ? real : cons.length ? cons : list).slice()
      .sort((x, y) => (y.attendance || 0) - (x.attendance || 0))[0];
    return pick || null;
  }

  function showVenue() {
    const v = inst.venue;
    const select = $('venue-event');
    select.innerHTML = '';
    for (const raw of inst.events) {
      const loc = raw.location || {};
      const option = el('option', null, `${raw.name}${loc.city ? `, ${loc.city}` : ''}${raw.sample ? ' (sample)' : ''}`);
      option.value = raw.slug;
      select.append(option);
    }
    const own = venueEvent();
    if (!own && v.name) {
      // Saved before the venue came from the events: kept until one is chosen.
      const option = el('option', null, `${v.name} (typed in earlier, not an event)`);
      option.value = '';
      select.prepend(option);
    }
    select.value = own ? own.slug : '';
    const loc = own ? own.location || {} : {};
    const where = own
      ? [loc.name, loc.city, loc.country].filter(Boolean).join(', ')
      : v.name;
    const lat = parseFloat(v.latitude);
    const lon = parseFloat(v.longitude);
    $('venue-where').textContent = `${where || ''}${Number.isFinite(lat) && Number.isFinite(lon) ? ` (${lat.toFixed(3)}, ${lon.toFixed(3)})` : ''}`;
    $('venue-edit').hidden = !own;
    germanBasemap(inst.map, Boolean(own && evGerman(own)));
    renderInstLook();
    $('hub-listed').checked = inst.hub;
    drawPin();
  }

  /* "How it looks" beside Forecast models: the convention's own card. */
  function renderInstLook() {
    const host = $('inst-preview');
    host.innerHTML = '';
    const own = venueEvent();
    if (!own) {
      host.append(el('p', 'note', 'Choose your convention to see it here.'));
      return;
    }
    host.append(A.events.card(own, (inst.checked || {})[own.slug], { preview: true }));
  }

  function drawPin() {
    if (!inst.map) return;
    const lat = parseFloat(inst.venue.latitude);
    const lon = parseFloat(inst.venue.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      if (inst.pin) inst.pin.remove();
      inst.pin = null;
      return;
    }
    if (!inst.pin) {
      inst.pin = L.marker([lat, lon], { icon: pinIcon(), zIndexOffset: 1000, title: inst.venue.name || 'Your venue' }).addTo(inst.map);
    }
    inst.pin.setLatLng([lat, lon]);
  }

  $('venue-event').addEventListener('change', () => {
    const raw = inst.events.find((item) => item.slug === $('venue-event').value);
    if (!raw) return;
    inst.venue = venueFrom(raw);
    showVenue();
    centreOnVenue(false); // an area goes along with its convention (2026-11-29)
  });
  $('venue-edit').addEventListener('click', () => {
    const raw = venueEvent();
    if (!raw) return;
    A.show('events');
    A.events.open(raw);
  });
  $('venue-add').addEventListener('click', () => {
    A.show('events');
    A.events.open(null);
  });
  $('hub-listed').addEventListener('change', () => { inst.hub = $('hub-listed').checked; $('hub-out').hidden = inst.hub; inst.dirty = true; renderUse(); });

  /* No events yet: "Add an event" first, the area and models wait. */
  function addConFirst() {
    A.show('events');
    A.events.open(null);
    say($('editor-message'), 'Add your convention first: the area and the models start around its place. Then come back to Forecast models.', 'warn');
  }

  async function loadInstance() {
    try {
      const both = await Promise.all([api('/instance'), api('/events')]);
      const data = both[0];
      inst.events = (both[1].events || []).filter((raw) => raw.location);
      inst.checked = both[1].checked || {};
      evc.pending = {};
      if (!inst.events.length) {
        addConFirst();
        return;
      }
      inst.data = data;
      inst.savedEst = data.estimate;
      const cur = data.current || {};
      const saved = cur.areas || (cur.area ? [cur.area] : null);
      inst.areas = (saved || [data.suggested_area]).map((a) => a.slice());
      inst.sel = Math.min(inst.sel, inst.areas.length - 1);
      inst.allowed = (cur.allowed || []).slice();
      instChainIn(cur.sources || null);
      inst.auto = Boolean(data.automatic);
      inst.mayswitch = Boolean(cur.furcasters_may_switch);
      inst.pollen = cur.pollen || 'auto';
      inst.lowSpecSaved = Boolean(data.switches && data.switches.low_spec);
      inst.lowSpec = inst.lowSpecSaved;
      const v = cur.venue || {};
      inst.venue = { event: v.event || '', name: v.name || '', latitude: v.latitude === undefined ? '' : String(v.latitude), longitude: v.longitude === undefined ? '' : String(v.longitude), image: v.image || '' };
      // The saved venue follows its event: renamed, moved or a new picture.
      const linked = venueEvent();
      const first = !v.name ? firstVenue(saved) : null;
      if (linked || first) inst.venue = venueFrom(linked || first);
      // Compared as the server keeps it (name trimmed, five decimals): the
      // raw event values always differed, so every visit was "not saved".
      const same = (a, b) => {
        if (!a || !b) return !a && !b;
        const r = (x) => Math.round(Number(x) * 1e5) / 1e5;
        return String(a.name || '').trim() === String(b.name || '').trim()
          && r(a.latitude) === r(b.latitude) && r(a.longitude) === r(b.longitude)
          && String(a.image || '') === String(b.image || '') && String(a.event || '') === String(b.event || '');
      };
      inst.venueChanged = Boolean(first) || Boolean(linked && !same(venueOut(), v));
      // Opt-out (2026-11-25): listed unless the admin unticked it.
      inst.hub = !(cur.hub && cur.hub.listed === false);
      $('hub-out').hidden = inst.hub;
      if (data.hub_url) {
        $('hub-link').href = data.hub_url;
        $('hub-link').textContent = data.hub_url.replace(/^https?:\/\//, '');
      }
      showDiscord(data.discord_url);
      inst.dirty = Boolean(inst.venueChanged);
      $('setup-hello').hidden = Boolean(data.set_up);
      $('inst-furcasters').checked = inst.mayswitch;
      showPollen();
      showLowSpec();
      renderInstance();
      instMap();
      showVenue();
      renderEvChains();
      const want = evc.want || evc.slug;
      evc.want = '';
      if (want && inst.events.some((raw) => raw.slug === want)) {
        showPart('forecast');
        openEvChain(want);
        setTimeout(() => $('sec-models').scrollIntoView({ block: 'start', behavior: 'smooth' }), 80);
      } else {
        evc.slug = '';
        renderEvChains();
      }
      loadInstHealth();
    } catch (problem) {
      say($('inst-message'), problem.message, 'error');
    }
  }

  function instChanged() {
    inst.dirty = true;
    reviewSoon();
    renderChainParts();
  }

  /* The server's look at the choice as it stands: costs, problems. */
  function reviewSoon() {
    clearTimeout(inst.timer);
    inst.timer = setTimeout(async () => {
      try {
        const data = await api('/instance/review', { method: 'POST', body: instBody() });
        // A box that cannot be saved answers only its problems (2026-11-30).
        inst.data = Object.assign({}, inst.data, { warnings: [] }, data);
        renderInstance();
      } catch (problem) {
        say($('inst-message'), problem.message, 'error');
      }
    }, 250);
  }

  /* ---------- the map ----------
     Several areas (2026-11-30): inst.areas is a list of boxes [s, w, n, e],
     inst.sel the one the numbers below the map edit. Each box has its two
     corners and a middle handle; a corner stops at the size limit, so a box
     can no longer be dragged into a refusal. */

  const AREA_BLUE = '#2f6fd8';
  const AREA_RED = '#c93a3f';
  const r2 = (v) => Math.round(v * 100) / 100;

  function areaCap() {
    return (inst.data && inst.data.max_span_deg) || [99, 99];
  }

  function areaOver(a) {
    const cap = areaCap();
    return a[2] - a[0] > cap[0] + 1e-9 || a[3] - a[1] > cap[1] + 1e-9;
  }

  function selArea() {
    return inst.areas[inst.sel] || inst.areas[0];
  }

  function areasBounds() {
    const s = Math.min(...inst.areas.map((a) => a[0]));
    const w = Math.min(...inst.areas.map((a) => a[1]));
    const n = Math.max(...inst.areas.map((a) => a[2]));
    const e = Math.max(...inst.areas.map((a) => a[3]));
    return [[s, w], [n, e]];
  }

  function fitAreas() {
    if (inst.map) inst.map.fitBounds(areasBounds(), { padding: [30, 30] });
  }

  function instMap() {
    if (!window.L) return;
    if (!inst.map) {
      inst.map = L.map('area-map', { worldCopyJump: false, zoomControl: true });
      FW_MAPFENCE.world(inst.map);
      baseLayers(inst.map);
      inst.placesLayer = L.layerGroup().addTo(inst.map);
    }
    buildBoxes();
    germanBasemap(inst.map, Boolean(venueEvent() && evGerman(venueEvent())));
    fitAreas();
    setTimeout(() => inst.map.invalidateSize(), 60);
  }

  /* One rectangle, two corners and a mover per area, made afresh whenever
     an area is added or removed. */
  function buildBoxes() {
    if (!inst.map) return;
    for (const box of inst.boxes) {
      box.rect.remove();
      box.corners.forEach((corner) => corner.remove());
      box.mover.remove();
    }
    inst.boxes = inst.areas.map((a, i) => makeBox(a, i));
    drawArea();
    renderAreaList();
  }

  function makeBox(a, i) {
    const handle = () => L.divIcon({ className: 'area-handle', iconSize: [16, 16], iconAnchor: [8, 8] });
    const rect = L.rectangle([[a[0], a[1]], [a[2], a[3]]], { color: AREA_BLUE, weight: 2, fillOpacity: 0.1, className: 'area-box' }).addTo(inst.map);
    const corners = [L.marker([a[0], a[1]], { draggable: true, icon: handle(), title: 'South-west corner' }),
      L.marker([a[2], a[3]], { draggable: true, icon: handle(), title: 'North-east corner' })];
    corners.forEach((corner, which) => {
      corner.addTo(inst.map);
      corner.on('dragstart', () => selectArea(i));
      corner.on('drag', () => areaFromCorner(i, which, false));
      corner.on('dragend', () => areaFromCorner(i, which, true));
    });
    // The whole box moves: by its middle handle (also by touch), or by
    // pressing on the box itself and dragging.
    const many = inst.areas.length > 1;
    const moveIcon = L.divIcon({
      className: 'area-mover',
      iconSize: [26, 26],
      iconAnchor: [13, 13],
      html: `<span>&#x2725;</span>${many ? `<b class="area-num">${i + 1}</b>` : ''}`,
    });
    const mover = L.marker(areaMiddle(a), { draggable: true, icon: moveIcon, title: many ? `Move area ${i + 1}` : 'Move the area', zIndexOffset: 500 }).addTo(inst.map);
    let from = null;
    mover.on('dragstart', () => { selectArea(i); from = { at: mover.getLatLng(), area: inst.areas[i].slice() }; });
    mover.on('drag', () => { if (from) shiftArea(i, from, mover.getLatLng(), false); });
    mover.on('dragend', () => { if (from) shiftArea(i, from, mover.getLatLng(), true); from = null; });
    rect.on('mousedown', (event) => {
      L.DomEvent.stop(event);
      selectArea(i);
      inst.map.dragging.disable();
      const start = { at: event.latlng, area: inst.areas[i].slice() };
      const move = (e) => shiftArea(i, start, e.latlng, false);
      const up = (e) => {
        inst.map.off('mousemove', move);
        inst.map.dragging.enable();
        shiftArea(i, start, e.latlng || start.at, true);
      };
      inst.map.on('mousemove', move);
      inst.map.once('mouseup', up);
    });
    rect.on('click', (event) => L.DomEvent.stop(event));
    return { rect, corners, mover };
  }

  function selectArea(i) {
    if (inst.sel === i) return;
    inst.sel = i;
    drawArea();
    renderAreaList();
  }

  function areaMiddle(a) {
    return [(a[0] + a[2]) / 2, (a[1] + a[3]) / 2];
  }

  function shiftArea(i, from, to, final) {
    let dLat = to.lat - from.at.lat;
    const dLon = to.lng - from.at.lng;
    const a = from.area;
    dLat = Math.max(-90 - a[0], Math.min(90 - a[2], dLat));
    inst.areas[i] = [r2(a[0] + dLat), r2(a[1] + dLon), r2(a[2] + dLat), r2(a[3] + dLon)];
    drawArea(i);
    if (final) instChanged();
  }

  /* The dragged corner stops where the box reaches the size limit: the
     other corner stays put. */
  function areaFromCorner(i, which, final) {
    const box = inst.boxes[i];
    const fixed = box.corners[1 - which].getLatLng();
    const moved = box.corners[which].getLatLng();
    const cap = areaCap();
    const lat = Math.max(fixed.lat - cap[0], Math.min(fixed.lat + cap[0], moved.lat));
    const lon = Math.max(fixed.lng - cap[1], Math.min(fixed.lng + cap[1], moved.lng));
    inst.areas[i] = [r2(Math.min(fixed.lat, lat)), r2(Math.min(fixed.lng, lon)), r2(Math.max(fixed.lat, lat)), r2(Math.max(fixed.lng, lon))];
    drawArea();
    if (final) instChanged();
  }

  /* ``moving``: the index of the box whose mover is being dragged, which
     keeps its place under the pointer. */
  function drawArea(moving) {
    inst.areas.forEach((a, i) => {
      const box = inst.boxes[i];
      if (!box) return;
      box.rect.setBounds([[a[0], a[1]], [a[2], a[3]]]);
      if (moving !== i) box.mover.setLatLng(areaMiddle(a));
      box.corners[0].setLatLng([a[0], a[1]]);
      box.corners[1].setLatLng([a[2], a[3]]);
      const picked = i === inst.sel && inst.areas.length > 1;
      box.rect.setStyle({ color: areaOver(a) ? AREA_RED : AREA_BLUE, weight: picked ? 3 : 2, fillOpacity: picked ? 0.16 : 0.1 });
    });
    const a = selArea();
    ['s', 'w', 'n', 'e'].forEach((k, i) => {
      const input = $(`area-${k}`);
      if (document.activeElement !== input) input.value = a[i];
    });
    const cap = areaCap();
    const over = inst.areas.some(areaOver);
    const km = (box) => {
      const midLat = ((box[0] + box[2]) / 2) * Math.PI / 180;
      return [Math.round((box[3] - box[1]) * 111.2 * Math.cos(midLat)), Math.round((box[2] - box[0]) * 111.2)];
    };
    const size = km(a);
    const which = inst.areas.length > 1 ? `Area ${inst.sel + 1}: ` : '';
    const total = inst.data && inst.data.area_km2 ? `, about ${number.format(inst.data.area_km2)} km²${inst.areas.length > 1 ? ' in all' : ''}` : '';
    $('area-size').textContent = `${which}${number.format(size[0])} km west to east, ${number.format(size[1])} km north to south${total}. ` +
      `Each area at most ${cap[0]}° north to south and ${cap[1]}° west to east${over ? ': one is larger, make it smaller or split it into two areas.' : '.'}`;
    $('area-size').classList.toggle('is-bad', over);
    for (const chip of document.querySelectorAll('#area-list .area-chip')) {
      const i = Number(chip.dataset.index);
      const s = inst.areas[i] && km(inst.areas[i]);
      const label = chip.querySelector('.area-chip-size');
      if (s && label) label.textContent = `${number.format(s[0])} × ${number.format(s[1])} km`;
    }
  }

  /* The list under the map: pick, remove. */
  function renderAreaList() {
    const host = $('area-list');
    host.innerHTML = '';
    host.hidden = inst.areas.length < 2;
    const max = (inst.data && inst.data.max_areas) || 8;
    $('area-add').disabled = inst.areas.length >= max;
    $('area-add').title = inst.areas.length >= max ? `At most ${max} areas` : 'A second region: another box on the map';
    if (inst.areas.length < 2) return;
    inst.areas.forEach((a, i) => {
      const chip = el('span', `area-chip${i === inst.sel ? ' is-on' : ''}`);
      chip.dataset.index = String(i);
      const pick = el('button', 'area-chip-pick');
      pick.type = 'button';
      pick.append(el('b', null, `Area ${i + 1}`), el('span', 'area-chip-size', ''));
      pick.addEventListener('click', () => {
        selectArea(i);
        if (inst.map) inst.map.fitBounds([[a[0], a[1]], [a[2], a[3]]], { padding: [30, 30], maxZoom: 7 });
      });
      const drop = el('button', 'area-chip-drop', '×');
      drop.type = 'button';
      drop.title = `Remove area ${i + 1}`;
      drop.setAttribute('aria-label', `Remove area ${i + 1}`);
      drop.addEventListener('click', () => {
        inst.areas.splice(i, 1);
        inst.sel = Math.min(inst.sel, inst.areas.length - 1);
        buildBoxes();
        instChanged();
      });
      chip.append(pick, drop);
      host.append(chip);
    });
    drawArea();
  }

  ['s', 'w', 'n', 'e'].forEach((k, i) => {
    $(`area-${k}`).addEventListener('change', (event) => {
      const v = parseFloat(event.target.value);
      if (!Number.isFinite(v)) return;
      selArea()[i] = v;
      drawArea();
      instChanged();
    });
  });

  /* A new box: around the first event no area holds yet, else beside the
     chosen one, else in the middle of the map. */
  $('area-add').addEventListener('click', () => {
    if (!inst.data) return;
    const inside = (lat, lon) => inst.areas.some((a) => lat >= a[0] && lat <= a[2] && lon >= a[1] && lon <= a[3]);
    const left = (inst.data.places || []).find((p) => !p.venue && !p.sample && !inside(p.latitude, p.longitude))
      || (inst.data.places || []).find((p) => !p.venue && !inside(p.latitude, p.longitude));
    let lat;
    let lon;
    if (left) {
      lat = left.latitude;
      lon = left.longitude;
    } else if (inst.map) {
      const c = inst.map.getCenter();
      lat = c.lat;
      lon = c.lng;
    } else {
      const a = selArea();
      lat = (a[0] + a[2]) / 2;
      lon = a[3] + 4;
    }
    lat = Math.max(-87, Math.min(87, lat));
    lon = Math.max(-176, Math.min(176, lon));
    inst.areas.push([r2(lat - 2), r2(lon - 3), r2(lat + 2), r2(lon + 3)]);
    inst.sel = inst.areas.length - 1;
    buildBoxes();
    if (left) fitAreas();
    instChanged();
  });

  $('area-venue').addEventListener('click', () => centreOnVenue(true));
  /* ``always``: the button moves the chosen area over the venue; choosing
     another convention moves it only when no area holds the venue yet. */
  function centreOnVenue(always) {
    const lat = parseFloat(inst.venue.latitude);
    const lon = parseFloat(inst.venue.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      say($('inst-message'), 'Choose your convention first, at the top of this tab.', 'error');
      return;
    }
    if (!always && inst.areas.some((a) => lat >= a[0] && lat <= a[2] && lon >= a[1] && lon <= a[3])) return;
    const a = selArea();
    const h = (a[2] - a[0]) / 2;
    const w = (a[3] - a[1]) / 2;
    inst.areas[inst.sel] = [r2(lat - h), r2(lon - w), r2(lat + h), r2(lon + w)];
    drawArea();
    const b = inst.areas[inst.sel];
    if (inst.map) inst.map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: [30, 30] });
    instChanged();
  }

  function showDiscord(url) {
    const ok = typeof url === 'string' && /^https:\/\//.test(url);
    for (const wrap of document.querySelectorAll('[data-discord-wrap]')) wrap.hidden = !ok;
    if (ok) for (const a of document.querySelectorAll('a[data-discord]')) a.href = url;
  }

  $('area-fit').addEventListener('click', () => {
    if (!inst.data) return;
    // One box per group of events that fits in one (2026-11-30).
    const boxes = inst.data.suggested_areas || [inst.data.suggested_area];
    inst.areas = boxes.map((a) => a.slice());
    inst.sel = 0;
    buildBoxes();
    fitAreas();
    instChanged();
  });
  /* Pollen in the forecast (2026-11-29): what each choice means for the
     events here. The boxes are DWD's ICON-ART grid and the CAMS domain. */
  const DWD_POLLEN = [47.2, 5.6, 56.2, 15.1];
  const CAMS_POLLEN = [30.05, -24.95, 71.95, 44.95];
  const inBox = (box, loc) => loc && loc.latitude >= box[0] && loc.latitude <= box[2] && loc.longitude >= box[1] && loc.longitude <= box[3];
  function pollenFor(raw) {
    const loc = raw.location || {};
    const german = String(loc.country || '').toUpperCase() === 'DE' || (!loc.country && inBox(DWD_POLLEN, loc));
    const pick = inst.pollen;
    if (pick === 'off') return '';
    if (pick === 'dwd' || (pick === 'auto' && german)) return german ? 'DWD' : '';
    return inBox(CAMS_POLLEN, loc) ? 'CAMS' : '';
  }
  function showPollen() {
    for (const radio of document.querySelectorAll('input[name=pollen_source]')) radio.checked = radio.value === inst.pollen;
    const say = $('pollen-say');
    if (inst.pollen === 'off') {
      say.textContent = 'No pollen on the event pages.';
      return;
    }
    const groups = { DWD: [], CAMS: [], '': [] };
    for (const raw of inst.events) groups[pollenFor(raw)].push(raw.short_name || raw.name);
    const parts = [];
    if (groups.DWD.length) parts.push(`DWD for ${groups.DWD.join(', ')}`);
    if (groups.CAMS.length) parts.push(`CAMS for ${groups.CAMS.join(', ')}`);
    if (groups[''].length) parts.push(`none for ${groups[''].join(', ')} (${inst.pollen === 'dwd' ? 'outside Germany' : 'outside Europe'})`);
    say.textContent = `${inst.pollen === 'auto' ? 'DWD in Germany, CAMS for the rest of Europe. ' : ''}Here: ${parts.join('; ')}.`;
  }
  /* Low spec mode (2026-12-21): what it leaves out, from the server
     (switches.OFF); the bar at the side shows the data use before and after. */
  function showLowSpec() {
    const sw = (inst.data && inst.data.switches) || {};
    $('lowspec-on').checked = inst.lowSpec;
    $('lowspec-word').textContent = inst.lowSpec ? 'On' : 'Off';
    const list = $('lowspec-off');
    list.innerHTML = '';
    for (const item of sw.low_spec_off || []) {
      const li = el('li');
      li.append(el('b', null, item.name), document.createTextNode(`: ${item.what}`));
      list.append(li);
    }
    list.classList.toggle('is-on', inst.lowSpec);
    $('lowspec-kept').textContent = sw.low_spec_kept
      ? `${inst.lowSpec ? 'Off now' : 'Turned off when on'}: the list above. Never touched: ${sw.low_spec_kept}.`
      : '';
  }
  $('lowspec-on').addEventListener('change', () => {
    inst.lowSpec = $('lowspec-on').checked;
    showLowSpec();
    refreshBar();
    reviewSoon();
  });

  for (const radio of document.querySelectorAll('input[name=pollen_source]')) {
    radio.addEventListener('change', () => {
      inst.pollen = radio.value;
      inst.dirty = true;
      showPollen();
      refreshBar();
    });
  }

  $('inst-furcasters').addEventListener('change', (event) => {
    inst.mayswitch = event.target.checked;
    inst.dirty = true;
    refreshBar();
  });

  function showDomain(model) {
    if (!inst.map) return;
    if (inst.domain) {
      inst.domain.remove();
      inst.domain = null;
    }
    if (!model || !model.outline) return;
    inst.domain = L.polygon(model.outline, { color: '#9a5bd8', weight: 2, dashArray: '6 4', fill: false, interactive: false }).addTo(inst.map);
  }

  /* ---------- the list of models ---------- */

  function renderInstance() {
    const data = inst.data;
    if (!data) return;
    drawArea();
    // Events in the area.
    const places = $('area-places');
    places.innerHTML = '';
    if (inst.placesLayer) inst.placesLayer.clearLayers();
    // One box (2026-11-29): a tick when every event is inside, else a cross
    // and the ones outside.
    const listed = (data.places || []).filter((p) => !p.venue);
    const outside = listed.filter((p) => !p.inside);
    if (listed.length) {
      const box = el('div', `ap-box ${outside.length ? 'is-bad' : 'is-ok'}`);
      box.append(el('span', 'ap-mark', outside.length ? '✗' : '✓'));
      const body = el('div', 'ap-body');
      if (!outside.length) {
        body.append(el('b', null, listed.length === 1 ? `The event is in the area${inst.areas.length > 1 ? 's' : ''}.` : `All ${listed.length} events are in the area${inst.areas.length > 1 ? 's' : ''}.`));
      } else {
        body.append(el('b', null, `${outside.length} of ${listed.length} event${listed.length === 1 ? ' is' : 's are'} outside ${inst.areas.length > 1 ? 'every area' : 'the area'}:`));
        const ul = el('ul');
        for (const p of outside) ul.append(el('li', null, `${p.name}${p.sample ? ' (sample)' : ''}`));
        body.append(ul);
      }
      box.append(body);
      places.append(box);
    }
    for (const p of listed) {
      if (inst.placesLayer && window.L) {
        L.circleMarker([p.latitude, p.longitude], { radius: 6, color: p.inside ? '#2a8f4f' : '#c93a3f', weight: 2, fillOpacity: 0.6 })
          .bindTooltip(p.name).addTo(inst.placesLayer);
      }
    }
    if (!listed.length) places.append(el('p', 'note', 'No events yet: the area is a suggestion.'));

    renderModelGrid();
    renderChainParts();
    renderUse();
  }

  /* Models, by who runs them, or sorted (2026-11-29). */
  let modelSort = 'use';
  let modelsAll = false; // also the ones that reach none of the areas
  function renderModelGrid() {
    const host = $('model-groups');
    host.innerHTML = '';
    const list = inst.data.models.slice();
    const size = (m) => (m.openmeteo || {}).mb_per_day || 0;
    const sorters = {
      update: (a, b) => (a.update_h || 99) - (b.update_h || 99),
      size: (a, b) => size(a) - size(b),
      range: (a, b) => (b.horizon_h || 0) - (a.horizon_h || 0),
    };
    const used = usedIds();
    const rank = (m) => (used.indexOf(m.id) !== -1 ? 0 : inst.allowed.indexOf(m.id) !== -1 ? 1 : 2);
    if (modelSort === 'use') {
      list.sort((a, b) => rank(a) - rank(b));
    } else if (sorters[modelSort]) {
      list.sort((a, b) => sorters[modelSort](a, b) || a.name.localeCompare(b.name));
    } else {
      const origins = [];
      for (const m of list) if (origins.indexOf(m.origin) === -1) origins.push(m.origin);
      list.sort((a, b) => origins.indexOf(a.origin) - origins.indexOf(b.origin));
    }
    const far = list.filter((m) => m.coverage === 'none' && inst.allowed.indexOf(m.id) === -1);
    let group = -1;
    for (const m of list) {
      if (!modelsAll && far.indexOf(m) !== -1) continue;
      if (modelSort === 'use' && rank(m) !== group) {
        group = rank(m);
        host.append(el('h3', 'mg-head', ['In the forecast now', 'Allowed, not in the forecast', 'Can be added'][group]));
      }
      host.append(modelRow(m, inst.auto && used.indexOf(m.id) !== -1));
    }
    $('model-more').hidden = !far.length;
    $('model-more').textContent = modelsAll ? 'Hide the models that do not reach you' : `Show ${far.length} more that do not reach you`;
  }
  $('model-more').addEventListener('click', () => {
    modelsAll = !modelsAll;
    renderModelGrid();
  });
  for (const button of document.querySelectorAll('.model-sort button')) {
    button.addEventListener('click', () => {
      modelSort = button.dataset.sort;
      for (const other of document.querySelectorAll('.model-sort button')) other.classList.toggle('is-on', other === button);
      if (inst.data) renderModelGrid();
    });
  }

  /** `held`: the automatic choice uses it, so it cannot be unticked. */
  function modelRow(m, held) {
    const tile = el('label', `model-tile cover-${m.coverage}${held || inst.allowed.indexOf(m.id) !== -1 ? ' is-on' : ''}`);
    const box = el('input');
    box.type = 'checkbox';
    box.checked = held || inst.allowed.indexOf(m.id) !== -1;
    box.disabled = held || (m.coverage === 'none' && !box.checked);
    if (held) box.title = 'In use: the automatic choice for your events';
    box.addEventListener('change', () => {
      if (box.checked) {
        if (inst.allowed.indexOf(m.id) === -1) inst.allowed.push(m.id);
      } else {
        inst.allowed = inst.allowed.filter((id) => id !== m.id);
        inst.chain.forecast = inst.chain.forecast.filter((l) => l.model !== m.id);
        inst.chain.probability = inst.chain.probability.filter((l) => l.model !== m.id);
        inst.chain.fill = inst.chain.fill.filter((id) => id !== m.id);
      }
      tile.classList.toggle('is-on', box.checked);
      instChanged();
    });
    const head = el('span', 'mt-head');
    head.append(box, el('b', null, m.name.replace(/^(DWD|NOAA|ECMWF|Météo-France|Met Office) /, '')));
    const cov = el('span', `cov cov-${m.coverage}`);
    cov.title = m.why || COVER_WORD[m.coverage] || '';
    head.append(cov);
    tile.prepend(el('span', 'mt-origin', m.origin));
    tile.append(head);
    const facts = [];
    if (m.grid_km) facts.push(`${m.grid_km} km`);
    facts.push(`${m.horizon_h} h`);
    facts.push(m.update_h === 1 ? 'hourly runs' : `every ${m.update_h} h`);
    if (m.members) facts.push(`${m.members} members`);
    if (m.kind === 'mos') facts.push('MOS');
    tile.append(el('span', 'mt-facts', facts.join(', ')));
    if (m.too_much_of_domain) tile.append(el('span', 'mt-warn', 'Area too big for its domain'));
    else if (m.coverage !== 'full' && m.why) tile.append(el('span', 'mt-warn', m.why.replace(/^covers about/, 'Covers about')));
    if (m.missing && m.missing.length) {
      const miss = el('span', 'mt-miss', `No ${m.missing.length > 2 ? `${m.missing.length} variables` : m.missing.join(', ').replace(/_/g, ' ')}`);
      miss.title = `Missing: ${m.missing.join(', ').replace(/_/g, ' ')}`;
      tile.append(miss);
    }
    const om = m.openmeteo || {};
    const nat = m.native || {};
    const cost = el('span', 'mt-cost');
    cost.append(el('span', null, m.family === 'dwd_mosmix' ? `DWD ${mb(om.mb_per_day)}/day` : `${om.calls_per_day} calls, ${mb(om.mb_per_day)}/day`));
    if (nat.available && m.family !== 'dwd_mosmix') {
      const native = el('span', `native ${nat.crop === 'server' ? 'is-cheap' : 'is-heavy'}`, `native ${mb(nat.mb_per_day)}/day`);
      native.title = [`${mb(nat.mb_per_run)} a run, ${nat.crop === 'server' ? 'selected area: cut to the area on their server' : 'entire model size: only the whole domain'}`, nat.built ? 'built' : 'not built yet', nat.measured ? 'measured' : 'estimated', nat.route, nat.note, nat.alt].filter(Boolean).join('. ');
      cost.append(native);
    }
    tile.append(cost);
    tile.addEventListener('mouseenter', () => showDomain(m));
    tile.addEventListener('mouseleave', () => showDomain(null));
    tile.addEventListener('focusin', () => showDomain(m));
    tile.addEventListener('focusout', () => showDomain(null));
    return tile;
  }

  /* ---------- the chain ---------- */

  /* The chain as a bar along the hours (2026-11-29): who covers which days.
     A model keeps its colour from bar to bar (2026-12-26). */
  const BAR_COLORS = { fine: '#2f6fd8', middle: '#2a8f4f', ecmwf_ifs: '#b86f06', mosmix: '#8a4fc4', other: '#11868f' };
  function barColor(m, id) {
    if (BAR_COLORS[id]) return BAR_COLORS[id];
    if (m && m.bbox) return (m.grid_km || 99) < 4 && id !== 'rrfs' ? BAR_COLORS.fine : BAR_COLORS.middle;
    return BAR_COLORS.other;
  }

  /** Which model has which hours, as app/providers/chain.py chooses: the
      first that reaches the place and has the hour. The rest are backups. */
  function spans(items, infoOf, reaches) {
    let from = 0;
    const parts = [];
    const backups = [];
    const absent = [];
    for (const item of items) {
      const id = linkId(item);
      const m = infoOf(id);
      const name = m ? m.name : id;
      if (reaches && reaches.indexOf(id) === -1) {
        absent.push(name);
        continue;
      }
      const horizon = (m && m.horizon_h) || 0;
      const to = item.until_h ? Math.min(item.until_h, horizon || item.until_h) : horizon;
      if (to > from) {
        parts.push({ id, name, from, to, color: barColor(m, id) });
        from = to;
      } else {
        backups.push(name);
      }
    }
    return { parts, backups, absent, end: from };
  }

  function chainBar(host, items, infoOf, options) {
    if (!host) return;
    const mini = Boolean(options && options.mini);
    const { parts, backups, absent, end } = spans(items, infoOf, options && options.reaches);
    host.innerHTML = '';
    host.hidden = !parts.length;
    if (!parts.length) return;
    const track = el(mini ? 'span' : 'div', 'cb-track');
    const days = (h) => (h / 24).toFixed(h % 24 ? 1 : 0);
    for (const part of parts) {
      const seg = el('span', 'cb-seg');
      seg.style.flexGrow = String(part.to - part.from);
      seg.style.background = part.color;
      seg.title = `${part.name}: day ${days(part.from)} to ${days(part.to)}`;
      seg.append(el('b', null, part.name.replace(/^(DWD|NOAA|ECMWF|Météo-France|Met Office) /, '')));
      track.append(seg);
    }
    host.append(track);
    if (mini) return;
    const axis = el('div', 'cb-axis');
    axis.append(el('span', 'cb-tick is-start', 'now'));
    // Only the ticks there is room for: on a phone they ran into one another.
    const width = host.clientWidth || 600;
    let last = 0;
    for (const day of [1, 2, 3, 5, 7, 10, 14]) {
      const at = (day * 24 * width) / end;
      if (at - last < 52 || width - at < 74) continue;
      last = at;
      const tick = el('span', 'cb-tick', `day ${day}`);
      tick.style.left = `${(day * 24 * 100) / end}%`;
      axis.append(tick);
    }
    axis.append(el('span', 'cb-tick is-end', `${Math.round(end / 24)} days`));
    host.append(axis);
    const notes = [];
    if (backups.length) notes.push(`${backups.join(' and ')} ${backups.length === 1 ? 'stands' : 'stand'} in when the ones above do not answer.`);
    if (absent.length) notes.push(`${absent.join(', ')} ${absent.length === 1 ? 'does' : 'do'} not reach this place.`);
    if (notes.length) host.append(el('p', 'cb-skip', notes.join(' ')));
  }

  function renderChainParts() {
    chainBar($('inst-chain-bar'), inst.chain.forecast, instModel);
    if (inst.events) {
      renderEvChains();
      if (evc.slug) sayEvChain();
    }
    renderSiteMode();
    instList($('inst-forecast'), inst.chain.forecast, 'forecast');
    instList($('inst-probability'), inst.chain.probability, 'probability');
    instList($('inst-fill'), inst.chain.fill, 'fill');
    instPicks($('inst-pick-forecast'), inst.chain.forecast, 'forecast');
    instPicks($('inst-pick-probability'), inst.chain.probability, 'probability');
    instPicks($('inst-pick-fill'), inst.chain.fill, 'fill');
  }

  function instList(host, items, part) {
    host.innerHTML = '';
    items.forEach((item, index) => {
      const id = typeof item === 'string' ? item : item.model;
      const m = instModel(id);
      const row = el('li');
      if (m && m.coverage === 'none') row.classList.add('is-out');
      const name = el('div', 'name');
      name.append(el('b', null, m ? m.name : id));
      const bits = [];
      if (m) {
        bits.push(m.origin);
        if (m.grid_km) bits.push(`${m.grid_km} km`);
        bits.push(`${m.horizon_h} h ahead`);
        if (m.members) bits.push(`${m.members} members`);
        if (m.coverage !== 'full' && m.why) bits.push(m.why);
      }
      name.append(el('small', null, bits.join(', ')));
      row.append(name);
      draggableRow(row, host, items, index, () => { renderChainParts(); instChanged(); });
      if (part !== 'fill') {
        const until = el('label', 'until');
        until.append('until');
        const input = el('input');
        input.type = 'number';
        input.min = '1';
        input.max = '400';
        input.placeholder = 'end';
        input.value = item.until_h || '';
        input.addEventListener('change', () => {
          const n = parseInt(input.value, 10);
          item.until_h = n > 0 ? n : undefined;
          instChanged();
        });
        until.append(input, 'h');
        row.append(until);
      } else {
        row.append(el('span'));
      }
      const moves = el('div', 'moves');
      const button = (label, title, run) => {
        const b = el('button', null, label);
        b.type = 'button';
        b.title = title;
        b.setAttribute('aria-label', title);
        b.addEventListener('click', () => { run(); instChanged(); });
        moves.append(b);
      };
      if (index > 0) button('↑', 'Earlier', () => items.splice(index - 1, 0, items.splice(index, 1)[0]));
      if (index < items.length - 1) button('↓', 'Later', () => items.splice(index + 1, 0, items.splice(index, 1)[0]));
      button('×', 'Take out', () => items.splice(index, 1));
      row.append(moves);
      host.append(row);
    });
    if (!items.length) host.append(el('li', 'chain-empty', part === 'forecast' ? 'No model yet: add one below.' : 'None.'));
  }

  function instPicks(host, items, part) {
    host.innerHTML = '';
    const taken = items.map((item) => (typeof item === 'string' ? item : item.model));
    for (const id of inst.allowed) {
      const m = instModel(id);
      if (!m || taken.indexOf(id) !== -1) continue;
      const fits = part === 'probability' ? m.ensemble : !m.ensemble && (part === 'forecast' || id !== 'mosmix');
      if (!fits) continue;
      const add = el('button', m.coverage === 'none' ? 'is-out' : '', `+ ${m.name}`);
      add.type = 'button';
      add.addEventListener('click', () => {
        items.push(part === 'fill' ? id : { model: id });
        instChanged();
      });
      draggablePick(add, $(`inst-${part}`), items, () => (part === 'fill' ? id : { model: id }), () => { renderChainParts(); instChanged(); });
      host.append(add);
    }
    if (!host.childNodes.length) host.append(el('span', 'note', inst.allowed.length ? 'Every allowed model of this kind is in.' : 'Tick models above first.'));
  }

  /* ---------- each event's chain (2026-11-29, was in the event editor) ---------- */

  function chainKey(src) {
    if (!src) return 'null';
    const link = (item) => (typeof item === 'string' ? [item, 0] : [item.model, item.until_h || 0]);
    const plain = { replace_own_probability: false, rain_threshold_mm: 0.1 }; // the server writes these out
    const rest = Object.keys(src).filter((k) => ['forecast', 'probability', 'fill'].indexOf(k) === -1 && src[k] !== plain[k]).sort().map((k) => [k, src[k]]);
    return JSON.stringify([(src.forecast || []).map(link), (src.probability || []).map(link),
      (src.fill || []).map((item) => (typeof item === 'string' ? item : item.model)), rest]);
  }
  function evSources(raw) {
    return has(evc.pending, raw.slug) ? evc.pending[raw.slug] : raw.sources || null;
  }
  function evGerman(raw) {
    const loc = raw.location || {};
    return String(loc.country || '').toUpperCase() === 'DE' || Boolean(raw.dwd && raw.dwd.warncells && raw.dwd.warncells.length);
  }

  function renderEvChains() {
    const host = $('ev-chains');
    const editor = $('ev-chain-edit');
    const focused = editor.contains(document.activeElement) ? document.activeElement : null;
    $('sec-models').append(editor); // out of the list while it is rebuilt
    host.innerHTML = '';
    const better = evBetter();
    for (const raw of inst.events) {
      const src = evSources(raw);
      const loc = raw.location || {};
      const open = raw.slug === evc.slug;
      const row = el('button', `ev-chain-row${open ? ' is-on' : ''}${has(evc.pending, raw.slug) ? ' is-dirty' : ''}`);
      row.type = 'button';
      row.setAttribute('aria-expanded', String(open));
      const what = el('span', 'ecr-name');
      what.append(el('b', null, raw.name || raw.slug),
        el('small', null, `${[loc.city, loc.country].filter(Boolean).join(', ')}${raw.sample ? ' (sample)' : ''}`));
      row.append(what);
      // What it shows there: models that do not reach it are left out.
      const bar = el('span', 'chain-bar is-mini');
      chainBar(bar, (src || evDefault(raw.slug)).forecast || [], instModel, { mini: true, reaches: reachOf(raw.slug) });
      row.append(bar);
      const state = el('span', 'ecr-tags');
      if (has(evc.pending, raw.slug)) state.append(el('span', 'ecr-dirty', 'not saved'));
      if (better.indexOf(raw) !== -1) state.append(tag('Can improve', 'is-sample'));
      state.append(tag(src ? 'Its own' : inst.auto ? 'Automatic' : 'Like the site', src ? 'is-open' : 'is-quiet'));
      row.append(state);
      row.addEventListener('click', () => {
        if (open) {
          evc.slug = '';
          renderEvChains();
        } else {
          openEvChain(raw.slug);
        }
      });
      host.append(row);
      if (open) host.append(editor);
    }
    editor.hidden = !evc.slug;
    if (focused) focused.focus({ preventScroll: true });
    if (!inst.events.length) host.append(el('p', 'note', 'No events yet.'));
  }

  async function openEvChain(slug) {
    const raw = inst.events.find((item) => item.slug === slug);
    if (!raw) return;
    evc.slug = slug;
    const src = evSources(raw);
    chainFrom(src);
    const rec = recFor(slug);
    evc.byHand = Boolean(src) && !(rec && chainKey(rec) === chainKey(src));
    evForm.chain_mode.value = !src ? 'default' : evc.byHand ? 'own' : 'recommended';
    // While the site is automatic, following it is the best for the region.
    $('chain-mode-site').textContent = inst.auto ? 'Automatic' : 'Like the site';
    $('chain-mode-rec').hidden = inst.auto && evForm.chain_mode.value !== 'recommended';
    $('chain-own').hidden = !evc.byHand;
    renderEvChains();
    const loc = raw.location || {};
    const key = `${Number(loc.latitude).toFixed(3)},${Number(loc.longitude).toFixed(3)}`;
    if (evModels.at !== key || !evModels.list) {
      try {
        const data = await api(`/models?lat=${loc.latitude}&lon=${loc.longitude}`);
        evModels.list = data;
        evModels.at = key;
      } catch (problem) {
        $('ev-chain-say').textContent = problem.message;
        return;
      }
    }
    if (evc.slug !== slug) return;
    renderChain();
    sayEvChain();
  }

  /** "Like the site" is the choice above as it stands now, saved or not. */
  function evDefault(slug) {
    if (inst.auto) return recFor(slug) || recommended().default;
    if (inst.chain.forecast.length) return instChainOut();
    return evModels.list ? evModels.list.default : { forecast: ['mosmix'] };
  }

  /** One line under the choice: what it means here. */
  function sayEvChain() {
    const mode = evForm.chain_mode.value;
    const rec = recFor(evc.slug);
    const same = rec && shownAt(evc.slug, rec) === shownAt(evc.slug, evDefault(evc.slug));
    $('ev-chain-say').textContent = mode === 'default'
      ? inst.auto ? `The best models for this region: ${(recommended().events[evc.slug] || {}).region || ''}.`
        : same ? 'Follows the site, which has the best models for this region.' : 'Follows the site. Other models are better for this region.'
      : mode === 'recommended' ? 'The best models for this region. They stay when the site changes.' : 'Your own order, for this event only.';
  }

  function chainTouched() {
    const raw = inst.events.find((item) => item.slug === evc.slug);
    if (!raw) return;
    const now = evForm.chain_mode.value === 'default' ? null : chainTo();
    if (now) allowAll(now);
    if (chainKey(now) === chainKey(raw.sources || null)) delete evc.pending[raw.slug];
    else evc.pending[raw.slug] = now;
    renderEvChains();
    renderSiteMode();
    sayEvChain();
    refreshBar();
  }

  /* Leaving Forecast models or Maps without saving: start afresh next time. */
  function dropModelsWork() {
    inst.dirty = false;
    inst.data = null;
    A.maps.forget();
    evc.pending = {};
    evc.slug = '';
  }

  /* ---------- data use ---------- */

  /* Green, amber, red for what a value costs (2026-11-29): calls against
     Open-Meteo's free 10,000 a day, megabytes against a home line. */
  const LEVELS = { calls: [2500, 6000], mb: [200, 1000], mbMonth: [6000, 30000] };
  function level(kind, value) {
    const steps = LEVELS[kind];
    const v = Number(value) || 0;
    return v <= steps[0] ? 'ok' : v <= steps[1] ? 'warn' : 'bad';
  }

  function useTile(label, value, sub, kind) {
    const tile = el('div', `use-tile${kind ? ` lv-${kind}` : ''}`);
    tile.append(el('span', 'use-k', label), el('b', null, value), el('small', null, sub));
    return tile;
  }

  /* Saved against now, side by side (2026-11-28): "14 GB → 18 GB". */
  function both(before, after, fmt) {
    const was = fmt(before || 0);
    const now = fmt(after || 0);
    return was === now ? now : `${was} → ${now}`;
  }

  function renderUse() {
    const data = inst.data;
    const est = data.estimate || {};
    const om = est.openmeteo || {};
    const nat = est.native || {};
    const was = inst.savedEst || est;
    const wom = was.openmeteo || {};
    const wnat = was.native || {};
    const grid = $('use-grid');
    grid.innerHTML = '';
    grid.append(
      useTile('Open-Meteo calls a day', both(wom.calls_per_day, om.calls_per_day, (v) => number.format(v)), `${om.share_of_free || 0} % of the free 10,000`, level('calls', om.calls_per_day)),
      useTile('Download through Open-Meteo', `${both(wom.mb_per_day, om.mb_per_day, mb)} a day`, `about ${mb(om.mb_per_month || 0)} a month`, level('mb', om.mb_per_day)),
      useTile("Producers' own files (not used now)", `${both(wnat.mb_per_day, nat.mb_per_day, mb)} a day`, `about ${nat.gb_per_month || 0} GB a month`, level('mb', nat.mb_per_day)),
    );
    $('use-note').textContent = `For ${est.places || 1} place${(est.places || 1) === 1 ? '' : 's'} (the events in the area, at least one), counting the models in the chain. ` +
      'Open-Meteo is what this instance does now. The last tile is what fetching the producers’ own files would cost instead: only DWD ICON has a fetcher so far, off unless switched on in config.json, and the save panel counts it only then.' +
      (est.low_spec ? ' Counted as low spec mode fetches: each model a new run at most every 3 hours.' : '') +
      (was !== est ? ' Where a value changes, the saved one comes first.' : '');
    const problems = $('inst-problems');
    problems.innerHTML = '';
    for (const p of data.problems || []) problems.append(el('li', 'is-bad', p));
    // The tiles under Models say themselves what they do not reach.
    const warnings = $('chain-warnings');
    warnings.innerHTML = '';
    for (const w of data.warnings || []) if (!/does not reach/.test(w)) warnings.append(el('li', 'is-warn', w));
    refreshBar();
  }


  /* Changes on Forecast models a person made (not "never set up"). */
  function modelsUnsaved() {
    return (Boolean(inst.data) && (Boolean(inst.dirty) || A.maps.dirty() || inst.lowSpec !== inst.lowSpecSaved)) || Object.keys(evc.pending).length > 0;
  }

  /* The bar: what is unsaved, and what it does to the data use. */
  function refreshBar() {
    if (!inst.data) return;
    const instDirty = Boolean(inst.dirty) || !inst.data.set_up;
    const mapDirty = A.maps.dirty();
    const parts = [];
    if (instDirty) parts.push(inst.data.set_up ? 'region and models' : 'region and models (not set up yet)');
    const chains = Object.keys(evc.pending).length;
    if (chains) parts.push(`${chains} event chain${chains === 1 ? '' : 's'}`);
    if (mapDirty) parts.push('maps');
    const lowDirty = inst.lowSpec !== inst.lowSpecSaved;
    if (lowDirty) parts.push(inst.lowSpec ? 'low spec mode on' : 'low spec mode off');
    const state = $('bar-state');
    state.textContent = parts.length ? 'Not saved yet' : 'All saved';
    $('models-bar').classList.toggle('is-idle', !parts.length);
    $('bar-what').textContent = parts.length ? parts.join(', ').replace(/^./, (c) => c.toUpperCase()) : '';
    $('models-bar').classList.toggle('is-dirty', parts.length > 0);

    // What this server itself fetches (2026-11-29): Open-Meteo, the maps,
    // and DWD's own ICON files only when that fetcher is on.
    const est = inst.data.estimate || {};
    const was = inst.savedEst || est;
    const om = (e) => e.openmeteo || {};
    const iconFiles = () => {
      let sum = 0;
      for (const id of usedIds()) {
        const m = instModel(id);
        if (m && /^dwd_icon/.test(m.family || '') && m.native) sum += m.native.mb_per_day || 0;
      }
      return sum;
    };
    // Low spec mode draws no public maps and pauses DWD's own files.
    const mapsWas = inst.lowSpecSaved ? 0 : A.maps.perDay('saved');
    const mapsNow = inst.lowSpec ? 0 : A.maps.perDay('now');
    const filesWas = inst.data.native_enabled && !inst.lowSpecSaved ? iconFiles() : 0;
    const filesNow = inst.data.native_enabled && !inst.lowSpec ? iconFiles() : 0;
    const rows = [
      ['Forecast calls', om(was).calls_per_day, om(est).calls_per_day, (v) => `${number.format(v)}/day`, 'calls'],
      ['Forecast data', om(was).mb_per_day, om(est).mb_per_day, (v) => `${mb(v)}/day`, 'mb'],
    ];
    if (A.maps.loaded()) rows.push(['Maps, at most', mapsWas, mapsNow, (v) => `${mb(v)}/day`, 'mb']);
    if (inst.data.native_enabled) rows.push(['DWD ICON files', filesWas, filesNow, (v) => `${mb(v)}/day`, 'mb']);
    const totalWas = (om(was).mb_per_day || 0) + mapsWas + filesWas;
    const totalNow = (om(est).mb_per_day || 0) + mapsNow + filesNow;
    rows.push(['In all, a month', totalWas * 30, totalNow * 30, (v) => `up to ${mb(v)}`, 'mbMonth']);
    const host = $('bar-use');
    host.innerHTML = '';
    for (const row of rows) {
      const before = row[1] || 0;
      const after = row[2] || 0;
      const changed = row[3](before) !== row[3](after);
      const item = el('span', `bar-pair lv-${level(row[4], after)}${changed ? (after > before ? ' is-up' : ' is-down') : ''}`);
      item.append(el('span', 'bar-k', row[0]));
      if (changed) item.append(el('s', null, row[3](before)), el('span', 'bar-arrow', '→'));
      item.append(el('b', null, row[3](after)));
      host.append(item);
    }
    const key = el('p', 'bar-levels');
    key.append(el('span', 'lv-ok', 'light'), el('span', 'lv-warn', 'noticeable'), el('span', 'lv-bad', 'heavy'),
      info('Calls: up to 2,500, 6,000 or more of the free 10,000 a day. Downloads: up to 200 MB, 1 GB or more a day, about 6 GB, 30 GB or more a month on your line.'));
    host.append(key);
    $('inst-save').disabled = !parts.length || (instDirty && (Boolean((inst.data.problems || []).length) || (!inst.auto && !inst.chain.forecast.length)));
  }

  $('inst-save').addEventListener('click', async () => {
    const message = $('inst-message');
    const saveInst = Boolean(inst.dirty) || !inst.data.set_up;
    const saveMaps = A.maps.dirty();
    const saveLow = inst.lowSpec !== inst.lowSpecSaved;
    const done = [];
    try {
      // First, so it holds even if the area cannot be saved yet.
      if (saveLow) {
        const sw = await api('/switches', { method: 'PUT', body: { low_spec: inst.lowSpec } });
        inst.lowSpecSaved = Boolean(sw.low_spec);
        inst.data.switches = sw;
        if (!saveInst) inst.savedEst = inst.data.estimate;
        done.push(inst.lowSpecSaved
          ? 'Low spec mode is on: the maps, the European radar and new long-range and climate data stop now.'
          : 'Low spec mode is off: everything is fetched again as visitors ask.');
        showLowSpec();
      }
      const chains = Object.keys(evc.pending);
      for (const slug of chains) {
        const raw = inst.events.find((item) => item.slug === slug);
        if (!raw) continue;
        const entry = clone(raw);
        if (evc.pending[slug]) entry.sources = evc.pending[slug];
        else delete entry.sources;
        await api(`/events/${encodeURIComponent(slug)}`, { method: 'PUT', body: entry });
        if (entry.sources) raw.sources = entry.sources;
        else delete raw.sources;
        delete evc.pending[slug];
      }
      if (chains.length) {
        done.push(chains.length === 1 ? 'The event has its new chain.' : `${chains.length} events have their new chain.`);
        renderEvChains();
        const shown = inst.events.find((item) => item.slug === evc.slug);
        if (shown) chainFrom(shown.sources || null);
      }
      if (saveInst && inst.data) {
        const data = await api('/instance', { method: 'PUT', body: instBody() });
        inst.data = data;
        inst.savedEst = data.estimate;
        inst.dirty = false;
        $('inst-note').value = '';
        $('setup-hello').hidden = true;
        done.push(inst.auto ? 'Every event without its own models has the best ones for its region.' : 'Events without a chain of their own use the new one from now on.');
        renderInstance();
        renderHistory();
        loadInstHealth();
      }
      if (saveMaps) {
        await A.maps.save();
        done.push('The maps page shows the new maps within five minutes.');
      }
      say(message, `Saved. ${done.join(' ')}`, 'ok');
    } catch (problem) {
      say(message, problem.message, 'error');
    }
    refreshBar();
  });

  function loadInstHealth() {
    renderHistory();
  }

  /* Test the connection (2026-11-29): each ticked model, at the venue, now. */
  $('inst-test').addEventListener('click', async () => {
    const button = $('inst-test');
    const table = $('inst-test-table');
    const lat = parseFloat(inst.venue.latitude);
    const lon = parseFloat(inst.venue.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      say($('inst-message'), 'Choose your convention first, at the top of this tab.', 'error');
      return;
    }
    const ids = inst.allowed.concat(usedIds()).filter((id, i, all) => all.indexOf(id) === i);
    if (!ids.length) {
      say($('inst-message'), 'Tick a model first.', 'error');
      return;
    }
    button.disabled = true;
    button.textContent = `Testing ${ids.length} model${ids.length === 1 ? '' : 's'}...`;
    $('inst-test-help').hidden = true;
    try {
      const data = await api('/instance/test', { method: 'POST', body: { models: ids, latitude: lat, longitude: lon } });
      table.innerHTML = '';
      table.hidden = false;
      const head = el('tr');
      ['Model', 'Connection', 'Latest run', 'Took', 'Note'].forEach((h) => head.append(el('th', null, h)));
      table.append(head);
      for (const r of data.models) {
        const tr = el('tr');
        const name = el('td');
        name.append(el('b', null, r.name));
        const conn = el('td');
        conn.append(tag(r.ok ? (r.hours ? `Works, ${r.hours} h` : 'Works') : 'No answer', r.ok ? 'is-ok' : 'is-bad'));
        const late = ['late', 'stale', 'failing'].indexOf(r.status) !== -1;
        const run = el('td', late ? 'is-warn' : '', r.run ? `${whenTime.format(new Date(r.run))} (${r.run_age_h} h ago)` : 'not known');
        tr.append(name, conn, run, el('td', null, r.took_ms < 50 ? 'kept, fresh' : `${(r.took_ms / 1000).toFixed(1)} s`), el('td', 'note', r.why || r.status_why || ''));
        table.append(tr);
      }
      $('inst-test-help').hidden = data.all_ok;
    } catch (problem) {
      say($('inst-message'), problem.message, 'error');
    } finally {
      button.disabled = false;
      button.textContent = 'Test again';
    }
  });

  function renderHistory() {
    const host = $('inst-history');
    host.innerHTML = '';
    const items = (inst.data && inst.data.history) || [];
    $('inst-history-count').textContent = items.length ? String(items.length) : '';
    if (!items.length) host.append(el('li', 'note', 'No changes yet.'));
    // The latest few (2026-11-29): the newest comes first.
    items.slice(0, 5).forEach((h, index) => {
      const li = el('li');
      li.append(el('b', null, whenTime.format(new Date(h.at))), ` ${h.by}: ${h.chain || 'no chain'}`);
      if (h.note) li.append(el('small', null, ` (${h.note})`));
      if (h.can_undo) {
        const b = el('button', 'press is-small', 'Put back what was before');
        b.type = 'button';
        b.addEventListener('click', async () => {
          try {
            inst.data = await api(`/instance/undo/${index}`, { method: 'POST' });
            loadInstance();
          } catch (problem) {
            say($('inst-message'), problem.message, 'error');
          }
        });
        li.append(' ', b);
      }
      host.append(li);
    });
  }

  /* ------------------------------------------------------------ the section */

  /* Forecast models and Model maps share the save panel (2026-11-29): it
     goes into the side column of whichever is shown. Unsaved work on either
     is kept while moving between the two; otherwise both are read afresh. */
  function openShared(name) {
    $(`side-${name}`).append($('models-bar'));
    $('inst-look').hidden = name !== 'models';
    if (!modelsUnsaved()) {
      loadInstance();
      A.maps.load();
    } else if (name === 'maps') {
      A.maps.render();
    }
  }

  const UNSAVED = 'The region, models, event chains or maps have changes that are not saved yet.';

  A.section('models', {
    shares: 'forecast',
    show: () => openShared('models'),
    unsaved: () => (modelsUnsaved() ? UNSAVED : ''),
    drop: dropModelsWork,
  });

  A.models = {
    openShared,
    unsaved: () => (modelsUnsaved() ? UNSAVED : ''),
    drop: dropModelsWork,
    refreshBar,
    /** Open this event's chain the next time the page loads (from the editor). */
    want(slug) {
      evc.want = slug;
    },
    /** The hub switch under System changed: the tick here follows. */
    hubListed(listed) {
      inst.hub = listed;
      $('hub-listed').checked = listed;
      $('hub-out').hidden = listed;
    },
  };
})(window.FW_ADMIN);
