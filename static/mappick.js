/* The model-map picker (2026-11-28): parameter first, then from which model.

   - the parameters are every one any offered model has, in columns by group
     (surface, clouds and precipitation, upper air, convection), the way a
     weather chart service lays out its menu;
   - the models are only those that have the chosen parameter, sharpest grid
     first, in columns by producer;
   - choosing a parameter the model on show lacks moves to the sharpest one
     that has it (the page keeps the reader's own choice and goes back to it).

   One line on the page: [Parameter ▾ 2 m temperature] [Model ▾ ICON-D2 2.2 km]
   and whatever the page adds after it (the lines switch). Each opens a panel.
   Round 1 had a second look, two rows of pills; the user chose the panels
   (round 2, 2026-11-28) and asked for it more concise and more technical.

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

  /** "DWD ICON-D2" -> "ICON-D2": the producer is said elsewhere. */
  function shortName(model) {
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

  let openPanel = null;

  function closePanel() {
    if (!openPanel) return;
    openPanel.panel.hidden = true;
    openPanel.button.setAttribute('aria-expanded', 'false');
    openPanel = null;
  }

  document.addEventListener('click', (event) => {
    if (openPanel && !openPanel.wrap.contains(event.target)) closePanel();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closePanel();
  });

  function menu(label, value, sub, fill) {
    const wrap = el('div', 'mp-menu');
    const button = el('button', 'mp-open');
    button.type = 'button';
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-haspopup', 'true');
    button.append(el('span', 'mp-k', label), el('span', 'mp-v', value));
    if (sub) button.append(el('small', 'mp-km', sub));
    button.append(el('span', 'mp-caret', '▾'));
    const panel = el('div', 'mp-panel');
    panel.hidden = true;
    fill(panel);
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      const wasOpen = openPanel && openPanel.panel === panel;
      closePanel();
      if (wasOpen) return;
      panel.hidden = false;
      button.setAttribute('aria-expanded', 'true');
      openPanel = { wrap, panel, button };
      const chosen = panel.querySelector('.active');
      if (chosen) chosen.focus({ preventScroll: true });
    });
    wrap.append(button, panel);
    return wrap;
  }

  /** Columns of plain entries under a small heading each. */
  function columns(panel, entries, groupOf, heading, item) {
    const cols = el('div', 'mp-cols');
    let group = null;
    let list = null;
    for (const entry of entries) {
      const g = groupOf(entry);
      if (g !== group) {
        group = g;
        const col = el('div', 'mp-col');
        col.append(el('p', 'mp-head', heading(g)));
        list = el('div', 'mp-list');
        col.append(list);
        cols.append(col);
      }
      list.append(item(entry));
    }
    panel.append(cols);
  }

  function entry(text, sub, active, title, pick) {
    const button = el('button', `mp-item${active ? ' active' : ''}`);
    button.type = 'button';
    button.append(el('span', 'mp-name', text));
    if (sub) button.append(el('small', 'mp-km', sub));
    if (title) button.title = title;
    button.setAttribute('aria-pressed', String(active));
    button.addEventListener('click', () => {
      closePanel();
      pick();
    });
    return button;
  }

  /**
   * Draw the picker into host.
   * state: { kinds: [{key, label, group, note}], kind,
   *          models: [{id, name, origin, grid_km}] (only those with the kind), model }
   * on:    { kind(key), model(id) }
   * words: { model, what, groups: {surface, precip, upper, convection, pollen} }
   */
  function render(host, state, on, words) {
    if (!host) return;
    closePanel();
    host.innerHTML = '';
    host.classList.add('mp');
    const bar = el('div', 'mp-bar');
    const kind = state.kinds.find((k) => k.key === state.kind) || state.kinds[0];
    bar.append(
      menu(words.what, kind ? kind.label : '', '', (panel) => {
        columns(
          panel,
          state.kinds,
          (k) => k.group,
          (g) => (words.groups && words.groups[g]) || g,
          (k) => {
            const item = entry(k.label, '', k.key === state.kind, k.note, () => on.kind(k.key));
            item.dataset.param = k.key;
            return item;
          }
        );
      })
    );
    const model = state.models.find((m) => m.id === state.model);
    if (state.models.length > 1) {
      bar.append(
        menu(words.model, model ? shortName(model) : '', model ? km(model) : '', (panel) => {
          const sorted = state.models
            .slice()
            .sort((a, b) => (a.origin || '').localeCompare(b.origin || '') || (a.grid_km || 99) - (b.grid_km || 99));
          columns(
            panel,
            sorted,
            (m) => m.origin || '',
            (g) => g,
            (m) => {
              const item = entry(shortName(m), km(m), m.id === state.model, [m.name, m.origin].filter(Boolean).join(', '), () => on.model(m.id));
              item.dataset.model = m.id;
              return item;
            }
          );
        })
      );
    } else if (model) {
      bar.append(el('span', 'mp-single', `${words.model}: ${shortName(model)}${km(model) ? `, ${km(model)}` : ''}`));
    }
    host.append(bar);
  }

  /** Models that have a kind, sharpest first. */
  function modelsFor(models, kind) {
    return (models || [])
      .filter((m) => (m.kinds || []).indexOf(kind) >= 0)
      .sort((a, b) => (a.grid_km || 99) - (b.grid_km || 99));
  }

  /** Every kind any model has, in the given order. */
  function kindsOf(models, order) {
    const have = new Set();
    for (const m of models || []) for (const k of m.kinds || []) have.add(k);
    return (order || []).filter((k) => have.has(k));
  }

  window.FW_MAPPICK = { render, modelsFor, kindsOf, shortName, km };
})();
