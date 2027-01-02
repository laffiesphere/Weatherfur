/* The model-map picker (2026-11-28): parameter first, then from which model.

   - the parameters are every one any offered model has, in columns by group
     (surface, clouds and precipitation, upper air, convection), the way a
     weather chart service lays out its menu;
   - the models are only those that have the chosen parameter, sharpest grid
     first, in columns by producer;
   - choosing a parameter the model on show lacks moves to the sharpest one
     that has it (the page keeps the reader's own choice and goes back to it).

   Since 2026-12-04 a column on the left of the map: every model as a short
   name (IFS, GFS, ICON-EU ...) and every parameter, the ones not there
   greyed out (round 1 had pills, round 2 two menus with panels). Since
   2026-12-07 the models and each group of parameters fold away, closed at
   first, each opened from its whole row.

   Since 2026-12-27 the event page has a simpler one of its own (easy): the
   parameters in sections with short names, the models in one menu, and only
   what there is a map for. The full column (render) is the furcaster desk's.

   Used by the event page (app.js) and the furcaster desk (deskmaps.js); both
   hand over plain lists, so this file knows nothing about the API. ES2018. */
(function () {
  'use strict';

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /** "DWD ICON-D2" -> "ICON-D2": the producer is said elsewhere. The API's
      own short name first (2026-12-04: IFS, GFS, ICON-EU ...). */
  function shortName(model) {
    if (model.short) return model.short;
    const name = model.name || model.id;
    const origin = model.origin || '';
    const rest = origin && name.indexOf(`${origin} `) === 0 ? name.slice(origin.length + 1) : name;
    // "Global" alone says nothing next to "ICON (global)": keep the producer
    // unless what is left names a model (an acronym like UKV, GFS, ICON).
    const named = /[A-Z]{2,}/.test(rest) ? rest : name;
    return named.replace(/\s+\d+(\.\d+)?\s*km$/, '');
  }

  function km(model) {
    if (!model.grid_km) return '';
    const de = window.EFW_I18N && EFW_I18N.getLang && EFW_I18N.getLang() === 'de';
    return `${de ? String(model.grid_km).replace('.', ',') : model.grid_km} km`;
  }

  /* The side column (2026-12-04, replacing the two menus of round 2): every
     model there is as a short name in a grid, every parameter in groups
     under it, all on show at once. What the page cannot show is greyed out:

     - "is-other": there, but not with the current choice (a model without
       the parameter, a parameter the model lacks). Still a button: it moves
       to the nearest choice that has it.
     - "is-off": not on this page at all (not offered by the admin, down).
       Disabled, the reason in its title.

     A model whose domain misses the place is not in the lists at all
     (app/mapping/maps.py describe, 2026-12-05). */

  /* Always open (2026-12-13, the owner: "don't collapse it ever, don't make
     it a collapsible feature"). Every model and every group of parameters is
     on show at once, each group under a plain heading, so a reader sees all
     the choices without opening anything. This replaces the folded sections
     of 2026-12-07 and the menu-like closing tried earlier the same day. */
  function section(name, body) {
    const wrap = el('div', 'mp-sec');
    wrap.append(el('p', 'mp-sec-name', name));
    body.classList.add('mp-sec-body');
    wrap.append(body);
    return wrap;
  }

  function button(cls, text, title, pick) {
    const node = el('button', cls, text);
    node.type = 'button';
    if (title) node.title = title;
    if (pick) node.addEventListener('click', pick);
    else node.disabled = true;
    return node;
  }

  function hasKind(model, key) {
    return Boolean(model) && (model.kinds || []).indexOf(key) >= 0;
  }

  /** A model the page can draw at all: offered, up, reaching the place. */
  function usable(model) {
    return Boolean(model) && !model.error && model.covers !== 'none' && (model.kinds || []).length > 0;
  }

  /**
   * Draw the picker into host.
   * state: { kinds: [{key, label, group, note, free}] (every parameter; free:
   *          needs no model, like pollen), kind,
   *          offered: [{id, name, short, origin, grid_km, kinds, covers, error}],
   *          catalogue: [{id, short, name, origin, grid_km, offered, why}] (optional),
   *          model }
   * on:    { kind(key), model(id) }
   * words: { model, what, groups: {...}, why: {not_offered, unavailable, lacks, needs} }
   * extra: a node to put at the foot of the column (the lines switch).
   */
  function render(host, state, on, words, extra) {
    if (!host) return;
    host.innerHTML = '';
    host.classList.add('mp', 'mp-side');
    // The card lays the column out beside the map (style.css .mp-has-side).
    if (host.parentElement) host.parentElement.classList.add('mp-has-side');
    const why = words.why || {};
    const offered = state.offered || [];
    const byId = {};
    for (const m of offered) byId[m.id] = m;
    const kind = state.kinds.find((k) => k.key === state.kind) || null;
    const free = Boolean(kind && kind.free);
    const current = byId[state.model] || null;

    // Models: the whole catalogue in its own order (by producer), else the
    // offered ones.
    const all = (state.catalogue && state.catalogue.length ? state.catalogue : offered).map((c) => Object.assign({}, c, byId[c.id] || {}, { offered: Boolean(byId[c.id]) }));
    // "NOAA GFS, 13 km" on the row: the short names need the full one somewhere.
    const chosen = current && !free ? [(current.name || '').replace(/\s+\d+(\.\d+)?\s*km$/, ''), km(current)].filter(Boolean).join(', ') : '';
    const grid = el('div', 'mp-models');
    for (const m of all) {
      const name = shortName(m);
      const plain = (m.name || '').replace(/\s+\d+(\.\d+)?\s*km$/, '');
      const long = [plain, m.origin && plain.indexOf(m.origin) < 0 ? m.origin : '', km(m)].filter(Boolean).join(', ');
      let cls = 'mp-model';
      let title = long;
      let pick = () => on.model(m.id);
      if (!m.offered || !usable(m)) {
        cls += ' is-off';
        const reason = !m.offered ? why[m.why] || why.not_offered : why.unavailable;
        title = `${long}: ${reason || ''}`;
        pick = null;
      } else if (!free && kind && !hasKind(m, kind.key)) {
        cls += ' is-other';
        title = `${long}: ${(why.lacks || '').replace('{what}', kind.label)}`;
      }
      // A layer that needs no model (the daily pollen) leaves every model as
      // it is: greyed, they read as out of reach (2026-12-21), but a click
      // on one goes back to its weather maps.
      if (!free && current && m.id === current.id) cls += ' active';
      const node = button(cls, name, title, pick);
      node.dataset.model = m.id;
      if (cls.indexOf('active') >= 0) node.setAttribute('aria-pressed', 'true');
      grid.append(node);
    }
    // The grid shows short names; the model on show is written out in full
    // under it ("NOAA GFS, 13 km").
    const modelsBox = el('div', 'mp-block');
    modelsBox.append(el('p', 'mp-head', words.model), grid);
    if (chosen) modelsBox.append(el('p', 'mp-chosen', chosen));
    host.append(modelsBox);

    // Parameters: every one, in groups, each group under its heading.
    const kindsBox = el('div', 'mp-block');
    kindsBox.append(el('p', 'mp-head', words.what));
    const groups = [];
    for (const k of state.kinds) {
      let g = groups[groups.length - 1];
      if (!g || g.key !== k.group) {
        g = { key: k.group, list: el('div', 'mp-list') };
        groups.push(g);
      }
      const somewhere = k.free || offered.some((m) => usable(m) && hasKind(m, k.key));
      let cls = 'mp-item';
      let title = k.note || '';
      let pick = () => on.kind(k.key);
      if (!somewhere) {
        cls += ' is-off';
        title = [k.note, why.needs].filter(Boolean).join(' ');
        pick = null;
      } else if (!k.free && current && !free && !hasKind(current, k.key)) {
        cls += ' is-other';
        const with_ = offered.filter((m) => usable(m) && hasKind(m, k.key)).map(shortName).join(', ');
        title = [k.note, `${(why.lacks || '').replace('{what}', k.label)} (${with_})`].filter(Boolean).join(' ');
      }
      if (k.key === state.kind) cls += ' active';
      if (k.desk) cls += ' is-desk-only';
      const node = button(cls, k.label, title, pick);
      node.dataset.param = k.key;
      node.setAttribute('aria-pressed', String(k.key === state.kind));
      g.list.append(node);
    }
    for (const g of groups) {
      const name = (words.groups && words.groups[g.key]) || g.key;
      // "Overview" over a single "Overview" says nothing.
      const only = g.list.children.length === 1 && g.list.firstElementChild.textContent === name;
      kindsBox.append(only ? g.list : section(name, g.list));
    }
    host.append(kindsBox);
    if (extra) {
      extra.classList.add('mp-extra');
      host.append(extra);
    }
  }

  /* ------------------------------------------------- everybody's picker

     (2026-12-27, the owner: "the parameter selection must be in sections and
     condensed".) On a wide screen every section stands open beside the map.
     On a narrow one the sections are a row of icons over the map, and a tap on
     one shows its first map at once, with its others as chips below. */

  const SECTIONS = [
    ['weather', ['overview', 'clouds', 'layers', 'pressure', 'fog', 'sun'], '<circle cx="8.5" cy="8.5" r="3.2"/><path d="M8.5 2.5v1M2.5 8.5h1M4.3 4.3l.7.7M12.7 4.3l-.7.7M8 20h9.2a3.4 3.4 0 0 0 .5-6.8 5 5 0 0 0-9.5-.9A3.9 3.9 0 0 0 8 20Z"/>'],
    ['temperature', ['temperature', 'feels', 'dewpoint', 'humidity'], '<path d="M10 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0Z"/><path d="M12 9.5v7"/>'],
    ['rain', ['rain', 'snow', 'snowdepth', 'cape'], '<path d="M12 3.5c3 3.8 5.5 6.8 5.5 10.2a5.5 5.5 0 0 1-11 0C6.5 10.3 9 7.3 12 3.5Z"/>'],
    ['wind', ['wind', 'gusts'], '<path d="M3 9h10.5a2.7 2.7 0 1 0-2.6-3.4M3 13h15a2.7 2.7 0 1 1-2.6 3.4M3 17h7.5a2 2 0 1 1-1.9 2.6"/>'],
    ['upper', ['upper', 't850', 'jet', 'freezing'], '<path d="M12 20V5M6.5 10.5 12 5l5.5 5.5M4 20h16"/>'],
    ['pollen', ['alder', 'hazel', 'birch', 'grasses', 'mugwort', 'olive', 'ragweed', 'pollen'], '<path d="M12 21v-9"/><circle cx="12" cy="7.5" r="2.2"/><path d="M12 3.2V2M16.3 7.5h1.2M7.7 7.5H6.5M15 4.5l.9-.9M9 4.5l-.9-.9M15 10.5l.9.9M9 10.5l-.9.9M12 17.5c-2.4 0-3.9-1.3-4.4-3.3 2.2 0 3.7 1.1 4.4 3.3Z"/>'],
  ].map(([key, kinds, icon]) => ({ key, kinds, icon: `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>` }));
  /* So few maps need no sections. */
  const FEW = 5;
  /* What was last on show in each section: coming back brings it back. */
  const lastIn = {};

  /**
   * state: as for render. on: { kind(key), model(id) }.
   * words: { model, sections: {key: name}, short: {kind: name} }
   * place: { menu: where the model menu goes, extra: the lines switch }
   */
  function easy(host, state, on, words, place) {
    const focused = document.activeElement && host.contains(document.activeElement) ? document.activeElement.dataset : null;
    host.innerHTML = '';
    host.classList.add('mp', 'mp-side', 'mp-easy');
    host.removeAttribute('role');
    host.parentElement.classList.add('mp-has-side', 'mp-is-easy');
    const offered = (state.offered || []).filter(usable);
    const there = state.kinds.filter((k) => k.free || offered.some((m) => hasKind(m, k.key)));
    const sections = SECTIONS.map((s) => Object.assign({}, s, {
      items: s.kinds.map((key) => there.find((k) => k.key === key)).filter(Boolean),
    }));
    // A map this list does not know yet still has a place.
    const known = [].concat(...SECTIONS.map((s) => s.kinds));
    sections[0].items.push(...there.filter((k) => known.indexOf(k.key) < 0));
    const shown = sections.filter((s) => s.items.length);
    const here = shown.find((s) => s.items.some((k) => k.key === state.kind)) || shown[0];
    if (here) lastIn[here.key] = state.kind;
    host.classList.toggle('is-few', there.length <= FEW);

    const tabs = el('div', 'mp-tabs');
    const groups = el('div', 'mp-groups');
    for (const s of shown) {
      const name = words.sections[s.key];
      const back = s.items.find((k) => k.key === lastIn[s.key]) || s.items[0];
      const tab = el('button', 'mp-tab');
      tab.type = 'button';
      tab.innerHTML = s.icon;
      tab.append(el('span', null, name));
      tab.dataset.section = s.key;
      tab.setAttribute('aria-pressed', String(s === here));
      tab.addEventListener('click', () => { if (s !== here) on.kind(back.key); });
      tabs.append(tab);

      const group = el('div', s === here ? 'mp-sec is-here' : 'mp-sec');
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', name);
      // The row of icons has room for "Temp" only.
      group.append(el('p', 'mp-sec-name', s.key === 'temperature' ? words.short.temperature : name));
      const chips = el('div', 'mp-chips');
      for (const k of s.items) {
        const chip = button('mp-chip', words.short[k.key] || k.label, k.label, () => on.kind(k.key));
        chip.dataset.param = k.key;
        chip.setAttribute('aria-pressed', String(k.key === state.kind));
        chips.append(chip);
      }
      group.append(chips);
      groups.append(group);
    }
    host.append(tabs, groups);
    if (place.extra) {
      place.extra.classList.add('mp-extra');
      host.parentElement.append(place.extra);
    }

    // The models that have this map, each with its grid. A daily layer that
    // needs no model has no menu.
    const kind = there.find((k) => k.key === state.kind);
    const models = kind && kind.free ? [] : offered.filter((m) => hasKind(m, state.kind));
    place.menu.innerHTML = '';
    place.menu.hidden = !models.length;
    if (models.length) {
      const select = el('select');
      select.setAttribute('aria-label', words.model);
      for (const m of models) {
        const option = el('option', null, [shortName(m), km(m)].filter(Boolean).join(', '));
        option.value = m.id;
        option.selected = m.id === state.model;
        select.append(option);
      }
      select.disabled = models.length < 2;
      select.addEventListener('change', () => on.model(select.value));
      place.menu.append(select);
    }

    if (focused) {
      const again = focused.section ? `[data-section="${focused.section}"]` : focused.param ? `[data-param="${focused.param}"]` : '';
      const node = again && host.querySelector(again);
      if (node) node.focus({ preventScroll: true });
    }
  }

  /** Models that have a kind, sharpest first. */
  function modelsFor(models, kind) {
    return (models || [])
      .filter((m) => usable(m) && (m.kinds || []).indexOf(kind) >= 0)
      .sort((a, b) => (a.grid_km || 99) - (b.grid_km || 99));
  }

  /** Every kind any model has, in the given order. */
  function kindsOf(models, order) {
    const have = new Set();
    for (const m of models || []) if (usable(m)) for (const k of m.kinds || []) have.add(k);
    return (order || []).filter((k) => have.has(k));
  }

  /** A model was chosen that lacks the kind on show: the first it has. */
  function kindFor(model, kind, order) {
    if (hasKind(model, kind)) return kind;
    return (order || []).find((k) => hasKind(model, k)) || (model.kinds || [])[0] || kind;
  }

  /* ------------------------------------------------------ the hours

     One button per hour, all on screen at once: "now", then +1, +2, +3 ...
     The event page and the desk share it (2026-12-28, the owner: "the same
     buttons for the leading times"). */

  /** "now" is the hour we are in, and the others count from it (2026-12-04):
      counted from the clock, after half past the hour before and the hour
      after both rounded to 0 and both said "now". */
  function lead(times, step, now) {
    if (!times[step]) return now;
    let current = 0;
    times.forEach((t, i) => {
      if (t.getTime() <= Date.now()) current = i;
    });
    const hours = Math.round((times[step].getTime() - times[current].getTime()) / 3600000);
    if (hours === 0) return now;
    return hours < 0 ? `\u2212${-hours}` : `+${hours}`;
  }

  /** On a phone the hours are one row that scrolls: playing goes past its
      edge, so the row follows. Only when the hour changed, or a hand that
      scrolls it would be pulled back by every hour that loads. */
  function keepInSight(host, node) {
    if (host.dataset.shown === node.dataset.step) return;
    host.dataset.shown = node.dataset.step;
    if (host.scrollWidth <= host.clientWidth) return;
    host.scrollLeft = node.offsetLeft - host.offsetLeft - (host.clientWidth - node.offsetWidth) / 2;
  }

  /**
   * Draw the buttons into host, or bring them up to date.
   * state: { count, step, label(i), title(i), stateOf(i), failed: what the
   *          title of an hour that did not load adds }
   * pick(i): an hour was chosen.
   */
  function hours(host, state, pick) {
    if (!host) return;
    host.onpick = pick;
    // Only rebuilt when their number changes: the button in use keeps the focus.
    if (host.children.length !== state.count) {
      host.innerHTML = '';
      for (let i = 0; i < state.count; i++) {
        const node = el('button');
        node.type = 'button';
        node.dataset.step = String(i);
        node.addEventListener('click', () => host.onpick(i));
        host.append(node);
      }
    }
    for (let i = 0; i < state.count; i++) {
      const node = host.children[i];
      const on = i === state.step;
      const at = state.stateOf(i);
      node.textContent = state.label(i);
      node.title = at === 'failed' ? `${state.title(i)}: ${state.failed}` : state.title(i);
      node.classList.toggle('active', on);
      node.setAttribute('aria-pressed', String(on));
      if (on) keepInSight(host, node);
      // Grey, and not to be picked, until its field is in (2026-12-13); one
      // that did not load can be clicked to try again.
      const waiting = !on && (at === 'waiting' || at === 'loading');
      node.disabled = waiting;
      node.classList.toggle('is-waiting', waiting);
      node.classList.toggle('is-failed', at === 'failed');
    }
  }

  window.FW_MAPPICK = { render, easy, modelsFor, kindsOf, shortName, km, kindFor, usable, lead, hours };
})();
