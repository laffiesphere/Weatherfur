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
  // Settled 2026-12-13 (clean round 1, words): tone = furry, the 404 says
  // "This page wandered off to the headless lounge." (notfound.js);
  // tagline = plain, the guide keeps "For organisers, and every number on
  // the site in plain words." (guide.html, the suit/ask lines left guide.js).
  // Settled 2026-12-13 (clean round 1, design + front page): edges = tone,
  // boxes part by a step in surface tone, no lines, by night and by day
  // (theme.css); front-days = tiles, the con's days as a row of day tiles
  // (overview.js conDays, home.css); front-below = more, under the forecast
  // the partners, the events, the furcasters and the organisers' part.
  // Settled 2026-12-13 (clean round 1, event page, easy.css): ev-controls =
  // two, one row over the page with the suit and the view switch (the tabs
  // became the menu beside the page); ev-time = days, the simple view shows
  // the days, not the hour row; ev-maps = off, no small maps in the simple
  // view; ev-details = pair, "Simple | Details" as two buttons.
  // Settled 2026-12-13 (clean round 2, event page, easy.css): ev-menu = list,
  // on a wide screen the event's menu is a column with each icon beside its
  // label (the slim rail with the icon over it went).
  // Settled 2026-12-13 (clean round 2, model maps): ov-temp = t2m, the
  // overview chart's ground is the 2 m temperature (fieldlayer.js
  // paintTemperature); the 850 hPa variant and its field went.
  // Settled 2026-12-13 (clean round 2, climate page, climate.js): cl-hero =
  // stripes, the first screen shows the con's own warming stripes with the
  // afternoon high under then, now and soon (the hundred-day grids went);
  // cl-risk = direct, "Heat in a suit can make you seriously ill",
  // "Heatstroke is a medical emergency. It can kill." (the calm words went).
  // Settled 2026-12-13 (clean round 5, furcaster desk, desk.css): desk-phone
  // = tabs, under 960 px one part at a time with the tab bar at the foot (the
  // stacked page went); desk-start = templates, the fields wait for a
  // template or "Write your own"; desk-light = buttons, three wide tinted
  // buttons (the dark traffic-light housing went).
  // Settled 2026-12-13 (clean round 5, admin, admin.css): adm-nav = side, the
  // admin's sections as a sidebar at the left edge (the tab row on top went).
  // Settled 2026-12-14 (logo): front-logo = hero, but the owner wanted the
  // logo in the top bar instead of the words, its name turning with the
  // featured con there (logo.css; the hero copy over the line went).
  // Settled 2026-12-20 (human round 6): font = signika, for everything
  // (theme.css; twenty were compared); on a phone the event's simple view is
  // the timetable and the detailed view opens with the meteogram (evlook.js;
  // the coloured card, the tiles and the written forecast went).
  // Settled 2026-12-21 (human round 7, docs/AI-TELLS.md, the owner's
  // picks): ev-desk = board, on a large screen the hour it is now large on
  // the left and the days beside it (evlook.js; "now on top, today wide"
  // and the timetable there went); front-trust = strip, the partners'
  // logos moving, under "Also used by other conventions!" (overview.js;
  // the one sentence went); sky = meteocons, the icon set as before
  // (chart.js; the drawings stay in static/icons/drawn); ground = slate,
  // the blue-grey night and its soft blue accent (theme.css; night blue
  // and charcoal went); boxes = cards, the parts of a page in flat boxes
  // (plain.css, evlook.css; open parts with a line went); corners = soft,
  // slightly rounded (theme.css; square and round went).
  // Settled 2026-12-26 (furcaster card, furcards.css): card = poster, a large
  // picture with the name running up the left side (the framed card, the
  // spine and the paper one went). Open: how the picture ends towards the name.
  const EXPERIMENTS = [
    { key: 'edge', label: 'Card: edge of the picture', pages: ['/', '/furcasters', '/furcaster/cards'],
      options: [['slant', 'Slant, with a foil rim'], ['clouds', 'Clouds'], ['dots', 'Comic dots']] },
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

  /** "Previous" and "Next" under a choice of many: to flip through them
      without opening the list each time. */
  function stepper(exp, select) {
    const row = document.createElement('div');
    row.className = 'ab-step';
    const turn = (by) => {
      const count = exp.options.length;
      select.selectedIndex = (select.selectedIndex + by + count) % count;
      set(exp.key, select.value);
    };
    for (const [words, by] of [['Previous', -1], ['Next', 1]]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = words;
      button.addEventListener('click', () => turn(by));
      row.append(button);
    }
    return row;
  }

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
      if (exp.options.length > 2) box.append(stepper(exp, select));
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
