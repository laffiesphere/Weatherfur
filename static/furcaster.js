/* The furcaster desk (/furcaster, 2026-11-21, overhauled the same day): post,
   change and end warnings for an event, in five steps: the event, a traffic
   light (green good to know, yellow take care, red act now), what it is
   about, the words, the time. Words only, no emojis.

   Reads and writes /furcaster/api (app/furcasters.py) with the session
   cookie the login sets; every write carries X-FW-Request: 1 (app/auth.py).
   English only for now. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  const NAME_KEY = 'fw.furcaster.name';
  const EVENT_KEY = 'fw.furcaster.event';
  const LIGHT_ORDER = ['green', 'yellow', 'red'];
  const whenTime = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' });

  function detail(data, status) {
    if (data && typeof data.detail === 'string') return data.detail;
    if (data && Array.isArray(data.detail)) return data.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join('; ');
    return `The server answered ${status}`;
  }

  async function api(path, options) {
    const opts = options || {};
    const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    const response = await fetch(`/furcaster/api${path}`, init);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const error = new Error(detail(data, response.status));
      error.status = response.status;
      if (response.status === 401 && path !== '/login') showLogin(session);
      throw error;
    }
    return data;
  }

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `message${kind ? ` is-${kind}` : ''}`;
  }

  function remember(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (error) {
      /* a private window */
    }
    return null;
  }

  /* An action that asks twice: the first tap arms it for four seconds. */
  function twice(button, armedText, run) {
    const plain = button.textContent;
    let armed = 0;
    button.addEventListener('click', async () => {
      if (!armed) {
        button.textContent = armedText;
        button.classList.add('is-armed');
        armed = setTimeout(() => {
          armed = 0;
          button.textContent = plain;
          button.classList.remove('is-armed');
        }, 4000);
        return;
      }
      clearTimeout(armed);
      armed = 0;
      button.textContent = plain;
      button.classList.remove('is-armed');
      await run();
    });
  }

  /* A datetime-local value in this phone's time, and back. */
  const pad = (n) => String(n).padStart(2, '0');
  const local = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  const fromLocal = (text) => new Date(text);

  let session = { names: [], kinds: [], levels: {} };
  let events = [];
  let editing = null;
  let level = 'yellow';
  let kind = 'thunderstorm';

  /* ---------- The quick desk (2026-11-23) ----------
     The user: not a simpler page, a quicker one. Picked 2026-11-24: one
     card with a label on the left of each row; templates on top; the common
     kinds with icons, the rest folded; length chips, exact times folded;
     the state of the weather, the preview, Post and what is posted beside. */
  const QUICK = true;

  /** The kinds most posts are about, first, with a line icon each. */
  const COMMON = ['thunderstorm', 'heavy_rain', 'gusts', 'heat', 'sun', 'cold', 'ice', 'fog', 'other'];
  const ICONS = {
    thunderstorm: '<path d="M7 15a4 4 0 0 1 .5-8 5 5 0 0 1 9.6 1.4A3.3 3.3 0 0 1 17 15"/><path d="M12.5 12l-2.5 4h3l-2 4"/>',
    heavy_rain: '<path d="M7 13a4 4 0 0 1 .5-8 5 5 0 0 1 9.6 1.4A3.3 3.3 0 0 1 17 13"/><path d="M8 16l-1 3M12 16l-1 3M16 16l-1 3"/>',
    gusts: '<path d="M3 8h10a2.5 2.5 0 1 0-2.5-2.5M3 12h15a3 3 0 1 1-3 3M3 16h7"/>',
    heat: '<path d="M14 14.8V5a2 2 0 1 0-4 0v9.8a4 4 0 1 0 4 0z"/><path d="M18 6v5M16 8l2-2 2 2"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    cold: '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5L12 7l2.5-2.5M9.5 19.5L12 17l2.5 2.5"/>',
    ice: '<path d="M4 18h16"/><path d="M9 15c-1-2 .5-4 2-4.5M14 8.5a1.5 1.5 0 1 0 0-.01"/><path d="M11 10.5l3.5 3.5L17 13"/>',
    fog: '<path d="M4 9h16M6 13h14M4 17h12M8 5h8"/>',
    other: '<circle cx="6" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18" cy="12" r="1.3"/>',
  };
  function kindIcon(id) {
    const span = el('span', 'kind-icon');
    span.setAttribute('aria-hidden', 'true');
    span.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[id] || ICONS.other}</svg>`;
    return span;
  }

  /** One tap fills the form: level, kind, headline, what to do, how long. */
  const TEMPLATES = [
    { level: 'red', kind: 'thunderstorm', hours: 2, title: 'Thunderstorm close: suits inside', text: 'Lightning within reach. Take suits and heads inside, the outdoor programme pauses.' },
    { level: 'yellow', kind: 'thunderstorm', hours: 6, title: 'Thunderstorms possible later today', text: 'Keep an eye on the sky and a way inside close by.' },
    { level: 'yellow', kind: 'heavy_rain', hours: 3, title: 'Heavy showers: covers ready', text: 'Rain covers for suits and props. Paths get slippery.' },
    { level: 'yellow', kind: 'gusts', hours: 3, title: 'Storm gusts: hold on to heads and props', text: 'Signs and light props can fly. Take care on open ground.' },
    { level: 'yellow', kind: 'heat', hours: 6, title: 'Heat: short suit rounds', text: 'Suit in short rounds, drink often, use the headless lounge.' },
    { level: 'red', kind: 'heat', hours: 4, title: 'Strong heat: no fullsuits outside', text: 'Stay in the shade or indoors. Breaks every 20 minutes.' },
    { level: 'yellow', kind: 'ice', hours: 6, title: 'Slippery ground outside', text: 'Paws have little grip. Walk slowly, use the gritted paths.' },
    { level: 'green', kind: 'other', hours: 2, title: 'All clear again', text: 'The weather has settled. Enjoy the con.' },
  ];
  let titleAuto = true; // the headline is ours until someone types in it

  /* A traffic light, its lamps in a dark housing, one lit. */
  function light(lit, big) {
    const box = el('span', `tl${big ? ' tl-big' : ''} tl-${lit}`);
    box.setAttribute('aria-hidden', 'true');
    for (const lamp of ['red', 'yellow', 'green']) box.append(el('i', `is-${lamp}${lamp === lit ? ' on' : ''}`));
    return box;
  }

  const levelInfo = (name) => (session.levels || {})[name] || { color: '#f2b705', label: name, hint: '' };
  function kindLabel(id) {
    for (const group of session.kinds || []) {
      for (const k of group.kinds) if (k.id === id) return k.label;
    }
    return id;
  }

  /* ------------------------------------------------------------ login */

  function showLogin(info) {
    $('app-view').hidden = true;
    $('logout').hidden = true;
    $('login-view').hidden = false;
    $('nav-event').hidden = true;
    const closed = info && info.password_set === false;
    $('login-lead').textContent = closed
      ? 'The desk is closed: the admin has not set a furcaster password yet.'
      : 'Warn your con about the weather. Log in with the furcaster password your admin gave you.';
    $('login-button').disabled = closed;
  }

  $('login-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const loginForm = event.currentTarget;
    say($('login-error'), '');
    try {
      await api('/login', { method: 'POST', body: { password: loginForm.password.value } });
      loginForm.reset();
      session = await api('/session');
      start();
    } catch (problem) {
      say($('login-error'), problem.message, 'error');
    }
  });

  $('logout').addEventListener('click', async () => {
    try {
      await api('/logout', { method: 'POST' });
    } finally {
      showLogin(session);
    }
  });

  /* ------------------------------------------------------------ the form */

  const form = $('post-form');

  function fillNames() {
    const pick = form.author_pick;
    pick.innerHTML = '';
    for (const name of session.names || []) pick.append(new Option(name, name));
    pick.append(new Option('Someone else...', ''));
    const known = remember(NAME_KEY);
    if (known && (session.names || []).indexOf(known) !== -1) pick.value = known;
    else if (known) {
      pick.value = '';
      form.author.value = known;
    }
    $('author-other').hidden = pick.value !== '';
  }
  form.author_pick.addEventListener('change', () => {
    $('author-other').hidden = form.author_pick.value !== '';
    if (form.author_pick.value === '') form.author.focus();
    preview();
  });

  const isOn = (e, now) => new Date(e.start).getTime() <= now && new Date(e.end).getTime() > now;

  function fillEvents() {
    const select = form.event;
    const was = select.value || remember(EVENT_KEY);
    select.innerHTML = '';
    const now = Date.now();
    for (const e of events) {
      const label = `${e.name}${isOn(e, now) ? ', on now' : ''}${e.sample ? ' (sample)' : ''}`;
      select.append(new Option(label, e.slug));
    }
    // The event on now first, else the one chosen last time.
    const current = events.find((e) => isOn(e, now) && !e.sample);
    const known = events.some((e) => e.slug === was);
    select.value = known ? was : current ? current.slug : events.length ? events[0].slug : '';
    eventChanged();
  }

  function eventChanged() {
    const chosen = events.find((e) => e.slug === form.event.value);
    const link = $('nav-event');
    link.hidden = !chosen;
    if (chosen) {
      link.href = chosen.page || `/e/${chosen.slug}`;
      link.textContent = 'Its page';
      link.title = `${chosen.name}: its public page`;
      remember(EVENT_KEY, chosen.slug);
      const feed = '/api/v1/furcaster-warnings';
      $('notify-rss').href = `${feed}.rss?event=${encodeURIComponent(chosen.slug)}`;
      $('notify-api').href = `${feed}?event=${encodeURIComponent(chosen.slug)}`;
      $('official-note').textContent = chosen.country === 'DE'
        ? 'Beside DWD’s official warnings, never instead of them.'
        : 'Beside the official warnings of the national weather service, never instead of them.';
    }
    preview();
    loadNow();
  }
  form.event.addEventListener('change', eventChanged);

  /* ---------- the traffic light ---------- */

  function renderLights() {
    const host = $('lights');
    host.innerHTML = '';
    const housing = el('div', 'housing');
    for (const name of LIGHT_ORDER) {
      const info = levelInfo(name);
      const button = el('button', `lamp is-${name}${name === level ? ' on' : ''}`);
      button.type = 'button';
      button.setAttribute('role', 'radio');
      button.setAttribute('aria-checked', name === level ? 'true' : 'false');
      button.dataset.level = name;
      button.append(el('span', 'bulb'));
      const words = el('span', 'lamp-words');
      words.append(el('b', null, info.label), el('small', null, name.charAt(0).toUpperCase() + name.slice(1)));
      button.append(words);
      button.addEventListener('click', () => {
        level = name;
        renderLights();
        suggestTitle();
        preview();
      });
      housing.append(button);
    }
    host.append(housing);
    $('light-hint').textContent = levelInfo(level).hint;
    $('light-hint').className = `light-hint is-${level}`;
  }

  /* ---------- what about ---------- */

  let kindsOpen = false;
  function kindButton(k, withIcon) {
    const chip = el('button', `kind${k.id === kind ? ' on' : ''}`);
    chip.type = 'button';
    chip.setAttribute('role', 'radio');
    chip.setAttribute('aria-checked', k.id === kind ? 'true' : 'false');
    if (withIcon) chip.append(kindIcon(k.id));
    chip.append(document.createTextNode(k.label));
    chip.addEventListener('click', () => {
      kind = k.id;
      renderKinds();
      suggestTitle();
      preview();
    });
    return chip;
  }

  function renderKinds() {
    const host = $('kinds');
    host.innerHTML = '';
    const commonFirst = true;
    const more = $('more-kinds');
    if (commonFirst) {
      // The common ones as icon tiles; the one picked from the rest joins them.
      const row = el('div', 'kind-chips is-common');
      const shown = COMMON.slice();
      if (shown.indexOf(kind) === -1) shown.splice(shown.length - 1, 0, kind);
      for (const id of shown) row.append(kindButton({ id, label: kindLabel(id) }, true));
      host.append(row);
      more.hidden = false;
      more.setAttribute('aria-expanded', kindsOpen ? 'true' : 'false');
      more.textContent = kindsOpen ? 'Fewer kinds' : 'More kinds';
      if (!kindsOpen) return;
    } else {
      more.hidden = true;
    }
    for (const group of session.kinds || []) {
      const box = el('div', 'kind-group');
      box.append(el('p', 'kind-title', group.group));
      const chips = el('div', 'kind-chips');
      for (const k of group.kinds) chips.append(kindButton(k, false));
      box.append(chips);
      host.append(box);
    }
  }

  /* ---------- the time ---------- */

  function resetTimes() {
    const now = new Date();
    now.setSeconds(0, 0);
    form.start.value = local(now);
    form.end.value = local(new Date(now.getTime() + 3 * 3600000));
    spanNote();
  }

  function spanNote() {
    const note = $('span-note');
    note.className = 'note';
    if (!form.start.value || !form.end.value) {
      note.textContent = '';
      return;
    }
    const from = fromLocal(form.start.value);
    const until = fromLocal(form.end.value);
    const hours = (until - from) / 3600000;
    if (hours <= 0) {
      note.textContent = 'It ends before it starts.';
      note.classList.add('is-bad');
    } else if (hours > 96) {
      note.textContent = 'Four days at most. Post a new one after that.';
      note.classList.add('is-bad');
    } else if (until.getTime() <= Date.now()) {
      note.textContent = 'That time is already over.';
      note.classList.add('is-bad');
    } else {
      const length = hours < 1 ? `${Math.round(hours * 60)} min` : `${Math.round(hours * 10) / 10} h`;
      note.textContent = `${length}: ${whenTime.format(from)} to ${from.toDateString() === until.toDateString() ? clock.format(until) : whenTime.format(until)}`;
    }
  }
  for (const name of ['start', 'end']) form[name].addEventListener('input', () => {
    spanNote();
    preview();
  });

  for (const button of document.querySelectorAll('#quick button')) {
    button.addEventListener('click', () => {
      if (button.dataset.fromNow) {
        const now = new Date();
        now.setSeconds(0, 0);
        const length = form.start.value && form.end.value ? fromLocal(form.end.value) - fromLocal(form.start.value) : 3 * 3600000;
        form.start.value = local(now);
        form.end.value = local(new Date(now.getTime() + Math.max(length, 3600000)));
      } else {
        const from = form.start.value ? fromLocal(form.start.value) : new Date();
        let until;
        if (button.dataset.midnight) {
          until = new Date(from);
          until.setHours(23, 59, 0, 0);
        } else {
          until = new Date(from.getTime() + Number(button.dataset.hours) * 3600000);
        }
        form.end.value = local(until);
      }
      spanNote();
      suggestTitle();
      preview();
    });
  }

  /* ---------- the preview: the card the event's page shows ---------- */

  function authorName() {
    return form.author_pick.value || form.author.value.trim();
  }

  function card(w, options) {
    const opts = options || {};
    const info = levelInfo(w.level);
    const article = el('article', `fc-warning is-${w.level}${w.active ? ' is-active' : ''}`);
    article.style.setProperty('--c', info.color);
    const head = el('div', 'fc-head');
    head.append(light(w.level), el('span', 'fc-level', `${info.label}: ${kindLabel(w.kind)}`));
    head.append(el('span', 'fc-from', `${w.author || 'you'}, furcaster`));
    article.append(head);
    article.append(el('p', 'fc-title', w.title || (opts.preview ? 'Your headline' : '')));
    if (w.text) article.append(el('p', 'fc-text', w.text));
    if (w.start && w.end) {
      const from = new Date(w.start);
      const until = new Date(w.end);
      if (!Number.isNaN(from.getTime()) && !Number.isNaN(until.getTime())) {
        article.append(el('p', 'fc-when', `${w.active ? 'Now:' : 'Expected:'} ${whenTime.format(from)} to ${from.toDateString() === until.toDateString() ? clock.format(until) : whenTime.format(until)}`));
      }
    }
    return article;
  }

  /** A headline from the kind and the time, until the furcaster writes one. */
  function suggestTitle() {
    if (!titleAuto || !form.start.value) return;
    const from = fromLocal(form.start.value);
    const soon = from.getTime() <= Date.now() + 10 * 60000;
    const words = kind === 'other' && level === 'green' ? 'All clear' : kindLabel(kind);
    form.title.value = soon ? `${words} at the venue now` : `${words} at the venue from ${clock.format(from)}`;
    $('title-count').textContent = String(form.title.value.length);
  }

  function setDuration(hours) {
    const now = new Date();
    now.setSeconds(0, 0);
    form.start.value = local(now);
    form.end.value = local(new Date(now.getTime() + hours * 3600000));
    spanNote();
  }

  function renderTemplates() {
    const host = $('templates');
    host.hidden = false;
    if (host.hidden) return;
    host.innerHTML = '';
    host.append(el('p', 'desk-tpls-k', 'One tap, then Post'));
    const row = el('div', 'desk-tpl-row');
    for (const t of TEMPLATES) row.append(templateButton(t, row));
    host.append(row);
  }

  function templateButton(t, row) {
    {
      const info = levelInfo(t.level);
      const button = el('button', `desk-tpl is-${t.level}`);
      button.type = 'button';
      button.style.setProperty('--c', info.color);
      button.append(kindIcon(t.kind));
      const words = el('span', 'desk-tpl-words');
      words.append(el('b', null, t.title), el('small', null, `${info.label}, ${t.hours} h`));
      button.append(words);
      button.addEventListener('click', () => {
        level = t.level;
        kind = t.kind;
        renderLights();
        renderKinds();
        form.title.value = t.title;
        titleAuto = false;
        $('title-count').textContent = String(t.title.length);
        form.text.value = t.text;
        setDuration(t.hours);
        preview();
        $('post-button').focus();
        for (const b of document.querySelectorAll('.desk-tpl')) b.classList.toggle('on', b === button);
      });
      return button;
    }
  }

  /** Quick: the preview, Post and the posted list in a column beside the form. */
  function quickLayout() {
    const main = $('app-view');
    main.classList.toggle('is-quick', QUICK);
    if (!QUICK || main.querySelector('.desk-side')) return;
    const side = el('aside', 'desk-side');
    side.append(
      $('desk-now'),
      document.querySelector('.desk-preview'),
      $('post-message'),
      document.querySelector('.desk-submit'),
      document.querySelector('.desk-posted')
    );
    main.append(side);
    // Exact times behind a toggle when the chips come first.
    {
      const exact = $('times-exact');
      const toggle = $('times-toggle');
      exact.classList.add('is-folded');
      toggle.hidden = false;
      toggle.addEventListener('click', () => {
        const open = exact.classList.toggle('is-folded') === false;
        toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        toggle.textContent = open ? 'Hide exact times' : 'Set exact times';
      });
      document.getElementById('quick').classList.add('is-primary');
    }
    $('more-kinds').addEventListener('click', () => {
      kindsOpen = !kindsOpen;
      renderKinds();
    });
    // Ctrl/Cmd + Enter posts from anywhere in the form.
    form.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        if (form.requestSubmit) form.requestSubmit();
        else $('post-button').click();
      }
    });
  }

  /* ---------- Right now at the event (2026-11-24) ----------
     The score now and in each of the next three hours, each with how much
     it moves from now, and any official warning in force there. From the
     event page's own summary, for a full suit. */
  let nowTimer = null;
  let nowFor = '';
  async function loadNow() {
    const host = $('desk-now');
    const slug = form.event.value;
    clearTimeout(nowTimer);
    nowTimer = setTimeout(loadNow, 10 * 60000);
    if (!slug) {
      host.hidden = true;
      return;
    }
    nowFor = slug;
    let data;
    try {
      const response = await fetch(`/api/summary?event=${encodeURIComponent(slug)}&lang=en`, { cache: 'no-store' });
      if (!response.ok) throw new Error(`server ${response.status}`);
      data = await response.json();
    } catch (problem) {
      host.hidden = false;
      host.innerHTML = '';
      host.append(el('p', 'note', `The weather there is not available right now (${problem.message}).`));
      return;
    }
    if (slug !== nowFor) return; // another event was picked meanwhile
    renderNow(host, data);
  }

  function nowBlock(name, score, label, color, delta) {
    const block = el('div', 'now-block');
    block.style.setProperty('--c', color || '#8892a0');
    block.append(el('small', null, name), el('b', null, typeof score === 'number' ? score.toFixed(1) : '–'));
    const foot = el('span', 'now-foot');
    if (typeof delta === 'number') {
      const d = Math.round(delta * 10) / 10;
      foot.textContent = d > 0 ? `▲ ${d.toFixed(1)}` : d < 0 ? `▼ ${Math.abs(d).toFixed(1)}` : '±0';
      foot.classList.add(d > 0 ? 'is-up' : d < 0 ? 'is-down' : 'is-flat');
    } else {
      foot.textContent = label || '';
    }
    block.append(foot);
    block.title = label || '';
    return block;
  }

  function renderNow(host, data) {
    host.hidden = false;
    host.innerHTML = '';
    const city = (events.find((e) => e.slug === form.event.value) || {}).city || 'the venue';
    const current = data.current || {};
    const fsi = data.fsi || {};
    const head = el('div', 'now-head');
    head.append(el('p', 'side-k', `Right now in ${city}`));
    const bits = [];
    if (typeof current.temperature === 'number') bits.push(`${Math.round(current.temperature)} °C`);
    if (current.weather && current.weather.text) bits.push(current.weather.text);
    if (typeof current.wind_gust_kmh === 'number') bits.push(`gusts ${Math.round(current.wind_gust_kmh)} km/h`);
    head.append(el('span', 'now-sky', bits.join(', ')));
    host.append(head);
    // The hours after this one.
    const hourNow = new Date();
    hourNow.setMinutes(0, 0, 0);
    const next = (data.fsi_series || []).filter((h) => new Date(h.time).getTime() > hourNow.getTime()).slice(0, 3);
    const row = el('div', 'now-row');
    row.append(nowBlock('Now', fsi.score, fsi.label, fsi.color, null));
    for (const h of next) {
      row.append(nowBlock(clock.format(new Date(h.time)), h.score, h.label, h.color,
        typeof fsi.score === 'number' && typeof h.score === 'number' ? h.score - fsi.score : null));
    }
    host.append(row);
    host.append(el('p', 'now-note', 'FSI for a full suit. Arrows: change from now.'));
    // Official warnings in force there.
    const official = (data.warnings || []).filter((w) => w && (w.event_en || w.event || w.headline));
    if (official.length) {
      const list = el('div', 'now-official');
      for (const w of official.slice(0, 3)) {
        const line = el('p', 'now-warn');
        const badge = el('span', 'now-warn-badge', w.severity || 'warning');
        badge.style.setProperty('--c', w.color || '#fb8c00');
        line.append(badge, document.createTextNode(` ${w.event_en || w.event || w.headline}`));
        list.append(line);
      }
      if (official.length > 3) list.append(el('p', 'now-note', `+${official.length - 3} more official warnings`));
      host.append(list);
    }
  }

  /* ---------- Your recent ones (2026-11-24) ----------
     Beside the templates, the last warnings posted from this desk: one tap
     fills the form with them again, starting now for as long as they ran. */
  function renderRecent(warnings) {
    const host = $('templates');
    let box = host.querySelector('.desk-recent');
    if (box) box.remove();
    const seen = {};
    const recent = (warnings || [])
      .slice()
      .sort((a, b) => String(b.start).localeCompare(String(a.start)))
      .filter((w) => {
        const key = `${w.level}|${w.kind}|${w.title}`;
        if (seen[key]) return false;
        seen[key] = true;
        return true;
      })
      .slice(0, 4);
    if (!recent.length) return;
    box = el('div', 'desk-recent');
    box.append(el('p', 'desk-tpls-k', 'Your recent ones'));
    const row = el('div', 'desk-tpl-row');
    for (const w of recent) {
      const hours = Math.max(1, Math.min(96, Math.round((new Date(w.end) - new Date(w.start)) / 3600000)));
      const t = { level: w.level, kind: w.kind, hours, title: w.title, text: w.text || '' };
      row.append(templateButton(t, row));
    }
    box.append(row);
    host.append(box);
  }

  function preview() {
    const host = $('preview');
    host.innerHTML = '';
    const start = form.start.value ? fromLocal(form.start.value) : null;
    host.append(card({
      level,
      kind,
      title: form.title.value.trim(),
      text: form.text.value.trim(),
      start: start ? start.toISOString() : '',
      end: form.end.value ? fromLocal(form.end.value).toISOString() : '',
      author: authorName(),
      active: Boolean(start && start.getTime() <= Date.now()),
    }, { preview: true }));
  }
  form.title.addEventListener('input', () => {
    titleAuto = !form.title.value.trim();
    $('title-count').textContent = String(form.title.value.length);
    preview();
  });
  form.text.addEventListener('input', preview);
  form.author.addEventListener('input', preview);

  /* ---------- posting ---------- */

  function clearForm() {
    editing = null;
    form.title.value = '';
    form.text.value = '';
    $('title-count').textContent = '0';
    form.notify.checked = true;
    titleAuto = true;
    level = 'yellow';
    kind = 'thunderstorm';
    renderLights();
    renderKinds();
    resetTimes();
    suggestTitle();
    for (const b of document.querySelectorAll('.desk-tpl.on')) b.classList.remove('on');
    $('post-title').textContent = 'Warn the con';
    $('post-button').textContent = 'Post it';
    $('post-cancel').hidden = true;
    preview();
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = $('post-message');
    const author = authorName();
    if (!form.event.value) {
      say(message, 'There is no event to warn about: the admin adds them.', 'error');
      return;
    }
    if (!author) {
      say(message, 'Say who you are: pick your name or type it.', 'error');
      form.author.focus();
      return;
    }
    if (!form.title.value.trim()) {
      say(message, 'Give it a headline.', 'error');
      form.title.focus();
      return;
    }
    remember(NAME_KEY, author);
    const body = {
      event: form.event.value,
      kind,
      level,
      title: form.title.value.trim(),
      text: form.text.value.trim(),
      start: fromLocal(form.start.value).toISOString(),
      end: fromLocal(form.end.value).toISOString(),
      author,
      notify: Boolean(session.can_notify && form.notify.checked),
    };
    $('post-button').disabled = true;
    try {
      if (editing) await api(`/warnings/${encodeURIComponent(editing)}`, { method: 'PUT', body });
      else await api('/warnings', { method: 'POST', body });
      const sent = body.notify ? ' Apps and feed readers get it at their next look.' : '';
      say(message, (editing ? 'Changed. The pages show the new version.' : 'Posted. It is on the pages now.') + sent, 'ok');
      clearForm();
      loadWarnings();
    } catch (problem) {
      say(message, `Not posted: ${problem.message}`, 'error');
    } finally {
      $('post-button').disabled = false;
    }
  });

  $('post-cancel').addEventListener('click', () => {
    clearForm();
    say($('post-message'), '');
  });

  function edit(w) {
    editing = w.id;
    form.event.value = w.event;
    eventChanged();
    kind = w.kind;
    level = w.level;
    renderLights();
    renderKinds();
    form.title.value = w.title;
    titleAuto = false;
    $('title-count').textContent = String(w.title.length);
    form.text.value = w.text || '';
    form.notify.checked = Boolean(w.notify);
    form.start.value = local(new Date(w.start));
    form.end.value = local(new Date(w.end));
    if ((session.names || []).indexOf(w.author) !== -1) form.author_pick.value = w.author;
    else {
      form.author_pick.value = '';
      form.author.value = w.author;
    }
    $('author-other').hidden = form.author_pick.value !== '';
    $('post-title').textContent = 'Change the warning';
    $('post-button').textContent = 'Save the change';
    $('post-cancel').hidden = false;
    say($('post-message'), '');
    spanNote();
    preview();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ------------------------------------------------------------ posted */

  async function loadWarnings() {
    const list = $('warning-rows');
    try {
      const data = await api('/warnings');
      renderRecent(data.warnings);
      list.innerHTML = '';
      const now = Date.now();
      const names = {};
      for (const e of events) names[e.slug] = e.name;
      const rank = (w) => (new Date(w.end).getTime() <= now ? 2 : new Date(w.start).getTime() <= now ? 0 : 1);
      const sorted = data.warnings.slice().sort((a, b) => rank(a) - rank(b) || String(a.start).localeCompare(String(b.start)));
      $('posted-count').textContent = String(sorted.length);
      if (!sorted.length) list.append(el('p', 'note', 'Nothing posted yet. What you post shows here, and you can change or end it.'));
      for (const w of sorted) {
        const ended = new Date(w.end).getTime() <= now;
        const started = new Date(w.start).getTime() <= now;
        const item = el('div', `post-card${ended ? ' is-over' : ''}`);
        const state = el('div', 'post-state');
        state.append(el('span', `tag ${ended ? 'is-past' : started ? 'is-live' : 'is-quiet'}`, ended ? 'Over' : started ? 'On now' : 'Coming'));
        state.append(el('span', 'post-event', names[w.event] || w.event));
        item.append(state);
        item.append(card(Object.assign({}, w, { active: started && !ended })));
        const actions = el('div', 'post-actions');
        if (!ended) {
          const change = el('button', 'press is-small', 'Change');
          change.type = 'button';
          change.addEventListener('click', () => edit(w));
          const stop = el('button', 'press is-small', 'It is over');
          stop.type = 'button';
          stop.title = 'Ends it now: it leaves the pages';
          stop.addEventListener('click', async () => {
            await api(`/warnings/${encodeURIComponent(w.id)}/end`, { method: 'POST' });
            loadWarnings();
          });
          // One more hour, without opening the form (2026-11-23).
          const longer = el('button', 'press is-small', '+1 h');
          longer.type = 'button';
          longer.title = 'It lasts an hour longer';
          longer.addEventListener('click', async () => {
            const body = {
              event: w.event, kind: w.kind, level: w.level, title: w.title, text: w.text || '',
              start: w.start, end: new Date(new Date(w.end).getTime() + 3600000).toISOString(), author: w.author,
            };
            longer.disabled = true;
            try {
              await api(`/warnings/${encodeURIComponent(w.id)}`, { method: 'PUT', body });
            } catch (problem) {
              say($('post-message'), problem.message, 'error');
            }
            loadWarnings();
          });
          actions.append(longer, change, stop);
        }
        const remove = el('button', 'press is-small is-danger', 'Delete');
        remove.type = 'button';
        twice(remove, 'Tap again to delete', async () => {
          await api(`/warnings/${encodeURIComponent(w.id)}`, { method: 'DELETE' });
          if (editing === w.id) clearForm();
          loadWarnings();
        });
        actions.append(remove);
        item.append(actions);
        list.append(item);
      }
    } catch (problem) {
      list.innerHTML = '';
      list.append(el('p', 'note', problem.message));
    }
  }

  /* ------------------------------------------------------------ start */

  async function start() {
    $('login-view').hidden = true;
    $('app-view').hidden = false;
    $('logout').hidden = false;
    $('notify-step').hidden = !session.can_notify;
    try {
      const data = await api('/events');
      events = data.events;
    } catch (problem) {
      say($('post-message'), problem.message, 'error');
      return;
    }
    fillEvents();
    fillNames();
    quickLayout();
    renderTemplates();
    renderLights();
    renderKinds();
    resetTimes();
    suggestTitle();
    preview();
    loadWarnings();
    loadModels();
    if (window.FW_DESKMAPS) window.FW_DESKMAPS.load();
  }


  /* ------------------------------------------------------------ models (2026-11-24) */

  const STATUS_CLASS = { ok: 'is-ok', idle: 'is-idle', unknown: 'is-idle', late: 'is-late', stale: 'is-bad', failing: 'is-bad' };
  const STATUS_WORD = { ok: 'on time', idle: 'on stand-by', unknown: 'no run times', late: 'run late', stale: 'stopped', failing: 'failing' };
  const TROUBLE = ['late', 'stale', 'failing'];
  let models = null;
  let pending = { lead: '', prob: '' }; // what the furcaster tapped, not sent yet

  function modelName(id) {
    for (const m of (models && models.models) || []) if (m.id === id) return m.name;
    return id;
  }
  function shortName(id) {
    const m = ((models && models.models) || []).find((x) => x.id === id);
    return m && window.FW_MAPPICK ? FW_MAPPICK.shortName(m) : modelName(id);
  }
  const linkId = (item) => (typeof item === 'string' ? item : item.model);

  function chainWords(sources) {
    const lead = (sources.forecast || []).map((l) => `${shortName(linkId(l))}${l.until_h ? ` (to +${l.until_h} h)` : ''}`).join(', then ');
    const prob = (sources.probability || []).map((l) => shortName(linkId(l))).join(', then ');
    return lead ? `Now: ${lead}.${prob ? ` Rain chance from ${prob}.` : ''}` : 'No chain set.';
  }

  function firstOf(list) {
    return (list || []).map(linkId)[0] || '';
  }

  /* One pill per model: short name, grid, a dot for its health. */
  function switchPills(host, list, chosen, now, onPick) {
    host.innerHTML = '';
    for (const m of list) {
      const button = el('button', 'mp-pill dsw-pill');
      button.type = 'button';
      button.title = `${m.name}: ${STATUS_WORD[m.status] || m.status}${m.coverage === 'part' ? ', part of the area' : ''}`;
      button.append(el('span', `dsw-dot ${STATUS_CLASS[m.status] || ''}`), el('span', null, FW_MAPPICK.shortName(m)));
      if (m.grid_km) button.append(el('small', 'mp-km', `${m.grid_km} km`));
      if (m.id === now) button.append(el('small', 'dsw-now', 'now'));
      button.classList.toggle('active', m.id === chosen);
      button.setAttribute('aria-pressed', String(m.id === chosen));
      button.addEventListener('click', () => onPick(m.id));
      host.append(button);
    }
  }

  function renderSwitch() {
    const current = models.sources || {};
    const nowLead = firstOf(current.forecast);
    const nowProb = firstOf(current.probability);
    const usable = models.models.filter((m) => m.coverage !== 'none');
    const byGrid = (a, b) => (a.grid_km || 99) - (b.grid_km || 99);
    switchPills($('switch-lead'), usable.filter((m) => !m.ensemble).sort(byGrid), pending.lead, nowLead, (id) => {
      pending.lead = id;
      renderSwitch();
    });
    const ens = usable.filter((m) => m.ensemble).sort(byGrid);
    $('switch-prob').closest('.dsw-row').hidden = !ens.length;
    switchPills($('switch-prob'), ens, pending.prob, nowProb, (id) => {
      pending.prob = id;
      renderSwitch();
    });
    const changes = [];
    if (pending.lead && pending.lead !== nowLead) changes.push(`Lead: ${shortName(pending.lead)} instead of ${shortName(nowLead)}.`);
    if (pending.prob && pending.prob !== nowProb) changes.push(`Rain chance: ${shortName(pending.prob)} instead of ${shortName(nowProb)}.`);
    $('switch-confirm').hidden = !changes.length;
    $('switch-what').textContent = changes.length
      ? `${changes.join(' ')} For every event without a chain of its own, at once; the admin can put it back.`
      : '';
  }

  async function loadModels() {
    const box = $('desk-models');
    try {
      models = await api('/models');
    } catch (problem) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const tag = $('models-status');
    tag.textContent = STATUS_WORD[models.status] || models.status;
    tag.className = `tag ${STATUS_CLASS[models.status] || ''}`;
    if (!models.set_up) {
      $('models-chain').textContent = 'Your admin has not chosen the models for this instance yet.';
      $('models-list').innerHTML = '';
      $('models-switch').hidden = true;
      return;
    }
    $('models-chain').textContent = chainWords(models.sources || {});

    // Health: folded, the summary says whether anything needs a look.
    const list = $('models-list');
    list.innerHTML = '';
    const trouble = models.models.filter((m) => TROUBLE.indexOf(m.status) >= 0);
    const sorted = trouble.concat(models.models.filter((m) => TROUBLE.indexOf(m.status) < 0));
    for (const m of sorted) {
      const li = el('li');
      li.append(el('span', `dot ${STATUS_CLASS[m.status] || ''}`));
      const text = el('span');
      text.append(el('b', null, FW_MAPPICK.shortName(m)));
      const bits = [STATUS_WORD[m.status] || m.status];
      if (m.run) bits.push(`run ${new Date(m.run).toISOString().slice(11, 13)} UTC`);
      if (m.coverage !== 'full') bits.push(m.coverage === 'none' ? 'outside the area' : 'part of the area');
      if (m.status_why && TROUBLE.indexOf(m.status) >= 0) bits.push(m.status_why);
      text.append(el('small', null, bits.join(', ')));
      li.append(text);
      list.append(li);
    }
    const health = $('models-health-sum');
    health.textContent = trouble.length
      ? `Model health: ${trouble.length} of ${models.models.length} need a look (${trouble.map((m) => FW_MAPPICK.shortName(m)).join(', ')})`
      : `Model health: no problems (${models.models.length} models)`;
    health.parentNode.classList.toggle('is-trouble', trouble.length > 0);
    if (trouble.length) health.parentNode.open = true;

    const hist = $('models-history');
    hist.innerHTML = '';
    for (const h of models.history || []) {
      const li = el('li');
      li.append(el('b', null, new Date(h.at).toLocaleString('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' })), ` ${h.by}: ${h.chain}`);
      if (h.note) li.append(el('small', null, ` (${h.note})`));
      hist.append(li);
    }
    if (!(models.history || []).length) hist.append(el('li', null, 'None yet.'));
    $('models-switch').hidden = !models.may_switch;
    if (!models.may_switch) {
      $('models-chain').textContent += ' Your admin has not let furcasters switch models.';
      return;
    }
    pending = { lead: firstOf((models.sources || {}).forecast), prob: firstOf((models.sources || {}).probability) };
    renderSwitch();
  }

  function moveFirst(list, id, asLink) {
    const rest = (list || []).filter((item) => linkId(item) !== id);
    const old = (list || []).filter((item) => linkId(item) === id)[0];
    return [old || (asLink ? { model: id } : id)].concat(rest);
  }

  $('switch-undo').addEventListener('click', () => {
    if (!models) return;
    pending = { lead: firstOf((models.sources || {}).forecast), prob: firstOf((models.sources || {}).probability) };
    $('switch-note').value = '';
    renderSwitch();
  });

  $('switch-go').addEventListener('click', async () => {
    const message = $('switch-message');
    if (!models) return;
    const current = JSON.parse(JSON.stringify(models.sources || {}));
    const leadId = pending.lead || firstOf(current.forecast);
    const probId = pending.prob;
    const next = Object.assign({}, current, { forecast: moveFirst(current.forecast, leadId, true) });
    // A lead model's own "until" would hand over too early once it leads.
    next.forecast = next.forecast.map((l, i) => (i === 0 && typeof l !== 'string' ? { model: l.model } : l));
    if (probId) next.probability = moveFirst(current.probability, probId, true);
    const name = authorName();
    if (!name) {
      say(message, 'Choose your name in step 1 first.', 'error');
      return;
    }
    try {
      await api('/models', { method: 'PUT', body: { sources: next, author: name, note: $('switch-note').value.trim() } });
      $('switch-note').value = '';
      say(message, 'Switched. The event pages show it with their next load.', 'ok');
      loadModels();
    } catch (problem) {
      say(message, problem.message, 'error');
    }
  });

  (async function boot() {
    try {
      session = await api('/session');
    } catch (problem) {
      showLogin({ password_set: true });
      say($('login-error'), problem.message, 'error');
      return;
    }
    if (session.role === 'furcaster') start();
    else showLogin(session);
  })();
})();
