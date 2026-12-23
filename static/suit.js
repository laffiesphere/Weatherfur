/* What the visitor wears, and the picker to say so.

   The index is scored on the server for a suit profile (app/profiles.py): a
   full suit, part of one, or none. This file keeps the visitor's choice --
   in this browser only, under efw.suit -- and draws the picker: four presets
   and a cross-section of a suit whose parts are clicked on and off.

   The cross-section is /suit/figure.svg, read in as markup so its parts can be
   clicked and painted. Any element in it with data-part="head|body|handpaws|
   feetpaws|tail" is a part; see the comment at the top of that file for the
   rest of the contract. Replacing the file replaces the drawing.

   ES2018 on purpose, like every script here: see tests/test_frontend_syntax.py. */

window.FW_SUIT = (function () {
  const KEY = 'efw.suit';
  const PARTS = ['head', 'body', 'handpaws', 'feetpaws', 'tail'];
  const PRESETS = {
    none: [],
    partial: ['head', 'handpaws', 'tail'],
    fullpartial: ['head', 'handpaws', 'feetpaws', 'tail'],
    fullsuit: PARTS.slice(),
  };
  const ORDER = ['none', 'partial', 'fullpartial', 'fullsuit'];
  const DEFAULT = 'fullsuit';
  const FIGURE_URL = '/suit/figure.svg';

  const T = (key, vars) => window.EFW_I18N.T(key, vars);
  const listeners = [];
  let figureMarkup = null;
  let figureRequest = null;

  function sorted(parts) {
    return PARTS.filter((part) => parts.indexOf(part) !== -1);
  }

  function keyOf(parts) {
    const clean = sorted(parts).join(',');
    for (const name of ORDER) if (PRESETS[name].join(',') === clean) return name;
    return 'custom';
  }

  /** "partial", or "head,tail" for anything that is not a preset. */
  function token(parts) {
    const key = keyOf(parts);
    return key === 'custom' ? sorted(parts).join(',') : key;
  }

  /** Parts from a token, or null for anything unreadable. */
  function parse(text) {
    if (typeof text !== 'string') return null;
    const value = text.trim().toLowerCase();
    if (!value) return null;
    if (PRESETS[value]) return PRESETS[value].slice();
    const parts = value.split(',').map((p) => p.trim()).filter(Boolean);
    if (!parts.every((part) => PARTS.indexOf(part) !== -1)) return null;
    return sorted(parts);
  }

  function stored() {
    try {
      return localStorage.getItem(KEY);
    } catch (error) {
      return null; // private window, blocked storage: just not remembered
    }
  }

  /** The visitor's parts: ?suit= in the address, then the stored choice, then
      a full suit -- the index as it always was. */
  function get() {
    const asked = parse(new URLSearchParams(location.search).get('suit'));
    if (asked) return asked;
    return parse(stored()) || PRESETS[DEFAULT].slice();
  }

  function set(parts) {
    const clean = sorted(parts);
    try {
      localStorage.setItem(KEY, token(clean));
    } catch (error) {
      /* not remembered, still applied */
    }
    // A ?suit= in the address would outrank the choice just made.
    const params = new URLSearchParams(location.search);
    if (params.has('suit')) {
      params.delete('suit');
      const query = params.toString();
      history.replaceState(history.state, '', `${location.pathname}${query ? `?${query}` : ''}`);
    }
    for (const listener of listeners) listener(clean);
  }

  function onChange(listener) {
    listeners.push(listener);
  }

  function partName(part) {
    return T(`suit.part.${part}`);
  }

  function presetName(key) {
    return T(`suit.preset.${key}`);
  }

  /** "Partial (head, hand paws, tail)" -- or just the preset for the ends. */
  function describe(parts) {
    const key = keyOf(parts);
    if (key === 'none' || key === 'fullsuit') return presetName(key);
    const list = sorted(parts).map(partName).join(', ');
    return key === 'custom' ? `${presetName('custom')}: ${list}` : `${presetName(key)} (${list})`;
  }

  /** The index's name for these parts: a fursuiting index for anyone in suit,
      an outdoor index for everyone else. */
  function indexName(parts) {
    return T(parts.length ? 'suit.indexSuited' : 'suit.indexPlain');
  }

  /* ------------------------------------------------------------ the figure */

  function loadFigure() {
    if (figureMarkup !== null) return Promise.resolve(figureMarkup);
    if (!figureRequest) {
      figureRequest = fetch(FIGURE_URL)
        .then((response) => (response.ok ? response.text() : ''))
        .catch(() => '')
        .then((markup) => {
          figureMarkup = markup;
          return markup;
        });
    }
    return figureRequest;
  }

  function placeFigure(host, markup, state) {
    host.innerHTML = '';
    if (!markup) {
      host.hidden = true; // the checkboxes beside it still do the job
      return [];
    }
    const doc = new DOMParser().parseFromString(markup, 'image/svg+xml');
    const svg = doc.documentElement;
    if (!svg || svg.nodeName.toLowerCase() !== 'svg') {
      host.hidden = true;
      return [];
    }
    // Nothing from the file runs: the drawing is pictures, not code.
    for (const node of svg.querySelectorAll('script, foreignObject')) node.remove();
    svg.removeAttribute('width');
    svg.removeAttribute('height');
    svg.setAttribute('class', 'suit-art');
    svg.setAttribute('role', 'group');
    svg.setAttribute('aria-label', T('suit.figureLabel'));
    for (const region of svg.querySelectorAll('[data-part]')) {
      const part = region.getAttribute('data-part');
      if (PARTS.indexOf(part) === -1) continue;
      region.setAttribute('tabindex', '0');
      region.setAttribute('role', 'checkbox');
      region.setAttribute('aria-label', partName(part));
      const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
      title.textContent = partName(part);
      region.insertBefore(title, region.firstChild);
    }
    host.hidden = false;
    host.append(document.importNode(svg, true));
    // Listeners go on the copy in the page: importNode copies markup only.
    const placed = Array.prototype.slice
      .call(host.querySelectorAll('[data-part]'))
      .filter((region) => PARTS.indexOf(region.getAttribute('data-part')) !== -1);
    for (const region of placed) {
      const part = region.getAttribute('data-part');
      const toggle = () => state.toggle(part);
      region.addEventListener('click', toggle);
      region.addEventListener('keydown', (event) => {
        if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault();
          toggle();
        }
      });
    }
    return placed;
  }

  /** The figure as a picture only, with `parts` painted in: the example on
      the front page. Nothing in it can be clicked. */
  function drawStatic(host, parts) {
    host.innerHTML = '';
    host.classList.add('suit-figure', 'is-static');
    return loadFigure().then((markup) => {
      if (!markup) return;
      const doc = new DOMParser().parseFromString(markup, 'image/svg+xml');
      const svg = doc.documentElement;
      if (!svg || svg.nodeName.toLowerCase() !== 'svg') return;
      for (const node of svg.querySelectorAll('script, foreignObject')) node.remove();
      svg.removeAttribute('width');
      svg.removeAttribute('height');
      svg.setAttribute('class', 'suit-art');
      svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('focusable', 'false');
      for (const region of svg.querySelectorAll('[data-part]')) {
        if (parts.indexOf(region.getAttribute('data-part')) !== -1) region.setAttribute('class', 'is-on');
      }
      host.append(document.importNode(svg, true));
    });
  }

  /* ------------------------------------------------------------ the picker */

  /**
   * Draw the picker into `host`.
   *
   * options.compact: presets only, with the figure behind a "Customise" button.
   * options.presets: which presets get a button (default all four); one chosen
   * through "Customise" that is not among them still shows, lit.
   * Changes are saved and announced through onChange() at once; there is no
   * "apply" step to forget.
   */
  function mount(host, options) {
    const opts = options || {};
    let parts = get();
    let regions = [];

    host.innerHTML = '';
    host.classList.add('suit-picker');
    if (opts.compact) host.classList.add('is-compact');

    const presets = document.createElement('div');
    presets.className = 'suit-presets';
    presets.setAttribute('role', 'radiogroup');
    presets.setAttribute('aria-label', T('suit.presetsLabel'));
    host.append(presets);

    const body = document.createElement('div');
    body.className = 'suit-body';
    const figure = document.createElement('div');
    figure.className = 'suit-figure';
    const side = document.createElement('div');
    side.className = 'suit-side';
    const hint = document.createElement('p');
    hint.className = 'suit-hint';
    const list = document.createElement('ul');
    list.className = 'suit-parts';
    side.append(hint, list);
    body.append(figure, side);
    host.append(body);

    let customise = null;
    if (opts.compact) {
      customise = document.createElement('button');
      customise.type = 'button';
      customise.className = 'suit-customise';
      customise.setAttribute('aria-expanded', 'false');
      customise.addEventListener('click', () => {
        body.hidden = !body.hidden;
        customise.setAttribute('aria-expanded', String(!body.hidden));
        draw();
      });
      const escape = (event) => {
        if (event.key !== 'Escape' || body.hidden) return;
        customise.click();
        customise.focus();
      };
      customise.addEventListener('keydown', escape);
      body.addEventListener('keydown', escape);
      presets.after(customise);
      body.hidden = true;
    }

    const state = {
      toggle(part) {
        parts = parts.indexOf(part) === -1 ? sorted(parts.concat([part])) : parts.filter((p) => p !== part);
        set(parts);
        draw();
      },
    };

    function draw() {
      const key = keyOf(parts);
      presets.innerHTML = '';
      const shown = (opts.presets || ORDER).slice();
      if (shown.indexOf(key) === -1) shown.push(key);
      for (const name of shown) {
        const button = document.createElement('button');
        button.type = 'button';
        button.setAttribute('role', 'radio');
        button.setAttribute('aria-checked', String(name === key));
        button.className = name === key ? 'active' : '';
        button.textContent = presetName(name);
        if (name !== 'custom') {
          button.title = PRESETS[name].length ? PRESETS[name].map(partName).join(', ') : T('suit.noneHint');
          button.addEventListener('click', () => {
            parts = PRESETS[name].slice();
            set(parts);
            draw();
          });
        } else {
          button.disabled = true;
        }
        presets.append(button);
      }
      if (customise) {
        // Into its label when the page gave the button an icon (app.js).
        const label = customise.querySelector('.suit-customise-label') || customise;
        label.textContent = T(body.hidden ? 'suit.customise' : 'suit.customiseDone');
        // On a phone the button is an icon and this is its only name.
        if (customise.hasAttribute('aria-label')) customise.setAttribute('aria-label', label.textContent);
        if (customise.title) customise.title = T('suit.outfit');
      }

      hint.textContent = T('suit.hint');
      list.innerHTML = '';
      for (const part of PARTS) {
        const item = document.createElement('li');
        const label = document.createElement('label');
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = parts.indexOf(part) !== -1;
        box.addEventListener('change', () => state.toggle(part));
        const name = document.createElement('span');
        name.textContent = partName(part);
        label.append(box, name);
        item.append(label);
        list.append(item);
      }
      for (const region of regions) {
        const on = parts.indexOf(region.getAttribute('data-part')) !== -1;
        region.classList.toggle('is-on', on);
        region.setAttribute('aria-checked', String(on));
      }
    }

    draw();
    loadFigure().then((markup) => {
      regions = placeFigure(figure, markup, state);
      draw();
    });

    return {
      /** Redraw in the current language. */
      refresh() {
        parts = get();
        for (const region of regions) {
          const name = partName(region.getAttribute('data-part'));
          region.setAttribute('aria-label', name);
          const title = region.querySelector('title');
          if (title) title.textContent = name;
        }
        draw();
      },
    };
  }

  return {
    PARTS,
    PRESETS,
    ORDER,
    get,
    set,
    token,
    parse,
    keyOf,
    describe,
    indexName,
    presetName,
    partName,
    onChange,
    mount,
    drawStatic,
  };
})();
