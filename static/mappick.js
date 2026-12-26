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
