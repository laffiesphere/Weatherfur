/* The furcaster desk (/furcaster), the part every other part needs.

   The desk is split by what it does (2026-12-13, clean round):
     desk-core.js     this file: talking to the server, the login, the event
                      (left column), who is writing (top bar), and a small message board the
                      parts use to tell each other what happened
     desk-weather.js  the weather at the event now and the next hours
     desk-write.js    writing a warning: templates, light, kind, words, time
     desk-live.js     what is posted: +1 h, edit, end, delete
     desk-second.js   the second factor for advisories: asking for the code
     desk-models.js   which forecast models lead, and switching them
     desk-panes.js    one part at a time on a narrow screen
     deskmaps.js      the model maps
     desk-clock.js    one time for all of them, in every tab and window

   Reads and writes /furcaster/api (app/desk/furcasters.py) with the session
   cookie the login sets; every write carries X-FW-Request: 1 (app/auth.py).
   English only for now. ES2018. */
window.FW_DESK = (function () {
  'use strict';

  const $ = (id) => document.getElementById(id);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /* ---------- the message board ----------
     A part says what happened (emit), the others that care listen (on):
       'start'     logged in, the events are in
       'event'     another event was picked (the event, or null)
       'warnings'  the posted list was loaded (the list)
       'changed'   a warning was posted, changed, ended or deleted
       'pane'      a part came into view on a narrow screen (its name) */
  const listeners = {};
  /* A map in its own browser tab or window (deskmaps.js) is this same page with
     ?map=...: only the parts that say so (`solo`) listen there, so it
     does not fetch the weather and the posted list as well. */
  const SOLO = new URLSearchParams(location.search).has('map');
  function on(name, run, solo) {
    if (SOLO && !solo) return;
    (listeners[name] = listeners[name] || []).push(run);
  }
  function emit(name, data) {
    for (const run of listeners[name] || []) {
      try {
        run(data);
      } catch (error) {
        // One part failing must not take the desk down with it.
        console.error(`desk: ${name}`, error);
      }
    }
  }

  /* ---------- the server ---------- */

  function detail(data, status) {
    if (data && typeof data.detail === 'string') return data.detail;
    if (data && Array.isArray(data.detail)) return data.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join('; ');
    return `The server answered ${status}`;
  }

  /** GET or write /furcaster/api<path>; a 401 shows the login again. A change
      that needs a second factor asks for it, then goes on (desk-second.js). */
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
      const needs = response.headers.get('X-FW-Second');
      if ((needs === 'code' || needs === 'setup') && !opts.asked && window.FW_DESK.second && !/^\/second/.test(path)) {
        if (await window.FW_DESK.second(needs)) return api(path, Object.assign({}, opts, { asked: true }));
      }
      if (response.status === 401 && path !== '/login') showLogin(state.session);
      throw error;
    }
    return data;
  }

  /* ---------- small helpers ---------- */

  /** A message line: text and kind ('ok', 'error'), or nothing to hide it. */
  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `dk-message${kind ? ` is-${kind}` : ''}`;
  }

  /** localStorage that never throws (a private window has none). */
  function remember(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (error) {
      /* a private window */
    }
    return null;
  }

  /** An action that asks twice: the first tap arms it for four seconds. */
  function twice(button, armedText, run) {
    const plain = button.textContent;
    let armed = 0;
    const disarm = () => {
      armed = 0;
      button.textContent = plain;
      button.classList.remove('is-armed');
    };
    button.addEventListener('click', async () => {
      if (!armed) {
        button.textContent = armedText;
        button.classList.add('is-armed');
        armed = setTimeout(disarm, 4000);
        return;
      }
      clearTimeout(armed);
      disarm();
      await run();
    });
  }

  /* The times of the event picked, on its venue's clock (desk-zone.js). */
  const zone = () => (currentEvent() || {}).timezone || '';
  const { clock, whenTime, formatter, local, fromLocal, away } = window.FW_DESKZONE(zone);

  /* ---------- what the desk knows ---------- */

  const NAME_KEY = 'fw.furcaster.name';
  const EVENT_KEY = 'fw.furcaster.event';
  const state = {
    session: { names: [], kinds: [], levels: {}, profiles: [] },
    events: [],
  };

  /** The traffic light's colour, label and hint for 'green', 'yellow', 'red'. */
  const levelInfo = (name) => (state.session.levels || {})[name] || { color: '#f2b705', label: name, hint: '' };

  function kindLabel(id) {
    for (const group of state.session.kinds || []) {
      for (const k of group.kinds) if (k.id === id) return k.label;
    }
    return id;
  }

  const isOn = (e, now) => new Date(e.start).getTime() <= now && new Date(e.end).getTime() > now;
  const currentEvent = () => state.events.find((e) => e.slug === $('dk-event').value) || null;
  const zoneOf = (slug) => (state.events.find((e) => e.slug === slug) || {}).timezone || '';
  const eventName = (slug) => (state.events.find((e) => e.slug === slug) || {}).name || slug;

  /** A Discord login has its own name, the server signs with no other
      (app/desk/furcasters.py signature). */
  const ownName = () => (state.session.via === 'discord' ? state.session.name : '');

  /** Who is writing: the login's name, else the one picked or typed in. */
  function authorName() {
    return ownName() || $('dk-author-pick').value || $('dk-author').value.trim();
  }

  /** A warning as the pages show it (warncard.js), with its writer's picture. */
  function card(w, options) {
    const opts = options || {};
    const face = (state.session.profiles || []).find((p) => p.name === w.author) || {};
    return FW_WARN.card(Object.assign({}, w, {
      color: levelInfo(w.level).color,
      title: w.title || (opts.preview ? 'Your headline' : ''),
      author: w.author || 'you',
      author_icon: face.icon,
    }), { lang: 'en', keep: true, plain: true, zone: w.event ? zoneOf(w.event) : zone() });
  }

  /* ---------- which event (left column), who is writing (top bar) ---------- */

  function fillEvents() {
    const select = $('dk-event');
    const was = select.value || remember(EVENT_KEY);
    select.innerHTML = '';
    const now = Date.now();
    for (const e of state.events) {
      select.append(new Option(`${e.name}${isOn(e, now) ? ', on now' : ''}${e.sample ? ' (sample)' : ''}`, e.slug));
    }
    // The one picked last time, else the one on now, else the next.
    const current = state.events.find((e) => isOn(e, now) && !e.sample);
    const known = state.events.some((e) => e.slug === was);
    select.value = known ? was : current ? current.slug : state.events.length ? state.events[0].slug : '';
  }

  function eventChanged() {
    const chosen = currentEvent();
    const link = $('dk-event-link');
    link.hidden = !chosen;
    if (chosen) {
      link.href = chosen.page || `/e/${chosen.slug}`;
      link.title = `${chosen.name}: its public page`;
      $('dk-event').title = chosen.name; // a long one is cut short in the column
      remember(EVENT_KEY, chosen.slug);
    }
    emit('event', chosen);
  }

  /** Pick an event from a part (editing a warning of another event). */
  function setEvent(slug) {
    if ($('dk-event').value === slug) return;
    $('dk-event').value = slug;
    eventChanged();
  }

  function fillNames() {
    // The chip is a choice for a password, a way to the profile for a login.
    const own = Boolean(ownName());
    const chip = own ? $('dk-me-own') : $('dk-author-pick').parentNode;
    chip.prepend($('dk-me-face'), $('dk-me-name'));
    $('dk-me-own').hidden = !own;
    $('dk-author-pick').parentNode.hidden = own;
    if (own) {
      drawMe();
      return;
    }
    const pick = $('dk-author-pick');
    pick.innerHTML = '';
    for (const name of state.session.names || []) pick.append(new Option(name, name));
    pick.append(new Option('Someone else...', ''));
    // The name last used here. Only the admin starts with the first of the
    // furcasters: the shared password says who it is.
    setAuthor(remember(NAME_KEY) || (state.session.via === 'admin' && (state.session.names || [])[0]) || '');
  }

  /** The chip in the top bar: the writer's photo, or their initial. */
  function drawMe() {
    const name = authorName();
    const known = (state.session.profiles || []).find((p) => p.name === name) || {};
    const face = $('dk-me-face');
    face.innerHTML = '';
    if (known.icon) {
      const img = el('img');
      img.src = known.icon;
      img.alt = '';
      face.append(img);
    } else {
      face.textContent = name ? name.charAt(0).toUpperCase() : '?';
    }
    $('dk-me-name').textContent = name || 'Who are you?';
  }

  /** Ask for a name that is not in the list. */
  function askName() {
    $('author-other').hidden = false;
    $('dk-author').focus();
  }

  let lastAuthor = '';
  /** Left without a name: the one before "Someone else..." is back. */
  function dropName() {
    setAuthor(lastAuthor);
    emit('author');
  }

  /** Set the writer, where there is a choice. */
  function setAuthor(name) {
    const pick = $('dk-author-pick');
    // A name that is typed joins the list, so the field can close again.
    if (name && !Array.from(pick.options).some((o) => o.value === name)) {
      pick.insertBefore(new Option(name, name), pick.lastElementChild);
    }
    pick.value = name || '';
    // Nobody yet: nothing is picked, so that "Someone else..." can be.
    if (!name) pick.selectedIndex = -1;
    $('dk-author').value = '';
    $('author-other').hidden = true;
    lastAuthor = name || '';
    drawMe();
  }

  /* ---------- the login ---------- */

  function showLogin(info) {
    $('app-view').hidden = true;
    $('logout').hidden = true;
    $('dk-me').hidden = true;
    $('cards-link').hidden = true;
    $('login-view').hidden = false;
    document.body.classList.remove('is-in');
    // Discord (app/discord.py): the Furcaster role logs in without the password.
    const discord = Boolean(info && info.discord);
    const noPassword = info && info.password_set === false;
    const closed = noPassword && !discord;
    $('login-discord').hidden = !discord;
    $('login-or').hidden = noPassword;
    $('login-form').hidden = noPassword && discord;
    $('login-lead').hidden = !closed;
    $('login-lead').textContent = 'The desk is closed: the admin has not set a password yet.';
    // One main button: Discord where there is one.
    $('login-button').classList.toggle('is-primary', !discord);
    $('login-button').disabled = closed;
    if (!closed && !discord) $('login-password').focus();
  }

  async function start() {
    // What this login may change (app/desk/permissions.py). A role for the cards
    // alone has nothing to do at the desk.
    const can = state.session.can || [];
    const cards = can.some((key) => /^card/.test(key));
    if (cards && can.every((key) => /^card/.test(key))) {
      location.replace('/furcaster/cards');
      return;
    }
    $('cards-link').hidden = !cards;
    $('login-view').hidden = true;
    $('app-view').hidden = false;
    $('logout').hidden = false;
    $('dk-me').hidden = false;
    document.body.classList.add('is-in');
    try {
      state.events = (await api('/events')).events;
    } catch (problem) {
      say($('post-message'), problem.message, 'error');
      return;
    }
    fillEvents();
    fillNames();
    emit('start', state.session);
    eventChanged();
  }

  function wire() {
    $('login-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const loginForm = event.currentTarget;
      say($('login-error'), '');
      try {
        await api('/login', { method: 'POST', body: { password: loginForm.password.value } });
        loginForm.reset();
        history.replaceState(null, '', SOLO ? location.href : '/furcaster');
        state.session = await api('/session');
        start();
      } catch (problem) {
        say($('login-error'), problem.message, 'error');
      }
    });
    $('logout').addEventListener('click', async () => {
      try {
        await api('/logout', { method: 'POST' });
      } finally {
        history.replaceState(null, '', '/furcaster?out');
        showLogin(state.session);
      }
    });
    $('dk-event').addEventListener('change', eventChanged);
    // A map in its own tab or window follows the event picked at the desk.
    if (SOLO) {
      window.addEventListener('storage', (change) => {
        if (change.key === EVENT_KEY && state.events.some((e) => e.slug === change.newValue)) setEvent(change.newValue);
      });
    }
    $('dk-author-pick').addEventListener('change', () => {
      const name = $('dk-author-pick').value;
      if (name) setAuthor(name);
      else {
        drawMe();
        askName();
      }
      emit('author');
    });
    $('dk-author').addEventListener('input', () => {
      drawMe();
      emit('author');
    });
    // The name is in: Enter or a click elsewhere takes it and closes the field.
    $('dk-author').addEventListener('change', () => {
      const typed = $('dk-author').value.trim();
      if (!typed) return;
      setAuthor(typed);
      emit('author');
    });
    $('dk-author').addEventListener('blur', () => {
      if (!$('author-other').hidden && !$('dk-author').value.trim()) dropName();
    });
    $('dk-author').addEventListener('keydown', (event) => {
      if (event.key !== 'Escape') return;
      dropName();
      $('dk-author-pick').focus();
    });
  }

  /** Logged in to the admin in this browser: the desk opens without a second
   *  login (app/admin.py desk). Not right after "Log out" (?out), and not over
   *  a login that says who it is. */
  async function fromAdmin() {
    const now = state.session;
    if (!now.admin_near || (now.role === 'furcaster' && now.via !== 'password')) return;
    if (new URLSearchParams(location.search).has('out')) return;
    try {
      const response = await fetch('/admin/api/desk', { method: 'POST', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } });
      if (response.ok) state.session = await api('/session');
    } catch (error) {
      /* the login below still works */
    }
  }

  async function boot() {
    document.documentElement.classList.toggle('dk-solo', SOLO);
    wire();
    try {
      state.session = await api('/session');
      await fromAdmin();
    } catch (problem) {
      showLogin({ password_set: true });
      say($('login-error'), problem.message, 'error');
      return;
    }
    if (state.session.role === 'furcaster') start();
    else showLogin(state.session);
  }
  // The other parts load after this file and plug in first.
  document.addEventListener('DOMContentLoaded', boot);

  return {
    $, el, api, say, remember, twice, zone, formatter, local, fromLocal, away, whenTime, clock,
    SOLO, state, on, emit, levelInfo, kindLabel, currentEvent, eventName, setEvent, authorName, setAuthor, askName, card,
    rememberName: (name) => remember(NAME_KEY, name),
  };
})();
