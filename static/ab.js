/* Design variants side by side: the A/B switch of the test site.

   Where a design question has more than one good answer, both are built and
   the page wears one of them, chosen here. Each choice is an attribute on
   <html> (data-ab-name="value"), so the CSS and the scripts pick it up;
   the first option of each is what everyone sees.

   The panel to switch them only appears with ?ab in the address (it is then
   remembered in this browser; ?ab=off forgets it). A single choice can go in
   the address too, to send someone one variant: ?ab&name=value.

   Loaded in <head>, before the page is drawn, so a variant never flickers.
   Settled variants are removed from here and from the CSS. ES2018. */
window.FW_AB = (function () {
  'use strict';

  // Settled on 2026-11-20: buttons matte with the offset slab (press.css),
  // the rail as all the names on one line (home.css), the strip x²/a with
  // a = 1 (overview.js). On 2026-11-21: a thin line between the two blocks
  // of "How it works" (home.css).
  // On 2026-11-21 also: a hand of five furcaster cards (overview.js).
  // Round 8 settled 2026-11-23 (the user's picks): facts table with the
  // status line under it, comfy spacing, three fact tiles, soft FSI tile,
  // violet edge, day columns for the crystal ball, arrows on the edges,
  // every 16 s, smaller headline; list: wide box, big countdown, pulsing
  // dot, airy rows, icon + score, live first then by date, legend below.
  // Round 9 settled 2026-11-24: menus per group, drawer from the left,
  // the quick desk with templates, common kinds and length chips, and the
  // deep day sky (theme.css).
  // Round 10 settled 2026-11-24: pill tabs, a grey tab says why on hover,
  // the big header, the outfit right of the tabs, Customise with words,
  // the disclaimer as a line under the crystal ball's summary.
  // Round 11 settled 2026-11-28 (forecast card, front + Crystal ball tab):
  // FSI | facts | days side by side, the wider front card, large FSI, fact
  // tiles, no pressure, the crystal ball's first fact as Weather (from the
  // pressure anomaly), day temperatures as low, bar, high.
  // Model maps settled 2026-11-28 (round 2): the picker as two buttons with
  // panels (mappick.js), the field drawn by the page (fieldlayer.js), the
  // coasts and borders over it.
  // Round 12 settled 2026-11-28 (the widget, compared on /widget): the index
  // in a soft tile, now/high/low/rain on one line with thin rules, the
  // warnings in the dashed box (embed.css). An experiment may carry
  // `pages: ['/widget', '/embed']` to keep its switch off other pages'
  // panels; the widget's own frame wears the picks without a panel.
  // Settled 2026-11-29: "How it works" from the example day, the "Two
  // weeks ahead" strip kept as the bowtie with the climate in orange
  // before the crystal ball.
  const EXPERIMENTS = [
    // Clean round 2026-12-13 (theme.css): in the night, are boxes told apart
    // by a step in tone only, or by the old thin light edge as well?
    { key: 'edges', group: 'Design', label: 'Night: box edges',
      options: [['tone', 'Tone step, no lines'], ['lines', 'Thin lines (old)']] },
    // Event page, simple view (clean round 2026-12-13, docs/CLEAN-ROUND.md).
    // '/e/*' matches every event. Read by easy.css only.
    { key: 'ev-controls', group: 'Event page', label: 'Simple view controls', pages: ['/e/*'],
      options: [['two', 'Suit + Details'], ['tabs', 'Suit + Details + tabs']] },
    { key: 'ev-time', group: 'Event page', label: 'Simple view: time', pages: ['/e/*'],
      options: [['days', 'Day list'], ['hours', 'Hour row'], ['both', 'Both']] },
    { key: 'ev-maps', group: 'Event page', label: 'Simple view: small maps', pages: ['/e/*'],
      options: [['off', 'Hidden'], ['on', 'Shown']] },
    { key: 'ev-details', group: 'Event page', label: 'Details control', pages: ['/e/*'],
      options: [['toggle', 'One button'], ['pair', 'Simple | Details']] },
    // Copy round 2026-12-13 (docs/COPY-AUDIT.md): taste calls on words.
    // The guide's line under its title (guide.js reads it).
    { key: 'tagline', group: 'Words', label: 'Tagline', pages: ['/guide'],
      options: [['plain', 'For organisers + numbers'], ['suit', 'In suit or out'], ['ask', 'Can I go out in this?']] },
    // How furry the 404 talks (notfound.js reads it).
    { key: 'tone', group: 'Words', label: 'Tone', options: [['plain', 'Plain'], ['furry', 'A little furry']] },
    // Clean round 2026-12-13, front page (overview.js conDays, home.css).
    // The con's days on the featured card.
    { key: 'front-days', group: 'Front page', label: 'Con days', pages: ['/'],
      options: [['tiles', 'Row of day tiles'], ['bar', 'Thin bar'], ['rows', 'Rows (before)']] },
    // How much of the page sits below the forecast.
    { key: 'front-below', group: 'Front page', label: 'Below the fold', pages: ['/'],
      options: [['short', 'Events + organisers'], ['more', '+ partners, furcasters'], ['all', 'Everything (before)']] },
  ];
  const PANEL_KEY = 'fw.ab';
  const root = document.documentElement;
  const listeners = [];

  function storage(action, key, value) {
    try {
      if (action === 'get') return localStorage.getItem(key);
      if (action === 'set') localStorage.setItem(key, value);
      if (action === 'del') localStorage.removeItem(key);
    } catch (error) {
      /* private window: variants still work for this visit */
    }
    return null;
  }

  const params = new URLSearchParams(location.search);
  if (params.get('ab') === 'off') {
    storage('del', PANEL_KEY);
    for (const exp of EXPERIMENTS) storage('del', `${PANEL_KEY}.${exp.key}`);
  } else if (params.has('ab')) {
    storage('set', PANEL_KEY, '1');
  }
  const testing = storage('get', PANEL_KEY) === '1';

  function valid(exp, value) {
    return exp.options.some((option) => option[0] === value);
  }

  function get(key) {
    return root.getAttribute(`data-ab-${key}`);
  }

  function set(key, value) {
    root.setAttribute(`data-ab-${key}`, value);
    if (testing) storage('set', `${PANEL_KEY}.${key}`, value);
    for (const listener of listeners) listener(key, value);
  }

  // Everyone gets the first option; the tester gets what they chose.
  for (const exp of EXPERIMENTS) {
    let value = exp.options[0][0];
    if (testing) {
      const stored = storage('get', `${PANEL_KEY}.${exp.key}`);
      if (valid(exp, stored)) value = stored;
      const asked = params.get(exp.key);
      if (valid(exp, asked)) value = asked;
    }
    root.setAttribute(`data-ab-${exp.key}`, value);
  }

  const here = location.pathname.replace(/\/+$/, '') || '/';
  // A page ending in '*' is a prefix: '/e/*' is every event page.
  const onPage = (page) => (page.slice(-1) === '*' ? here.indexOf(page.slice(0, -1)) === 0 : page === here);
  const shown = EXPERIMENTS.filter((exp) => !exp.pages || exp.pages.some(onPage));
  // Inside a frame (the widget in the builder's preview) the page around it
  // carries the panel; the frame only wears the choices.
  let framed = false;
  try { framed = window.top !== window; } catch (error) { framed = true; }

  function panel() {
    const box = document.createElement('aside');
    box.className = 'ab-panel';
    box.setAttribute('aria-label', 'Design variants');
    const head = document.createElement('div');
    head.className = 'ab-head';
    const title = document.createElement('b');
    title.textContent = 'Variants';
    const fold = document.createElement('button');
    fold.type = 'button';
    fold.textContent = '–';
    fold.title = 'Fold';
    fold.addEventListener('click', () => {
      box.classList.toggle('is-folded');
      fold.textContent = box.classList.contains('is-folded') ? '+' : '–';
    });
    head.append(title, fold);
    box.append(head);
    let group = '';
    for (const exp of shown) {
      if (exp.group && exp.group !== group) {
        group = exp.group;
        const sub = document.createElement('p');
        sub.className = 'ab-group';
        sub.textContent = group;
        box.append(sub);
      }
      const row = document.createElement('label');
      row.className = 'ab-row';
      const name = document.createElement('span');
      name.textContent = exp.label;
      const select = document.createElement('select');
      for (const option of exp.options) {
        const item = document.createElement('option');
        item.value = option[0];
        item.textContent = option[1];
        select.append(item);
      }
      select.value = get(exp.key);
      select.addEventListener('change', () => set(exp.key, select.value));
      row.append(name, select);
      box.append(row);
    }
    // Your picks as an address line, to send back: shown, selectable, and
    // copied with the button where the browser allows it.
    const picks = document.createElement('div');
    picks.className = 'ab-row ab-picks';
    const picksLabel = document.createElement('span');
    picksLabel.textContent = 'My picks (send these to Claude)';
    const field = document.createElement('input');
    field.readOnly = true;
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.textContent = 'Copy my picks';
    const refresh = () => {
      field.value = '?ab&' + shown.map((exp) => `${exp.key}=${get(exp.key)}`).join('&');
    };
    refresh();
    listeners.push(refresh);
    field.addEventListener('focus', () => field.select());
    copy.addEventListener('click', () => {
      field.select();
      let done = false;
      try { done = document.execCommand('copy'); } catch (error) { done = false; }
      if (!done && navigator.clipboard) navigator.clipboard.writeText(field.value).then(() => { copy.textContent = 'Copied'; }, () => {});
      copy.textContent = done ? 'Copied' : 'Select and copy the line';
      setTimeout(() => { copy.textContent = 'Copy my picks'; }, 2000);
    });
    picks.append(picksLabel, field, copy);
    box.append(picks);
    const note = document.createElement('p');
    note.className = 'ab-note';
    note.textContent = 'Test site only. ?ab=off hides this.';
    box.append(note);
    document.body.append(box);
  }

  // Nothing to compare: no panel.
  if (testing && shown.length && !framed) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', panel);
    else panel();
  }

  return {
    EXPERIMENTS,
    get,
    set,
    onChange: (listener) => listeners.push(listener),
    testing,
  };
})();
