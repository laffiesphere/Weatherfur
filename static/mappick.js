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
     (app/maps.py describe, 2026-12-05). */

  /* Folded sections (2026-12-07, the user): the models and each group of
     parameters open from their row, the whole row a button, all closed at
     first. The row says what is chosen in it, so nothing needs opening just
     to see that. Which section is open is kept per picker, because a pick
     redraws the column.

     Clean round 2026-12-13 (the owner: "the selection never collapses"):
     the sections behave like menus now. One is open at a time, and they all
     close after a choice, on a click outside the picker and on Escape. */
  const OPEN = new WeakMap(); // host -> Set of open section keys
  const HOSTS = new Set(); // every picker on the page, for closing from outside
  let sections = 0;

  function setOpen(wrap, yes) {
    wrap.classList.toggle('is-open', yes);
    const head = wrap.querySelector('.mp-sec-head');
    const body = wrap.querySelector('.mp-sec-body');
    if (head) head.setAttribute('aria-expanded', String(yes));
    if (body) body.hidden = !yes;
  }

  function closeAll(host) {
    const open = OPEN.get(host);
    if (open) open.clear();
    for (const wrap of host.querySelectorAll('.mp-sec.is-open')) setOpen(wrap, false);
  }

  /** Once per page: a click outside a picker, or Escape, closes it. */
  function listenOutside() {
    if (HOSTS.size) return;
    document.addEventListener('click', (event) => {
      for (const host of HOSTS) if (!host.contains(event.target)) closeAll(host);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      for (const host of HOSTS) {
        const head = host.querySelector('.mp-sec.is-open .mp-sec-head');
        if (!head) continue;
        // Back to the row that was open, so the keyboard is not lost.
        const inside = host.contains(document.activeElement);
        closeAll(host);
        if (inside) head.focus();
      }
    });
  }

  const CHEVRON = '<svg class="mp-sec-chev" viewBox="0 0 12 12" aria-hidden="true"><path d="M4 2.5 7.5 6 4 9.5"/></svg>';

  function section(host, key, name, now, body) {
    const open = OPEN.get(host);
    const isOpen = open.has(key);
    const wrap = el('div', `mp-sec${isOpen ? ' is-open' : ''}`);
    const head = el('button', 'mp-sec-head');
    head.type = 'button';
    head.setAttribute('aria-expanded', String(isOpen));
    body.id = body.id || `mp-sec-${++sections}`;
    head.setAttribute('aria-controls', body.id);
    head.insertAdjacentHTML('afterbegin', CHEVRON);
    head.append(el('span', 'mp-sec-name', name));
    if (now) head.append(el('span', 'mp-sec-now', now));
    body.classList.add('mp-sec-body');
    body.hidden = !isOpen;
    head.addEventListener('click', () => {
      const opening = !open.has(key);
      closeAll(host); // one section at a time, like a menu
      if (opening) {
        open.add(key);
        setOpen(wrap, true);
      }
    });
    wrap.append(head, body);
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
    if (!OPEN.has(host)) OPEN.set(host, new Set());
    listenOutside();
    HOSTS.add(host);
    // A choice closes the sections before the page redraws the column.
    const choose = (pick) => pick && (() => {
      closeAll(host);
      pick();
    });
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
      } else if (free) {
        cls += ' is-other';
      }
      if (!free && current && m.id === current.id) cls += ' active';
      const node = button(cls, name, title, choose(pick));
      node.dataset.model = m.id;
      if (cls.indexOf('active') >= 0) node.setAttribute('aria-pressed', 'true');
      grid.append(node);
    }
    // Like a menu: the row is the model on show, opening onto all of them.
    const modelsBox = el('div', 'mp-block');
    modelsBox.append(el('p', 'mp-head', words.model), section(host, 'models', chosen || words.model, '', grid));
    host.append(modelsBox);

    // Parameters: every one, in groups, each group folded.
    const kindsBox = el('div', 'mp-block');
    kindsBox.append(el('p', 'mp-head', words.what));
    const groups = [];
    for (const k of state.kinds) {
      let g = groups[groups.length - 1];
      if (!g || g.key !== k.group) {
        g = { key: k.group, list: el('div', 'mp-list'), now: '' };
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
      if (k.key === state.kind) {
        cls += ' active';
        g.now = k.label;
      }
      if (k.desk) cls += ' is-desk-only';
      const node = button(cls, k.label, title, choose(pick));
      node.dataset.param = k.key;
      node.setAttribute('aria-pressed', String(k.key === state.kind));
      g.list.append(node);
    }
    for (const g of groups) {
      kindsBox.append(section(host, `group:${g.key}`, (words.groups && words.groups[g.key]) || g.key, g.now, g.list));
    }
    host.append(kindsBox);
    if (extra) {
      extra.classList.add('mp-extra');
      host.append(extra);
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

  window.FW_MAPPICK = { render, modelsFor, kindsOf, shortName, km, kindFor, usable };
})();
