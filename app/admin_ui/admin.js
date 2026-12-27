/* UNUSED since 2026-12-13 (clean round): admin.html now loads admin-core.js
   and one admin-*.js file per section, cut from this file (docs/ADMIN-AUDIT.md).
   Kept for reference, as the project keeps replaced files.

   The admin (phase 2, 2026-11-21; overhauled the same day): events, stations,
   health, furcasters; on a hub also the instances it lists (phase 3).

   Reads and writes /admin/api (app/admin.py). Every write carries the header
   X-FW-Request: 1, which app/auth.py requires: a page on another site cannot
   send it. English only for now. ES2018 (tests/test_frontend_syntax.py). */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const has = (object, key) => Object.prototype.hasOwnProperty.call(object, key);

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

  /* ------------------------------------------------------------ the API */

  function detail(data, status) {
    if (data && typeof data.detail === 'string') return data.detail;
    if (data && Array.isArray(data.detail)) {
      return data.detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ');
    }
    return `The server answered ${status}`;
  }

  async function api(path, options) {
    const opts = options || {};
    const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } };
    if (opts.raw !== undefined) {
      init.headers['Content-Type'] = opts.contentType || 'application/octet-stream';
      init.body = opts.raw;
    } else if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    const response = await fetch(`/admin/api${path}`, init);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const error = new Error(detail(data, response.status));
      error.status = response.status;
      if (response.status === 401) showLogin({ password_set: true });
      throw error;
    }
    return data;
  }

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `message${kind ? ` is-${kind}` : ''}`;
  }

  /* An action that asks twice: the first click arms it for four seconds. */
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

  const when = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
  const whenTime = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const number = new Intl.NumberFormat('en-GB');
  const kb = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} kB`);

  /* A calendar day ("2027-08-18") in words, never shifted by this browser's
     own time zone. */
  function dayParts(day) {
    const d = new Date(`${day}T12:00:00Z`);
    const part = (options) => new Intl.DateTimeFormat('en-GB', Object.assign({ timeZone: 'UTC' }, options)).format(d);
    return { weekday: part({ weekday: 'short' }), day: part({ day: 'numeric' }), month: part({ month: 'short' }), year: part({ year: 'numeric' }) };
  }

  /* "18 to 22 Aug 2027", "28 Feb to 2 Mar 2027", "Sat 21 Nov 2026". */
  function dayRange(first, last) {
    if (!first) return '';
    const a = dayParts(first);
    if (!last || last === first) return `${a.weekday} ${a.day} ${a.month} ${a.year}`;
    const b = dayParts(last);
    if (a.year !== b.year) return `${a.day} ${a.month} ${a.year} to ${b.day} ${b.month} ${b.year}`;
    if (a.month !== b.month) return `${a.day} ${a.month} to ${b.day} ${b.month} ${b.year}`;
    return `${a.day} to ${b.day} ${b.month} ${b.year}`;
  }

  function daysBetween(first, last) {
    return Math.round((Date.parse(`${last}T12:00:00Z`) - Date.parse(`${first}T12:00:00Z`)) / 86400000) + 1;
  }

  function slugify(text) {
    const swaps = { ä: 'ae', ö: 'oe', ü: 'ue', ß: 'ss', Ä: 'ae', Ö: 'oe', Ü: 'ue', æ: 'ae', ø: 'o', å: 'a', ł: 'l', Ł: 'l' };
    let out = String(text || '').replace(/[äöüßÄÖÜæøåłŁ]/g, (c) => swaps[c] || c);
    if (out.normalize) out = out.normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
    return out.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48).replace(/-+$/, '');
  }

  /* ------------------------------------------------------------ the instance */

  let site = { name: 'Weatherfur', public_url: '', home_event: null };

  function applySite(info) {
    if (!info) return;
    site = info;
  }

  const publicBase = () => (site.public_url || location.origin).replace(/\/+$/, '');

  /* ------------------------------------------------------------ logging in */

  let setupMode = false;

  function showLogin(session) {
    $('app-view').hidden = true;
    $('logout').hidden = true;
    $('login-view').hidden = false;
    const form = $('login-form');
    setupMode = !session.password_set && session.can_setup;
    $('login-again').hidden = !setupMode;
    form.again.required = setupMode;
    form.password.autocomplete = setupMode ? 'new-password' : 'current-password';
    $('login-title').textContent = setupMode ? 'Set up the admin' : 'Admin';
    $('login-button').textContent = setupMode ? 'Set it and log in' : 'Log in';
    if (!session.password_set && !session.can_setup) {
      $('login-lead').textContent = 'There is no admin password yet. Set one on the server: docker compose exec <service> python -m app.cli password admin';
      $('login-button').disabled = true;
    } else {
      $('login-lead').textContent = setupMode
        ? `No admin password yet. Choose one, at least ${session.min_length || 10} characters. It is kept as a hash in the data directory, never as it is.`
        : "Log in with this instance's admin password.";
      $('login-button').disabled = false;
    }
    form.password.focus();
  }

  $('login-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const error = $('login-error');
    say(error, '');
    if (setupMode && form.password.value !== form.again.value) {
      say(error, 'The two passwords differ.', 'error');
      return;
    }
    try {
      await api(setupMode ? '/setup' : '/login', { method: 'POST', body: { password: form.password.value } });
      form.reset();
      const session = await api('/session');
      applySite(session.site);
      showApp();
    } catch (problem) {
      say(error, problem.message, 'error');
    }
  });

  $('logout').addEventListener('click', async () => {
    try {
      await api('/logout', { method: 'POST' });
    } finally {
      showLogin({ password_set: true });
    }
  });

  /* ------------------------------------------------------------ tabs */

  const TABS = ['events', 'models', 'maps', 'stations', 'health', 'furcasters', 'feedback', 'hub'];
  // Area and models and Maps share one save (2026-11-29): moving between the
  // two loses nothing, and the save panel goes along.
  const SHARED_SAVE = ['models', 'maps'];
  let healthTimer = 0;

  function showTab(name) {
    for (const button of document.querySelectorAll('#tabs button')) {
      button.classList.toggle('active', button.dataset.tab === name);
    }
    for (const section of TABS) $(`tab-${section}`).hidden = section !== name;
    clearInterval(healthTimer);
    if (name === 'events') {
      if (!editorOpen()) loadEvents();
    }
    if (SHARED_SAVE.indexOf(name) !== -1) {
      $(`side-${name}`).append($('models-bar'));
      $('inst-look').hidden = name !== 'models';
      // Unsaved work there is kept while moving between the two.
      if (!modelsUnsaved()) { loadInstance(); loadMaps(); }
      else if (name === 'maps') renderMaps();
    }
    if (name === 'stations') loadStations();
    if (name === 'health') {
      loadHealth();
      loadHubLink(false);
      healthTimer = setInterval(loadHealth, 30000);
    }
    if (name === 'furcasters') loadFurcasters();
    if (name === 'feedback') loadFeedback();
    if (name === 'hub') loadHub();
    try {
      history.replaceState(null, '', name === 'events' ? '/admin' : `/admin#${name}`);
    } catch (error) {
      /* fine */
    }
  }
  /* Unsaved work on the tab being left: asked first (2026-11-29). */
  function unsavedOn(tab) {
    if (tab === 'events' && typeof isDirty === 'function' && isDirty()) return 'This event has changes that are not saved yet.';
    if (SHARED_SAVE.indexOf(tab) !== -1 && typeof modelsUnsaved === 'function' && modelsUnsaved()) return 'Area, models, event chains or maps have changes that are not saved yet.';
    return '';
  }
  for (const button of document.querySelectorAll('#tabs button')) {
    button.addEventListener('click', async () => {
      const active = document.querySelector('#tabs button.active');
      const leaving = active ? active.dataset.tab : '';
      if (leaving === button.dataset.tab) return;
      const between = SHARED_SAVE.indexOf(leaving) !== -1 && SHARED_SAVE.indexOf(button.dataset.tab) !== -1;
      const what = between ? '' : unsavedOn(leaving);
      if (what && !(await askLeave(what))) return;
      if (what && SHARED_SAVE.indexOf(leaving) !== -1) dropModelsWork();
      showTab(button.dataset.tab);
    });
  }

  function showApp() {
    $('login-view').hidden = true;
    $('app-view').hidden = false;
    $('logout').hidden = false;
    // The Hub tab only on a hub (hub.enabled): /hub answers 404 elsewhere.
    fetch('/admin/api/hub', { credentials: 'same-origin' }).then((r) => {
      $('hub-tab').hidden = !r.ok;
    }, () => {});
    const wanted = location.hash.replace('#', '');
    if (TABS.indexOf(wanted) !== -1) {
      showTab(wanted);
      return;
    }
    // A new instance starts with its area and models.
    api('/instance/health').then((h) => showTab(h.models && h.models.length ? 'events' : 'models'), () => showTab('events'));
  }

  /* ------------------------------------------------------------ events: the list */

  const state = {
    events: [],
    checked: {},
    basemap: null,
    storage: null,
    editing: null,
    isNew: false,
    models: null,
    modelsFor: '',
    near: null,
    nearFor: '',
    baseline: '',
  };

  /* Each event's own chain (2026-11-29): set under Area and models, saved
     with its save panel. pending: slug -> sources (null: the default). */
  const evForm = $('sec-models');
  const evc = { slug: '', want: '', pending: {}, started: {} };
  evForm.addEventListener('submit', (event) => event.preventDefault());

  /* A little (i) with its explanation on hover or focus (2026-11-29). */
  function info(text) {
    const box = el('span', 'info', 'i');
    box.tabIndex = 0;
    box.dataset.tip = text;
    box.setAttribute('role', 'note');
    box.setAttribute('aria-label', text);
    return box;
  }
  // Inside a label an (i) explains; it never ticks the box.
  document.addEventListener('click', (event) => {
    if (event.target && event.target.classList && event.target.classList.contains('info')) event.preventDefault();
  });

  const PHASES = {
    live: ['On now', 'is-live'],
    open: ['Forecast open', 'is-open'],
    locked: ['Coming', 'is-quiet'],
    past: ['Over', 'is-past'],
  };

  function tag(text, kind) {
    return el('span', `tag${kind ? ` ${kind}` : ''}`, text);
  }

  /* How far off, in words: "in 270 days", "tomorrow", "ended 3 days ago". */
  function distance(check) {
    if (!check || !check.ok) return '';
    const now = Date.now();
    const start = Date.parse(check.start);
    const end = Date.parse(check.end);
    if (start <= now && end > now) {
      const left = Math.ceil((end - now) / 86400000);
      return left <= 1 ? 'ends today' : `${left} days to go`;
    }
    if (end <= now) {
      const ago = Math.floor((now - end) / 86400000);
      return ago < 1 ? 'ended today' : ago === 1 ? 'ended yesterday' : `ended ${ago} days ago`;
    }
    const today = new Date(now).toDateString();
    if (new Date(start).toDateString() === today) return 'today';
    if (new Date(start - 86400000).toDateString() === today) return 'tomorrow';
    return `in ${number.format(Math.ceil((start - now) / 86400000))} days`;
  }

  function timesOf(check) {
    if (!check || check.all_day || !check.start_local) return '';
    return `${check.start_local.slice(11, 16)} to ${check.end_local.slice(11, 16)}`;
  }

  /* One event as a card: its cover, logo, name, link, dates and place. The
     same card is the editor's preview, fed from the form. */
  function eventCard(raw, check, options) {
    const opts = options || {};
    const card = el('article', 'ev-card');
    if (check && check.phase === 'past') card.classList.add('is-past');
    const cover = el('div', 'ev-cover');
    const coverInfo = raw.cover && typeof raw.cover === 'object' ? raw.cover : { image: raw.cover || '' };
    if (coverInfo.image) {
      const img = el('img');
      img.src = coverInfo.image;
      img.alt = '';
      img.loading = 'lazy';
      img.style.objectPosition = `50% ${coverInfo.focus !== undefined ? coverInfo.focus : 50}%`;
      cover.append(img);
    } else {
      cover.classList.add('is-empty');
      cover.append(el('span', 'ev-initials', (raw.short_name || raw.name || raw.slug || '?').slice(0, 14)));
    }
    const logo = (raw.partner && raw.partner.logo) || '';
    const logoBox = el('span', 'ev-logo');
    if (logo) {
      const img = el('img');
      img.src = logo;
      img.alt = '';
      logoBox.append(img);
    } else {
      logoBox.classList.add('is-empty');
    }
    cover.append(logoBox);
    const tags = el('div', 'ev-tags');
    if (check && !check.ok) tags.append(tag('Error', 'is-bad'));
    else if (check && PHASES[check.phase]) tags.append(tag(PHASES[check.phase][0], PHASES[check.phase][1]));
    if (raw.sample) tags.append(tag('Sample', 'is-sample'));
    if (raw.tbc) tags.append(tag('Dates not confirmed', 'is-sample'));
    cover.append(tags);
    card.append(cover);

    const body = el('div', 'ev-body');
    body.append(el('h3', 'ev-name', raw.name || 'A new event'));
    const link = el('div', 'ev-link');
    const address = `${publicBase().replace(/^https?:\/\//, '')}/e/${raw.slug || '...'}`;
    link.append(el('span', 'ev-link-text', address));
    if (raw.slug && !opts.preview) {
      const copy = el('button', 'ev-copy', 'Copy');
      copy.type = 'button';
      copy.title = 'Copy the link';
      copy.addEventListener('click', async (event) => {
        event.stopPropagation();
        try {
          await navigator.clipboard.writeText(`${publicBase()}/e/${raw.slug}`);
          copy.textContent = 'Copied';
        } catch (error) {
          copy.textContent = 'Select it';
        }
        setTimeout(() => {
          copy.textContent = 'Copy';
        }, 1600);
      });
      link.append(copy);
    }
    body.append(link);

    const dates = el('div', 'ev-dates');
    if (check && check.ok) {
      dates.append(el('b', null, dayRange(check.first_day, check.last_day)));
      const bits = [];
      const span = daysBetween(check.first_day, check.last_day);
      if (check.all_day) bits.push(span > 1 ? `${dayParts(check.first_day).weekday} to ${dayParts(check.last_day).weekday}, ${span} days` : 'all day');
      else bits.push(timesOf(check));
      const far = distance(check);
      if (far) bits.push(far);
      dates.append(el('span', null, bits.filter(Boolean).join(', ')));
    } else if (check && check.error) {
      dates.append(el('b', 'is-bad', check.error));
    } else if (/^\+\d/.test(String(raw.start || ''))) {
      dates.append(el('b', null, `Days ${raw.start} to ${raw.end || raw.start} from today`));
      dates.append(el('span', null, 'a test entry: its dates move with the calendar'));
    } else {
      dates.append(el('span', null, 'No dates yet'));
    }
    body.append(dates);

    const loc = raw.location || {};
    const place = [loc.name, loc.city, loc.country].filter(Boolean).join(', ');
    body.append(el('p', 'ev-place', place || 'No place yet'));

    const notes = [];
    if (check && check.own_sources) notes.push('own forecast models');
    if (raw.observed && raw.observed.source) notes.push(`"now" from ${raw.observed.source.toUpperCase()} ${raw.observed.id}`);
    if (check && check.ok && check.error) notes.push(`Problem: ${check.error}`);
    if (notes.length) body.append(el('p', 'ev-notes', notes.join(', ')));
    card.append(body);

    if (!opts.preview) {
      const actions = el('div', 'ev-actions');
      const edit = el('button', 'press is-small is-primary', state.storage && !state.storage.writable ? 'Look' : 'Edit');
      edit.type = 'button';
      edit.addEventListener('click', () => openEditor(raw));
      const page = el('a', 'press is-small', 'Open its page');
      page.href = `/e/${encodeURIComponent(raw.slug)}`;
      page.target = '_blank';
      page.rel = 'noopener';
      actions.append(edit, page);
      card.append(actions);
    }
    return card;
  }

  async function loadEvents() {
    try {
      const data = await api('/events');
      state.events = data.events;
      state.checked = data.checked;
      state.basemap = data.basemap;
      state.storage = data.storage;
      applySite(data.site);
      $('access-days').textContent = String(data.access_days);
      renderCards();
      renderStorage();
    } catch (problem) {
      $('event-cards').textContent = problem.message;
    }
  }

  function order(raw) {
    const check = state.checked[raw.slug] || {};
    const rank = { live: 0, open: 1, locked: 2, past: 3 }[check.phase];
    return [rank === undefined ? 4 : rank, check.start || String(raw.start || '')];
  }

  function renderCards() {
    const host = $('event-cards');
    host.innerHTML = '';
    const sorted = state.events.slice().sort((a, b) => {
      const oa = order(a);
      const ob = order(b);
      return oa[0] - ob[0] || String(oa[1]).localeCompare(String(ob[1]));
    });
    $('event-count').textContent = String(sorted.length);
    if (!sorted.length) host.append(el('p', 'note', 'No events yet. Add the first one.'));
    for (const raw of sorted) host.append(eventCard(raw, state.checked[raw.slug]));
    $('add-event').disabled = Boolean(state.storage && !state.storage.writable);
  }

  function renderStorage() {
    const s = state.storage || {};
    const facts = $('storage-facts');
    facts.innerHTML = '';
    const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
    if (s.in_database) {
      fact('Kept in', s.database);
      fact('Since', s.imported_at ? `${whenTime.format(new Date(s.imported_at * 1000))}, read in from ${s.imported_from}` : 'now');
      fact('A copy in', `${s.copy}, written after every save (the one before goes to backups/)`);
    } else {
      fact('Read from', s.reading || '');
      fact('From the first save', `in ${s.database}, with a copy in ${s.copy}`);
    }
    if (!s.writable) fact('Writing', 'not possible: the data directory is read only');
    const changed = $('copy-changed');
    changed.hidden = !s.copy_changed;
    if (s.copy_changed) {
      changed.textContent = `${s.copy} was changed after the last save here. The site does not read it: take it over under "Where the events are kept" below, or save here to write over it.`;
    }
  }

  async function importFrom(source) {
    try {
      const result = await api('/events/import', { method: 'POST', body: { source } });
      say($('storage-message'), `Took over ${result.imported} events from ${result.from}.${result.skipped.length ? ` Not readable: ${result.skipped.join('; ')}` : ''}`, result.skipped.length ? 'warn' : 'ok');
      loadEvents();
    } catch (problem) {
      say($('storage-message'), problem.message, 'error');
    }
  }
  twice($('import-copy'), 'Click again: this replaces the events here', () => importFrom('copy'));
  twice($('import-bundled'), 'Click again: this replaces the events here', () => importFrom('bundled'));

  $('add-event').addEventListener('click', () => openEditor(null));

  /* ------------------------------------------------------------ events: the editor */

  const form = $('editor');
  const RELATIVE = /^\+\d/;
  let slugTouched = false;
  const pics = { logo: '', cover: '' };
  let observed = null; // {source, id}, or null: automatic
  let mosmixStation = null; // {id, name}, or null: the nearest

  function editorOpen() {
    return !form.hidden;
  }

  function template() {
    const start = new Date(Date.now() + 60 * 86400000);
    const day = start.toISOString().slice(0, 10);
    return {
      slug: '',
      name: '',
      tier: 'convention',
      kind: 'convention',
      start: day,
      end: day,
      timezone: 'Europe/Berlin',
      location: { name: '', city: '', country: '', latitude: 51.1657, longitude: 10.4515 },
      // A new event is only shown under "Trusted by" once someone ticks it.
      partner: { showcase: false },
    };
  }

  function fillTimezones(current) {
    const select = $('tz-select');
    if (select.options.length) {
      if (current && !Array.prototype.some.call(select.options, (o) => o.value === current)) select.append(new Option(current, current));
      select.value = current;
      return;
    }
    const common = ['Europe/Berlin', 'Europe/Vienna', 'Europe/Zurich', 'Europe/Amsterdam', 'Europe/Brussels', 'Europe/Paris', 'Europe/London',
      'Europe/Dublin', 'Europe/Madrid', 'Europe/Lisbon', 'Europe/Rome', 'Europe/Prague', 'Europe/Warsaw', 'Europe/Copenhagen',
      'Europe/Stockholm', 'Europe/Oslo', 'Europe/Helsinki', 'Europe/Budapest'];
    let all = [];
    try {
      if (Intl.supportedValuesOf) all = Intl.supportedValuesOf('timeZone');
    } catch (error) {
      all = [];
    }
    const top = el('optgroup');
    top.label = 'Europe, the usual';
    for (const zone of common) top.append(new Option(zone.replace(/_/g, ' '), zone));
    select.append(top);
    if (all.length) {
      const rest = el('optgroup');
      rest.label = 'Everywhere';
      for (const zone of all) if (common.indexOf(zone) === -1) rest.append(new Option(zone.replace(/_/g, ' '), zone));
      select.append(rest);
    }
    fillTimezones(current);
  }

  function setWhenInputs(allDay, relative) {
    for (const name of ['start', 'end']) {
      form[name].type = relative ? 'text' : allDay ? 'date' : 'datetime-local';
    }
  }

  function setSlugMode() {
    form.slug.readOnly = !state.isNew;
    form.slug.closest('.link-input').classList.toggle('is-locked', !state.isNew);
    $('link-help').textContent = state.isNew
      ? 'Lower-case letters, digits and dashes. Filled in from the name until you change it.'
      : 'The link stays as it is: it is in QR codes, bookmarks and widgets. For a new link, add a new event.';
    updateLink();
  }

  function updateLink() {
    const slug = form.slug.value.trim();
    const prefix = $('link-prefix');
    const label = el('bdi', null, `${publicBase().replace(/^https?:\/\//, '')}/e/`);
    label.dir = 'ltr';
    prefix.innerHTML = '';
    prefix.append(label);
    const a = $('link-full');
    a.textContent = slug && !state.isNew ? 'Open it here' : '';
    a.href = slug ? `/e/${encodeURIComponent(slug)}` : '#';
    a.hidden = !slug || state.isNew;
  }

  function openEditor(raw) {
    state.isNew = !raw;
    state.editing = raw ? clone(raw) : template();
    const e = state.editing;
    $('events-list-view').hidden = true;
    form.hidden = false;
    $('editor-title').textContent = state.isNew ? 'New event' : e.name || e.slug;
    say($('editor-message'), '');
    $('editor-raw').hidden = true;
    $('editor-delete').hidden = state.isNew;
    $('editor-view').hidden = state.isNew;
    $('editor-view').href = `/e/${encodeURIComponent(e.slug)}`;

    form.slug.value = e.slug || '';
    slugTouched = !state.isNew;
    form.kind.value = e.kind || (e.tier === 'convention' ? 'convention' : 'other');
    form.name.value = e.name || '';
    form.short_name.value = e.short_name || '';
    form.attendance.value = e.attendance || '';
    setSlugMode();

    const start = String(e.start || '');
    const end = String(e.end || e.start || '');
    const relative = RELATIVE.test(start) || RELATIVE.test(end);
    const allDay = !relative && start.length === 10 && end.length === 10;
    form.all_day.checked = allDay;
    form.all_day.disabled = relative;
    $('all-day-help').textContent = relative
      ? 'A test entry: its dates count from today ("+0" is today), so it always has a forecast.'
      : "A convention: from the first day's morning to the last day's night.";
    setWhenInputs(allDay, relative);
    form.start.value = relative ? start : start.slice(0, allDay ? 10 : 16);
    form.end.value = relative ? end : end.slice(0, allDay ? 10 : 16);
    fillTimezones(e.timezone || 'Europe/Berlin');
    form.travel_days.value = String(has(e, 'travel_days') ? e.travel_days : e.tier === 'convention' || e.kind === 'convention' ? 1 : 0);
    form.tbc.checked = Boolean(e.tbc);

    const kiosk = e.kiosk || {};
    form.kiosk_units.value = String(kiosk.units || '').toUpperCase();
    form.kiosk_wind.value = String(kiosk.wind || '').toLowerCase();
    form.kiosk_clock.value = String(kiosk.clock || '');
    form.kiosk_view.value = kiosk.view === 'simple' ? 'simple' : '';
    // A value the buttons do not know (a hand edit) shows as unset.
    for (const name of ['kiosk_units', 'kiosk_wind', 'kiosk_clock']) {
      if (!Array.prototype.some.call(form[name], (radio) => radio.checked)) form[name].value = '';
    }
    showUnitQuick();
    $('kiosk-link').hidden = state.isNew;
    $('kiosk-link').href = `/e/${encodeURIComponent(e.slug)}/display`;

    form.website.value = e.website || '';
    const partner = e.partner || {};
    form.partner_name.value = partner.name || '';
    form.partner_tagline.value = partner.tagline || '';
    form.partner_blurb.value = partner.blurb || '';
    form.showcase.checked = partner.showcase !== false;
    $('showcase-fields').hidden = !form.showcase.checked;
    form.sample.checked = Boolean(e.sample);
    form.preview.checked = has(e, 'preview') ? Boolean(e.preview) : Boolean(e.sample);

    pics.logo = partner.logo || '';
    const cover = e.cover && typeof e.cover === 'object' ? e.cover : e.cover ? { image: e.cover } : {};
    pics.cover = cover.image || '';
    form.cover_focus.value = cover.focus !== undefined ? cover.focus : 50;
    form.cover_credit.value = cover.credit || '';
    for (const kind of ['logo', 'cover']) showPic(kind, null);
    openLook(e.look || {});

    const loc = e.location || {};
    form.latitude.value = loc.latitude !== undefined ? loc.latitude : '';
    form.longitude.value = loc.longitude !== undefined ? loc.longitude : '';
    form.location_name.value = loc.name || '';
    form.city.value = loc.city || '';
    form.country.value = loc.country || '';
    const dwd = e.dwd || {};
    form.warncells.value = (dwd.warncells || []).join(', ');
    mosmixStation = dwd.station_id ? { id: dwd.station_id, name: dwd.station_name || '' } : null;
    observed = e.observed && e.observed.source ? { source: e.observed.source, id: e.observed.id } : null;
    state.near = null;
    state.nearFor = '';
    state.place = null;
    state.placeFor = '';
    filled.city = '';
    filled.country = '';
    filled.warncells = '';
    // A new event's zone is the template's guess: the pin may replace it.
    filled.timezone = state.isNew ? form.timezone.value : '';
    $('place-auto').hidden = true;

    dateSummary();
    loadVersions();
    window.scrollTo(0, 0);
    showMap();
    placeChanged();
    state.baseline = JSON.stringify(collect());
    touched();
  }

  function closeEditor() {
    form.hidden = true;
    $('events-list-view').hidden = false;
    state.editing = null;
    state.baseline = '';
    showDirty(false);
    loadEvents();
  }

  /* Leaving with changes not saved (2026-11-29): a real question, not a
     button that changes its text. Resolves true to leave. */
  function askLeave(what) {
    const dialog = $('leave-dialog');
    if (!dialog || typeof dialog.showModal !== 'function') return Promise.resolve(true);
    $('leave-what').textContent = what;
    return new Promise((resolve) => {
      const done = (answer) => {
        dialog.removeEventListener('close', onClose);
        if (dialog.open) dialog.close();
        resolve(answer);
      };
      const onClose = () => done(dialog.returnValue === 'leave');
      dialog.addEventListener('close', onClose);
      dialog.returnValue = '';
      dialog.showModal();
      $('leave-stay').focus();
    });
  }

  // Back to the list: straight away with nothing to lose, else asked.
  $('editor-back').addEventListener('click', async () => {
    if (isDirty() && !(await askLeave('This event has changes that are not saved yet.'))) return;
    closeEditor();
  });

  function showDirty(dirty) {
    const word = $('ed-dirty');
    word.textContent = dirty ? 'Not saved yet' : 'All saved';
    $('ed-save').classList.toggle('is-dirty', dirty);
  }

  function isDirty() {
    return editorOpen() && Boolean(state.baseline) && JSON.stringify(collect()) !== state.baseline;
  }

  let touchTimer = 0;
  function touched() {
    clearTimeout(touchTimer);
    touchTimer = setTimeout(() => {
      if (!editorOpen()) return;
      showDirty(isDirty());
      renderPreview();
    }, 120);
  }
  form.addEventListener('input', touched);
  form.addEventListener('change', touched);
  window.addEventListener('beforeunload', (event) => {
    if (isDirty() || (typeof modelsUnsaved === 'function' && modelsUnsaved() && (!$('tab-models').hidden || !$('tab-maps').hidden))) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  $('ed-models-go').addEventListener('click', async (event) => {
    event.preventDefault();
    if (isDirty() && !(await askLeave('This event has changes that are not saved yet.'))) return;
    const slug = state.isNew ? '' : state.editing.slug;
    closeEditor();
    evc.want = slug;
    showTab('models');
  });

  /* The kiosk's units (2026-11-29): buttons and three quick choices. */
  const UNIT_FIELDS = ['kiosk_units', 'kiosk_wind', 'kiosk_clock'];
  function showUnitQuick() {
    const now = UNIT_FIELDS.map((name) => form[name].value).join(',');
    for (const button of document.querySelectorAll('.unit-quick button')) {
      button.classList.toggle('is-on', button.dataset.units === now);
    }
  }
  for (const button of document.querySelectorAll('.unit-quick button')) {
    button.addEventListener('click', () => {
      const values = button.dataset.units.split(',');
      UNIT_FIELDS.forEach((name, i) => { form[name].value = values[i]; });
      showUnitQuick();
      touched();
    });
  }
  for (const name of UNIT_FIELDS) {
    for (const radio of form[name]) radio.addEventListener('change', showUnitQuick);
  }

  form.showcase.addEventListener('change', () => {
    $('showcase-fields').hidden = !form.showcase.checked;
  });

  /* The link follows the name until it is typed in by hand. */
  for (const name of ['name', 'short_name']) {
    form[name].addEventListener('input', () => {
      if (state.isNew && !slugTouched) form.slug.value = slugify(form.short_name.value || form.name.value);
      updateLink();
      if (name === 'name') $('editor-title').textContent = form.name.value || 'New event';
    });
  }
  form.slug.addEventListener('input', () => {
    slugTouched = true;
    const typed = form.slug.value;
    const clean = slugify(typed);
    if (clean !== typed && !/-$/.test(typed)) form.slug.value = clean;
    updateLink();
  });

  form.all_day.addEventListener('change', () => {
    const allDay = form.all_day.checked;
    const start = form.start.value;
    const end = form.end.value;
    setWhenInputs(allDay, false);
    form.start.value = allDay ? start.slice(0, 10) : `${start.slice(0, 10)}T10:00`;
    form.end.value = allDay ? end.slice(0, 10) : `${end.slice(0, 10)}T22:00`;
    dateSummary();
  });
  for (const name of ['start', 'end']) form[name].addEventListener('input', dateSummary);
  form.start.addEventListener('change', () => {
    // An end before the start is never meant: it moves along.
    if (form.end.value && form.start.value && form.end.value < form.start.value) form.end.value = form.start.value;
    dateSummary();
  });
  form.kind.addEventListener('change', () => {
    // A convention runs whole days; the rest an evening or an afternoon.
    if (state.isNew && form.kind.value === 'convention' && !form.all_day.checked) {
      form.all_day.checked = true;
      form.all_day.dispatchEvent(new Event('change'));
    }
  });

  /* The form's dates in words, and a check that they make sense. */
  function formDays() {
    const start = form.start.value.trim();
    const end = (form.end.value || form.start.value).trim();
    if (RELATIVE.test(start)) return { relative: true, start, end };
    if (!/^\d{4}-\d{2}-\d{2}/.test(start) || !/^\d{4}-\d{2}-\d{2}/.test(end)) return null;
    return { start, end, first: start.slice(0, 10), last: end.slice(0, 10) };
  }

  function dateSummary() {
    const host = $('date-sum');
    const days = formDays();
    host.className = 'date-sum';
    if (!days) {
      host.textContent = 'Give it a start and an end.';
      return;
    }
    if (days.relative) {
      host.textContent = `Counted from today: ${days.start} to ${days.end} days.`;
      return;
    }
    if (days.end < days.start) {
      host.textContent = 'It ends before it starts.';
      host.classList.add('is-bad');
      return;
    }
    const span = daysBetween(days.first, days.last);
    if (form.all_day.checked) {
      host.textContent = span > 1
        ? `${dayParts(days.first).weekday} ${dayRange(days.first, days.last)}, ${span} days`
        : dayRange(days.first, days.last);
    } else {
      host.textContent = `${dayRange(days.first, days.first === days.last ? '' : days.last)}, ${days.start.slice(11, 16)} to ${days.end.slice(11, 16)}`;
    }
  }

  /* ---------- the preview card ---------- */

  function previewCheck(entry) {
    const days = formDays();
    if (!days || days.relative) return null;
    const allDay = form.all_day.checked;
    return {
      ok: true,
      phase: '',
      first_day: days.first,
      last_day: days.last,
      all_day: allDay,
      start_local: allDay ? '' : days.start,
      end_local: allDay ? '' : days.end,
      start: allDay ? `${days.first}T00:00:00` : days.start,
      end: allDay ? `${days.last}T23:59:59` : days.end,
      own_sources: Boolean(entry.sources),
    };
  }

  function renderPreview() {
    const host = $('ed-preview');
    host.innerHTML = '';
    const entry = collect();
    host.append(eventCard(entry, previewCheck(entry), { preview: true }));
  }

  /* ---------- pictures ---------- */

  function showPic(kind, info) {
    const box = $(`pic-${kind}`);
    const img = box.querySelector('img');
    const url = pics[kind];
    img.hidden = !url;
    if (url) img.src = url;
    else img.removeAttribute('src');
    box.querySelector('.pic-empty').hidden = Boolean(url);
    box.querySelector('.pic-remove').hidden = !url;
    box.classList.toggle('has-pic', Boolean(url));
    const line = box.querySelector('.pic-info');
    if (info) line.textContent = `${info.width} x ${info.height} pixels`;
    else line.textContent = '';
    if (kind === 'cover' && url) warnIfSmall(img, line);
    if (kind === 'cover') {
      $('cover-extra').hidden = !url;
      $('focus-side').hidden = !url;
      showFocus();
    }
  }

  /* Covers uploaded before 2026-12-13 had no minimum size (app/images.py
     MIN_SIZE now says 1600 x 400). The event page leaves such a cover out
     rather than show it blurred, so say why here, once the photo has loaded
     and its real size is known. */
  const COVER_MIN = { width: 1600, height: 400 };

  function warnIfSmall(img, line) {
    const check = () => {
      if (img.naturalWidth >= COVER_MIN.width && img.naturalHeight >= COVER_MIN.height) return;
      line.textContent = `Too small (${img.naturalWidth} x ${img.naturalHeight} pixels): `
        + `the page needs at least ${COVER_MIN.width} x ${COVER_MIN.height} and hides this one. Upload a bigger photo.`;
    };
    if (img.complete && img.naturalWidth) check();
    else img.addEventListener('load', check, { once: true });
  }

  async function upload(kind, file) {
    const box = $(`pic-${kind}`);
    const line = box.querySelector('.pic-info');
    if (!file) return;
    if (file.type && file.type.indexOf('image/') !== 0) {
      line.textContent = 'That is not a picture.';
      return;
    }
    box.classList.add('is-busy');
    line.textContent = `Uploading ${file.name || 'the picture'}...`;
    try {
      const result = await api(`/images?kind=${kind}&name=${encodeURIComponent(file.name.slice(0, 100))}`, {
        method: 'POST',
        raw: file,
        contentType: file.type || 'application/octet-stream',
      });
      pics[kind] = result.url;
      showPic(kind, result);
      if (kind === 'cover') lookSuggest();
      touched();
    } catch (problem) {
      line.textContent = `Not taken: ${problem.message}`;
    } finally {
      box.classList.remove('is-busy');
    }
  }

  for (const kind of ['logo', 'cover']) {
    const box = $(`pic-${kind}`);
    const drop = box.querySelector('.pic-box');
    const input = box.querySelector('input[type=file]');
    input.addEventListener('change', () => {
      upload(kind, input.files[0]);
      input.value = '';
    });
    drop.addEventListener('click', () => {
      if (drop.dataset.dragged) return;
      input.click();
    });
    drop.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        input.click();
      }
    });
    drop.addEventListener('dragover', (event) => {
      event.preventDefault();
      drop.classList.add('is-over');
    });
    drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
    drop.addEventListener('drop', (event) => {
      event.preventDefault();
      drop.classList.remove('is-over');
      upload(kind, event.dataTransfer && event.dataTransfer.files[0]);
    });
    box.querySelector('.pic-remove').addEventListener('click', () => {
      pics[kind] = '';
      showPic(kind, null);
      if (kind === 'cover') lookSuggest();
      touched();
    });
  }
  function focusWord(value) {
    const v = Number(value);
    return v <= 10 ? 'Top' : v <= 35 ? 'Upper part' : v < 65 ? 'Middle' : v < 90 ? 'Lower part' : 'Bottom';
  }
  function showFocus() {
    $('pic-cover').querySelector('img').style.objectPosition = `50% ${form.cover_focus.value}%`;
    form.cover_focus.title = `Kept in view: ${focusWord(form.cover_focus.value).toLowerCase()}`;
    form.cover_focus.setAttribute('aria-valuetext', focusWord(form.cover_focus.value));
    form.cover_focus.style.setProperty('--fill', `${form.cover_focus.value}%`);
  }
  form.cover_focus.addEventListener('input', showFocus);

  // Drag the cover photo itself up or down to choose what stays in view.
  (function dragCover() {
    const box = $('pic-cover').querySelector('.pic-box');
    let start = null;
    box.addEventListener('pointerdown', (event) => {
      if (!pics.cover || event.button !== 0) return;
      start = { y: event.clientY, focus: Number(form.cover_focus.value), moved: false };
      box.setPointerCapture(event.pointerId);
    });
    box.addEventListener('pointermove', (event) => {
      if (!start) return;
      const dy = event.clientY - start.y;
      if (Math.abs(dy) > 4) start.moved = true;
      if (!start.moved) return;
      // Dragging the photo down shows more of its top.
      const next = Math.max(0, Math.min(100, Math.round((start.focus - (dy / box.clientHeight) * 100) / 5) * 5));
      if (String(next) !== form.cover_focus.value) {
        form.cover_focus.value = next;
        showFocus();
        touched();
      }
    });
    const end = (event) => {
      if (start && start.moved) {
        box.dataset.dragged = '1'; // not a click: no file chooser
        setTimeout(() => delete box.dataset.dragged, 0);
      }
      start = null;
      if (event.pointerId !== undefined && box.hasPointerCapture(event.pointerId)) box.releasePointerCapture(event.pointerId);
    };
    box.addEventListener('pointerup', end);
    box.addEventListener('pointercancel', end);
  })();

  // Paste a picture: into the box the pointer is on, or the one last used.
  let pasteKind = '';
  for (const kind of ['logo', 'cover']) {
    const box = $(`pic-${kind}`);
    box.addEventListener('pointerenter', () => { pasteKind = kind; });
    box.addEventListener('focusin', () => { pasteKind = kind; });
  }
  document.addEventListener('paste', (event) => {
    if (!editorOpen()) return;
    const target = event.target;
    if (target && /^(INPUT|TEXTAREA)$/.test(target.tagName) && target.type !== 'file') return;
    const items = (event.clipboardData && event.clipboardData.items) || [];
    let file = null;
    for (const item of items) {
      if (item.kind === 'file' && item.type.indexOf('image/') === 0) file = item.getAsFile();
    }
    if (!file) return;
    event.preventDefault();
    const kind = pasteKind || (!pics.logo ? 'logo' : 'cover');
    const named = file.name && file.name !== 'image.png' ? file : new File([file], `pasted-${kind}.${(file.type.split('/')[1] || 'png')}`, { type: file.type });
    upload(kind, named);
    $(`pic-${kind}`).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });

  /* ---------- its own colours (2026-12-04) ----------
     A style and two colours, suggested from the cover photo. The preview is
     the event's real page in a frame, wearing what the server makes of the
     pick (app/look.py); nothing is saved until Save. */

  const look = { picks: null, asked: 0, drawn: 0, chosen: false, frame: null, theme: 'dark', css: '' };
  const LOOK_NAMES = { average: 'Average', bright: 'Bright parts', dark: 'Dark parts' };

  function openLook(saved) {
    form.look_style.value = saved.style || '';
    if (!Array.prototype.some.call(form.look_style, (radio) => radio.checked)) form.look_style.value = '';
    look.chosen = Boolean(saved.accent);
    form.look_accent.value = saved.accent || '#6fa8ff';
    form.look_ground.value = saved.ground || saved.accent || '#5b7fbf';
    look.theme = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    look.frame = null;
    look.css = '';
    $('look-stage').replaceChildren();
    lookTheme(look.theme);
    lookSuggest();
    showLook();
  }

  async function lookSuggest() {
    const asked = ++look.asked;
    look.picks = null;
    let why = 'Add a cover photo under Pictures to get colours from it.';
    if (pics.cover) {
      try {
        const found = await api(`/look/suggest?image=${encodeURIComponent(pics.cover)}`);
        if (asked !== look.asked) return;
        look.picks = found;
        why = 'These colours come from the cover photo. How light or dark they end up is set so the text stays readable.';
      } catch (problem) {
        if (asked !== look.asked) return;
        why = problem.message;
      }
    }
    $('look-note').textContent = why;
    lookDefaults();
    lookPicks();
    showLook();
  }

  /** Until somebody picks, the colours follow the cover. */
  function lookDefaults() {
    if (look.chosen || !look.picks || !look.picks.accent) return;
    form.look_accent.value = look.picks.accent;
    form.look_ground.value = look.picks.ground;
  }

  function lookPicks() {
    const found = look.picks || {};
    const list = (found.strong || []).map((colour) => [colour, 'Strong colour']);
    for (const key of Object.keys(LOOK_NAMES)) if (found[key]) list.push([found[key], LOOK_NAMES[key]]);
    for (const host of document.querySelectorAll('.look-picks')) {
      host.replaceChildren(...list.map(([colour, name]) => {
        const swatch = el('button', 'look-pick');
        swatch.type = 'button';
        swatch.style.background = colour;
        swatch.dataset.colour = colour;
        swatch.title = `${name} ${colour}`;
        swatch.setAttribute('aria-label', `${name} ${colour}`);
        swatch.addEventListener('click', () => {
          form[host.dataset.for].value = colour;
          look.chosen = true;
          showLook();
          touched();
        });
        return swatch;
      }));
    }
  }

  async function showLook() {
    const style = form.look_style.value;
    $('look-fields').hidden = !style;
    $('look-ground-row').hidden = style === 'accent';
    for (const swatch of document.querySelectorAll('.look-pick')) {
      const on = form[swatch.parentNode.dataset.for].value === swatch.dataset.colour;
      swatch.setAttribute('aria-pressed', String(on));
    }
    $('look-preview').hidden = !style || state.isNew;
    if (!style || state.isNew) return;
    const drawn = ++look.drawn;
    const query = `style=${style}&accent=${encodeURIComponent(form.look_accent.value)}&ground=${encodeURIComponent(form.look_ground.value)}`;
    try {
      const made = await api(`/look/css?${query}`);
      if (drawn !== look.drawn) return;
      look.css = made.css;
    } catch (problem) {
      return; // the preview keeps the last one
    }
    if (!look.frame) {
      look.frame = el('iframe', 'look-frame');
      look.frame.title = 'Preview of the event page';
      look.frame.tabIndex = -1;
      look.frame.addEventListener('load', dressFrame);
      look.frame.src = `/e/${encodeURIComponent(state.editing.slug)}`;
      $('look-stage').append(look.frame);
    }
    dressFrame();
  }

  function dressFrame() {
    const page = look.frame && look.frame.contentDocument;
    if (!page || !page.head) return;
    let sheet = page.getElementById('event-look');
    if (!sheet) {
      sheet = page.createElement('style');
      sheet.id = 'event-look';
      page.head.append(sheet);
    }
    sheet.textContent = look.css;
    if (look.theme === 'light') page.documentElement.setAttribute('data-theme', 'light');
    else page.documentElement.removeAttribute('data-theme');
  }

  function lookTheme(theme) {
    look.theme = theme;
    for (const button of document.querySelectorAll('[data-look-theme]')) {
      const on = button.dataset.lookTheme === theme;
      button.classList.toggle('active', on);
      button.setAttribute('aria-pressed', String(on));
    }
    dressFrame();
  }
  for (const button of document.querySelectorAll('[data-look-theme]')) {
    button.addEventListener('click', () => lookTheme(button.dataset.lookTheme));
  }
  for (const radio of form.look_style) radio.addEventListener('change', showLook);
  for (const name of ['look_accent', 'look_ground']) {
    form[name].addEventListener('input', () => {
      look.chosen = true;
      showLook();
    });
  }

  /* ---------- the map ---------- */

  let map = null;
  let pin = null;
  let stationLayer = null;

  function baseLayers(target) {
    if (window.FW_EUROPE) FW_EUROPE.addTo(target, { cities: true });
    const base = state.basemap || {};
    // The world (2026-11-29): basemap.de stops at Germany's border, and a
    // venue anywhere else needs streets too. OpenStreetMap's own tiles, for
    // this page only: a handful of admins is the light use its policy allows.
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      className: base.invert ? 'basemap is-inverted' : 'basemap',
    }).addTo(target);
    // The configured basemap (basemap.de) covers Germany only: drawn only
    // there, and only while the event is in Germany (2026-11-29). Elsewhere
    // its empty tiles came out black when zoomed out.
    if (base.url) {
      target.fwBasemap = L.tileLayer(base.url, {
        maxZoom: base.max_zoom || 18,
        attribution: base.attribution || '',
        className: base.invert ? 'basemap is-inverted' : 'basemap',
        bounds: /basemap\.?de/.test(base.url) ? GERMANY_BOX : undefined,
      });
    }
  }
  const GERMANY_BOX = [[47.2, 5.8], [55.1, 15.1]];
  function germanBasemap(target, german) {
    const layer = target && target.fwBasemap;
    if (!layer) return;
    if (german && !target.hasLayer(layer)) layer.addTo(target);
    if (!german && target.hasLayer(layer)) target.removeLayer(layer);
  }

  const pinIcon = () => L.divIcon({ className: 'place-pin', iconSize: [22, 30], iconAnchor: [11, 30], html: '<span></span>' });

  function showMap() {
    const lat = Number(form.latitude.value);
    const lon = Number(form.longitude.value);
    const here = Number.isFinite(lat) && Number.isFinite(lon) && form.latitude.value !== '' ? [lat, lon] : [51.2, 10.4];
    if (!window.L) return;
    if (!map) {
      map = L.map('place-map', { worldCopyJump: true, zoomControl: true, attributionControl: true });
      baseLayers(map);
      stationLayer = L.layerGroup().addTo(map);
      pin = L.marker(here, { draggable: true, keyboard: true, icon: pinIcon(), zIndexOffset: 1000 }).addTo(map);
      pin.on('dragend', () => setPlace(pin.getLatLng()));
      map.on('click', (event) => setPlace(event.latlng));
    }
    if (stationLayer) stationLayer.clearLayers();
    pin.setLatLng(here);
    map.setView(here, state.isNew ? 5 : 10);
    setTimeout(() => map.invalidateSize(), 60);
  }

  function setPlace(latlng) {
    form.latitude.value = latlng.lat.toFixed(4);
    form.longitude.value = latlng.lng.toFixed(4);
    if (pin) pin.setLatLng(latlng);
    placeChanged();
    touched();
  }

  for (const name of ['latitude', 'longitude']) {
    form[name].addEventListener('change', () => {
      const lat = Number(form.latitude.value);
      const lon = Number(form.longitude.value);
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || !pin) return;
      pin.setLatLng([lat, lon]);
      map.panTo([lat, lon]);
      placeChanged();
    });
  }

  /* ---------- what is near the place: models, stations ---------- */

  let placeTimer = 0;
  function placeChanged() {
    clearTimeout(placeTimer);
    placeTimer = setTimeout(() => {
      loadNear();
      loadPlace();
    }, 250);
  }

  /* City, country and DWD warning area from the pin (app/placeinfo.py).
     A field is only filled while it is empty or still holds what was filled
     in before: anything typed by hand stays. */
  const filled = { city: '', country: '', warncells: '', timezone: '' };
  function inGermany() {
    if (state.place && state.placeFor === (placeKey() || {}).key) return state.place.in_germany;
    return (form.country.value || '').trim().toUpperCase() === 'DE';
  }
  function fillIn(name, value) {
    const now = form[name].value.trim();
    if (now && now !== filled[name]) return false;
    form[name].value = value;
    filled[name] = value;
    return now !== value;
  }
  /* The time zone menu: the same rule, but a zone the menu lacks is added. */
  function fillZone(zone) {
    const now = form.timezone.value;
    if (now && now !== filled.timezone) return false;
    fillTimezones(zone);
    filled.timezone = zone;
    return now !== zone;
  }
  async function loadPlace() {
    const at = placeKey();
    if (!at) return;
    const note = $('place-auto');
    try {
      const wasClean = !isDirty();
      const info = await api(`/place?lat=${at.lat}&lon=${at.lon}`);
      if ((placeKey() || {}).key !== at.key) return; // the pin moved on
      state.place = info;
      state.placeFor = at.key;
      let changed = false;
      if (info.city) changed = fillIn('city', info.city) || changed;
      if (info.country) changed = fillIn('country', info.country) || changed;
      if (info.timezone) changed = fillZone(info.timezone) || changed;
      if (info.warncells_known && info.in_germany) {
        changed = fillIn('warncells', info.warncells.map((c) => c.id).join(', ')) || changed;
      } else if (info.warncells_known && form.warncells.value.trim()) {
        // DWD warns for Germany only: areas left from an earlier place go.
        form.warncells.value = '';
        filled.warncells = '';
        changed = true;
      }
      const cells = info.warncells.map((c) => `${c.name} (${c.id})`).join(', ');
      $('warncell-help').textContent = cells
        ? `From the map: ${cells}. Several: comma separated.`
        : 'Filled in from the map. Several: comma separated.';
      note.hidden = !(info.city || info.country);
      const zoneWord = info.timezone && form.timezone.value === info.timezone ? `, time zone ${info.timezone.replace(/_/g, ' ')}` : '';
      note.textContent = info.source === 'nominatim'
        ? `City and country filled in from the map (OpenStreetMap)${zoneWord}. Change them if they are not right.`
        : `Country filled in from the map${zoneWord}; the city could not be looked up just now.`;
      // Typed by hand and the map says otherwise: offer, never overwrite.
      const differs = [['city', info.city], ['country', info.country], ['timezone', info.timezone]]
        .filter((pair) => pair[1] && form[pair[0]].value.trim() && form[pair[0]].value.trim() !== pair[1]);
      if (differs.length) {
        note.hidden = false;
        note.textContent = `The map says ${[info.city, info.country, info.timezone && info.timezone.replace(/_/g, ' ')].filter(Boolean).join(', ')}. `;
        const use = el('button', 'press is-small', 'Use these');
        use.type = 'button';
        use.addEventListener('click', () => {
          for (const pair of differs) {
            if (pair[0] === 'timezone') fillTimezones(pair[1]);
            else form[pair[0]].value = pair[1];
            filled[pair[0]] = pair[1];
          }
          note.hidden = true;
          touched();
        });
        note.append(use);
      }
      // Filled in by itself on an untouched event: kept, but not a change
      // anyone has to save or be asked about (2026-11-29).
      if (changed && wasClean) state.baseline = JSON.stringify(collect());
      if (changed) touched();
      loadNear(); // "Automatic" depends on the country
    } catch (problem) {
      note.hidden = true;
    }
  }

  function placeKey() {
    const lat = Number(form.latitude.value);
    const lon = Number(form.longitude.value);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || form.latitude.value === '') return null;
    return { lat, lon, key: `${lat.toFixed(3)},${lon.toFixed(3)}` };
  }

  async function loadNear() {
    const at = placeKey();
    if (!at) return;
    const country = inGermany() ? 'DE' : (form.country.value || '').trim().toUpperCase();
    const key = `${at.key}|${country}`;
    if (state.nearFor === key && state.near) {
      renderStations();
      return;
    }
    $('obs-pick').textContent = 'Looking for stations...';
    try {
      state.near = await api(`/stations/near?lat=${at.lat}&lon=${at.lon}&country=${encodeURIComponent(country)}`);
      state.nearFor = key;
      renderStations();
    } catch (problem) {
      $('obs-pick').textContent = problem.message;
    }
  }

  const SOURCE_LABEL = { dwd: 'DWD', noaa: 'NOAA', own: 'Own' };
  const SOURCE_COLOR = { dwd: '#e5484d', noaa: '#3b82f6', own: '#2fa35a' };

  function stationRow(name, value, checked, parts) {
    const row = el('label', `st-row${checked ? ' is-on' : ''}`);
    const radio = el('input');
    radio.type = 'radio';
    radio.name = name;
    radio.value = value;
    radio.checked = checked;
    row.append(radio);
    for (const part of parts) row.append(part);
    return row;
  }

  function stationParts(station) {
    const parts = [tag(SOURCE_LABEL[station.source] || station.source, `is-${station.source}`)];
    const what = el('span', 'st-name');
    what.append(el('b', null, station.name || station.id));
    const extra = [station.id];
    if (station.wmo) extra.push(`WMO ${station.wmo}`);
    if (station.elev !== undefined && station.elev !== null) extra.push(`${Math.round(station.elev)} m`);
    if (station.sensor_id) extra.push(`sensor ${station.sensor_id}`);
    what.append(el('small', null, extra.join(', ')));
    parts.push(what);
    parts.push(el('span', 'st-km', station.km !== undefined && station.km !== null ? `${station.km} km` : ''));
    return parts;
  }

  function autoParts(title, line) {
    const what = el('span', 'st-name');
    what.append(el('b', null, title));
    what.append(el('small', null, line));
    return [tag('Auto', 'is-auto'), what, el('span', 'st-km', '')];
  }

  function renderStations() {
    const near = state.near;
    if (!near) return;

    // "Right now"
    const host = $('obs-pick');
    host.innerHTML = '';
    const auto = near.automatic;
    host.append(stationRow('observed_pick', '', !observed, autoParts('Automatic', auto
      ? `now: ${auto.name} (${SOURCE_LABEL[auto.source]} ${auto.id}${auto.km !== null && auto.km !== undefined ? `, ${auto.km} km` : ''})`
      : "nothing near: the forecast's hour stands in")));
    // Each country's own weather service (2026-11-29): DWD in Germany, NOAA's
    // airport reports everywhere else. Your own stations always.
    const german = inGermany();
    $('dwd-only').hidden = !german;
    germanBasemap(map, german);
    $('obs-who').textContent = german
      ? 'In Germany: DWD stations.'
      : "Outside Germany: NOAA's airport reports (METAR).";
    const lists = [
      ['dwd', german ? (near.dwd || []).slice(0, 5) : []],
      ['noaa', german ? [] : (near.noaa || []).slice(0, 5)],
      ['own', near.own || []],
    ];
    const shown = [];
    // Nearest first, whoever runs the station (2026-11-28): DWD and NOAA
    // mixed, own stations without a distance at the end.
    const far = (station) => (station.km === undefined || station.km === null ? Infinity : Number(station.km));
    const byKm = [].concat(lists[0][1], lists[1][1], lists[2][1]).sort((a, b) => far(a) - far(b));
    for (const station of byKm) {
      const value = `${station.source}:${station.id}`;
      shown.push(value);
      host.append(stationRow('observed_pick', value, Boolean(observed && `${observed.source}:${observed.id}` === value), stationParts(station)));
    }
    if (observed && shown.indexOf(`${observed.source}:${observed.id}`) === -1) {
      host.append(stationRow('observed_pick', `${observed.source}:${observed.id}`, true,
        stationParts({ source: observed.source, id: observed.id, name: `${observed.id} (chosen, not near the place)` })));
    }
    if (german && !near.dwd_known) host.append(el('p', 'note', "DWD's list of stations with readings could not be read just now: every DWD station is offered."));
    for (const radio of host.querySelectorAll('input[name=observed_pick]')) {
      radio.addEventListener('change', () => {
        const value = radio.value;
        observed = value ? { source: value.split(':')[0], id: value.split(':').slice(1).join(':') } : null;
        renderStations();
        touched();
      });
    }

    // MOSMIX
    const mos = $('mosmix-pick');
    mos.innerHTML = '';
    const nearest = (near.mosmix || [])[0];
    mos.append(stationRow('mosmix_pick', '', !mosmixStation, autoParts('The nearest', nearest
      ? `now: ${nearest.name} (${nearest.id}), ${nearest.km} km`
      : 'none within 60 km: MOSMIX cannot forecast here, choose models of your own')));
    const ids = [];
    for (const station of (near.mosmix || []).slice(0, 4)) {
      ids.push(station.id);
      mos.append(stationRow('mosmix_pick', station.id, Boolean(mosmixStation && mosmixStation.id === station.id),
        stationParts({ source: 'dwd', id: station.id, name: station.name, elev: station.elev, km: station.km })));
    }
    if (mosmixStation && ids.indexOf(mosmixStation.id) === -1) {
      mos.append(stationRow('mosmix_pick', mosmixStation.id, true,
        stationParts({ source: 'dwd', id: mosmixStation.id, name: `${mosmixStation.name || mosmixStation.id} (chosen)` })));
    }
    for (const radio of mos.querySelectorAll('input[name=mosmix_pick]')) {
      radio.addEventListener('change', () => {
        const found = (near.mosmix || []).find((s) => s.id === radio.value);
        mosmixStation = radio.value ? { id: radio.value, name: found ? found.name : (mosmixStation && mosmixStation.name) || '' } : null;
        renderStations();
        touched();
      });
    }

    // On the map: the stations as dots, the chosen one bigger. A click on
    // one chooses it for "Right now".
    if (stationLayer && window.L) {
      stationLayer.clearLayers();
      for (const pair of lists) {
        for (const station of pair[1]) {
          const chosen = Boolean(observed && observed.source === station.source && observed.id === station.id);
          const dot = L.circleMarker([station.lat, station.lon], {
            radius: chosen ? 9 : 6,
            weight: chosen ? 3 : 1.5,
            color: '#fff',
            fillColor: SOURCE_COLOR[station.source],
            fillOpacity: 0.95,
          });
          dot.bindTooltip(`${SOURCE_LABEL[station.source]} ${station.id}: ${station.name}, ${station.km} km`);
          dot.on('click', (event) => {
            L.DomEvent.stopPropagation(event);
            observed = { source: station.source, id: station.id };
            renderStations();
            touched();
          });
          stationLayer.addLayer(dot);
        }
      }
    }
  }

  function modelInfo(id) {
    return state.models ? state.models.models.find((m) => m.id === id) : null;
  }
  function modelName(id) {
    const info = modelInfo(id);
    return info ? info.name : id;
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
    if (!state.models) return;
    const taken = items.map((item) => (typeof item === 'string' ? item : item.model));
    for (const info of state.models.models) {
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
    chainBar($('ev-chain-bar'), chainState.forecast, (id) => modelInfo(id));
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
      $('chain-own').hidden = evForm.chain_mode.value !== 'own';
      // Own choice starts from what the default does now, not from nothing.
      if (evForm.chain_mode.value === 'own' && chainState.forecast.length === 1 && chainState.forecast[0].model === 'mosmix' && !evc.started[evc.slug]) {
        chainFrom(evDefault());
        evc.started[evc.slug] = true;
      }
      renderChain();
      chainTouched();
    });
  }

  /* ---------- earlier versions ---------- */

  async function loadVersions() {
    const host = $('versions');
    host.innerHTML = '';
    $('versions-count').textContent = '';
    if (state.isNew) {
      host.append(el('li', 'note', 'None yet: this event is new.'));
      return;
    }
    try {
      const data = await api(`/events/${encodeURIComponent(state.editing.slug)}/history`);
      if (!data.versions.length) host.append(el('li', 'note', 'None yet. Every save keeps the version before it here.'));
      else $('versions-count').textContent = String(Math.min(12, data.versions.length));
      for (const version of data.versions.slice(0, 12)) {
        const row = el('li');
        row.append(el('span', null, `${whenTime.format(new Date(version.saved * 1000))}: ${version.note}`));
        if (version.entry) {
          const load = el('button', 'press is-small', 'Put it in the form');
          load.type = 'button';
          load.addEventListener('click', () => {
            const baseline = state.baseline;
            openEditor(version.entry);
            state.baseline = baseline;
            touched();
            say($('editor-message'), `The version of ${whenTime.format(new Date(version.saved * 1000))} is in the form. Save to keep it.`, 'warn');
          });
          row.append(load);
        }
        host.append(row);
      }
    } catch (problem) {
      host.append(el('li', 'note', problem.message));
    }
  }

  /* ---------- reading the form back ---------- */

  function setOrDrop(object, key, value) {
    if (value === '' || value === null || value === undefined || value === false) delete object[key];
    else object[key] = value;
  }

  function collect() {
    const e = clone(state.editing || {});
    e.slug = form.slug.value.trim().toLowerCase();
    e.kind = form.kind.value;
    e.tier = e.kind === 'convention' ? 'convention' : 'event';
    e.name = form.name.value.trim();
    setOrDrop(e, 'short_name', form.short_name.value.trim());
    e.start = form.start.value.trim();
    e.end = form.end.value.trim();
    e.timezone = form.timezone.value.trim();
    // Written when it was written before, or when it is not the default.
    const travel = parseInt(form.travel_days.value, 10);
    const travelDefault = e.tier === 'convention' ? 1 : 0;
    if (has(state.editing || {}, 'travel_days') || travel !== travelDefault) e.travel_days = travel;
    else delete e.travel_days;
    setOrDrop(e, 'tbc', form.tbc.checked);

    const kiosk = {};
    setOrDrop(kiosk, 'units', form.kiosk_units.value);
    setOrDrop(kiosk, 'wind', form.kiosk_wind.value);
    setOrDrop(kiosk, 'clock', form.kiosk_clock.value);
    setOrDrop(kiosk, 'view', form.kiosk_view.value);
    if (Object.keys(kiosk).length) e.kiosk = kiosk;
    else delete e.kiosk;

    setOrDrop(e, 'website', form.website.value.trim());
    const people = parseInt(form.attendance.value, 10);
    setOrDrop(e, 'attendance', people > 0 ? people : '');
    const partner = Object.assign({}, e.partner || {});
    setOrDrop(partner, 'name', form.partner_name.value.trim());
    setOrDrop(partner, 'logo', pics.logo);
    setOrDrop(partner, 'tagline', form.partner_tagline.value.trim());
    setOrDrop(partner, 'blurb', form.partner_blurb.value.trim());
    // Shown under "Trusted by" unless said otherwise: only "no" is written.
    if (form.showcase.checked) delete partner.showcase;
    else partner.showcase = false;
    if (Object.keys(partner).length) e.partner = partner;
    else delete e.partner;
    if (pics.cover) {
      const cover = { image: pics.cover };
      const focus = parseInt(form.cover_focus.value, 10);
      if (Number.isFinite(focus) && focus !== 50) cover.focus = focus;
      if (form.cover_credit.value.trim()) cover.credit = form.cover_credit.value.trim();
      e.cover = cover;
    } else {
      delete e.cover;
    }
    if (form.look_style.value) {
      e.look = { style: form.look_style.value, accent: form.look_accent.value, ground: form.look_ground.value };
    } else {
      delete e.look;
    }
    setOrDrop(e, 'sample', form.sample.checked);
    // A sample previews unless told not to; anything else only when asked.
    if (form.sample.checked) {
      if (form.preview.checked) delete e.preview;
      else e.preview = false;
    } else {
      setOrDrop(e, 'preview', form.preview.checked);
    }

    const loc = Object.assign({}, e.location || {});
    loc.latitude = Number(form.latitude.value);
    loc.longitude = Number(form.longitude.value);
    setOrDrop(loc, 'name', form.location_name.value.trim());
    setOrDrop(loc, 'city', form.city.value.trim());
    setOrDrop(loc, 'country', form.country.value.trim().toUpperCase());
    e.location = loc;

    const dwd = Object.assign({}, e.dwd || {});
    const cells = form.warncells.value.split(/[\s,;]+/).filter(Boolean);
    if (cells.length) dwd.warncells = cells;
    else delete dwd.warncells;
    if (mosmixStation) {
      dwd.station_id = mosmixStation.id;
      if (mosmixStation.name) dwd.station_name = mosmixStation.name;
      else delete dwd.station_name;
    } else {
      delete dwd.station_id;
      delete dwd.station_name;
    }
    if (Object.keys(dwd).length) e.dwd = dwd;
    else delete e.dwd;
    if (observed) e.observed = { source: observed.source, id: observed.id };
    else delete e.observed;

    // The chain is set under Area and models, Each event (2026-11-29): kept.
    return e;
  }

  $('editor-raw-toggle').addEventListener('click', () => {
    const raw = $('editor-raw');
    raw.hidden = !raw.hidden;
    if (!raw.hidden) raw.textContent = JSON.stringify(collect(), null, 2);
  });

  function problems(entry) {
    if (!entry.name) return ['name', 'Give it a name.'];
    if (!/^[a-z0-9][a-z0-9-]*$/.test(entry.slug)) return ['slug', 'The link: lower-case letters, digits and dashes.'];
    if (state.isNew && state.events.some((e) => e.slug === entry.slug)) return ['slug', `There is an event at /e/${entry.slug} already.`];
    if (!entry.start) return ['start', 'When does it start?'];
    if (!Number.isFinite(entry.location.latitude) || !Number.isFinite(entry.location.longitude) || form.latitude.value === '') {
      return ['latitude', 'Put it on the map.'];
    }
    return null;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const entry = collect();
    const message = $('editor-message');
    const wrong = problems(entry);
    if (wrong) {
      say(message, wrong[1], 'error');
      const field = form[wrong[0]];
      if (field && field.focus) field.focus();
      return;
    }
    $('editor-save').disabled = true;
    try {
      const result = await api(`/events/${encodeURIComponent(entry.slug)}`, { method: 'PUT', body: entry });
      state.editing = entry;
      state.isNew = false;
      if (!state.events.some((e) => e.slug === entry.slug)) state.events.push(entry);
      setSlugMode();
      $('editor-delete').hidden = false;
      $('editor-view').hidden = false;
      $('editor-view').href = `/e/${encodeURIComponent(entry.slug)}`;
      $('kiosk-link').hidden = false;
      $('kiosk-link').href = `/e/${encodeURIComponent(entry.slug)}/display`;
      $('editor-title').textContent = entry.name || entry.slug;
      state.baseline = JSON.stringify(collect());
      touched();
      showLook(); // a new event has a page to preview now
      const check = result.checked || {};
      say(message, `Saved. ${check.error ? `Note: ${check.error}` : 'The site shows it from now on.'}`, check.error ? 'warn' : 'ok');
      if (!$('editor-raw').hidden) $('editor-raw').textContent = JSON.stringify(entry, null, 2);
      loadVersions();
    } catch (problem) {
      say(message, `Not saved: ${problem.message}`, 'error');
    } finally {
      $('editor-save').disabled = false;
    }
  });

  twice($('editor-delete'), 'Click again to delete it', async () => {
    try {
      await api(`/events/${encodeURIComponent(state.editing.slug)}`, { method: 'DELETE' });
      state.baseline = '';
      closeEditor();
    } catch (problem) {
      say($('editor-message'), problem.message, 'error');
    }
  });

  /* ------------------------------------------------------------ stations */

  const stationForm = $('station-form');
  let stationMap = null;
  let stationPin = null;
  let stationEditing = null;

  async function loadStations() {
    const list = $('station-rows');
    try {
      const data = await api('/stations');
      list.innerHTML = '';
      if (!data.stations.length) list.append(el('li', 'note', 'None yet.'));
      for (const station of data.stations) {
        const row = el('li');
        const what = el('div', 'what');
        what.append(el('b', null, station.name), tag(station.fresh ? 'Reporting' : 'Quiet', station.fresh ? 'is-live' : 'is-quiet'));
        if (station.has_key) what.append(tag('Own key', 'is-open'));
        const height = station.elevation !== null && station.elevation !== undefined ? `, ${station.elevation} m` : '';
        what.append(el('p', null, `${station.id}, sensor ${station.sensor_id}, at ${Number(station.latitude).toFixed(4)}, ${Number(station.longitude).toFixed(4)}${height}`));
        const latest = station.latest;
        const humidity = latest && latest.humidity_percent !== null && latest.humidity_percent !== undefined ? `, ${latest.humidity_percent} %` : '';
        what.append(el('p', null, latest ? `Last: ${latest.temperature_c} °C${humidity}, ${Math.round(latest.age_seconds / 60)} min ago` : 'No reading yet.'));
        const used = (data.used_by || {})[station.id];
        if (used) what.append(el('p', null, `"Right now" for ${used.join(', ')}`));
        if (station.note) what.append(el('p', null, station.note));
        const actions = el('div', 'do');
        const edit = el('button', 'press is-small', 'Change');
        edit.type = 'button';
        edit.addEventListener('click', () => openStation(station));
        const key = el('button', 'press is-small', station.has_key ? 'New key' : 'Give it a key');
        key.type = 'button';
        twice(key, station.has_key ? 'Click again: the old key stops' : 'Click again', async () => {
          const result = await api(`/stations/${encodeURIComponent(station.id)}/key`, { method: 'POST' });
          showKey(station, result.key);
          loadStations();
        });
        const remove = el('button', 'press is-small is-danger', 'Delete');
        remove.type = 'button';
        twice(remove, 'Click again to delete', async () => {
          await api(`/stations/${encodeURIComponent(station.id)}`, { method: 'DELETE' });
          loadStations();
        });
        actions.append(edit, key, remove);
        row.append(what, actions);
        list.append(row);
      }
      $('max-km').textContent = String(data.max_km);
      const facts = $('inventory-facts');
      facts.innerHTML = '';
      const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
      const inv = data.inventory || {};
      fact('NOAA (METAR)', !inv.noaa_enabled ? 'switched off (observing.noaa in config.json)'
        : inv.noaa_stations ? `${number.format(inv.noaa_stations)} stations, fetched ${whenTime.format(new Date(inv.noaa_fetched_at * 1000))}` : 'not fetched yet: it is fetched when first needed');
      fact('DWD (POI reports)', inv.poi_stations ? `${number.format(inv.poi_stations)} stations publishing` : 'not read yet');
      fact('Kept in', inv.noaa_file || '');
      fact('Instance token', data.instance_token ? 'set: any sensor can send with it' : 'not set: only stations with a key of their own can send');
    } catch (problem) {
      list.innerHTML = '';
      list.append(el('li', null, problem.message));
    }
  }

  function showKey(station, key) {
    const box = $('key-box');
    box.hidden = false;
    box.innerHTML = '';
    box.append(el('h3', null, `The key for ${station.name}`));
    box.append(el('p', 'note', "Shown this once: only its hash is kept. A device sending with it always writes as this station's sensor."));
    box.append(el('pre', 'raw', key));
    box.append(el('p', 'note', 'For example:'));
    box.append(el('pre', 'raw', `curl -X POST ${publicBase()}/api/v1/measurements \\\n  -H "Authorization: Bearer ${key}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"temperature_c": 21.5, "humidity_percent": 55}'`));
    const close = el('button', 'press is-small', 'I have it');
    close.type = 'button';
    close.addEventListener('click', () => {
      box.hidden = true;
      box.innerHTML = '';
    });
    box.append(close);
  }

  function openStation(station) {
    stationEditing = station;
    stationForm.hidden = false;
    $('station-form-title').textContent = station ? `Change ${station.name}` : 'New station';
    say($('station-message'), '');
    const s = station || { id: '', name: '', sensor_id: '', latitude: '', longitude: '', elevation: '', note: '' };
    stationForm.id.value = s.id;
    stationForm.id.readOnly = Boolean(station);
    stationForm.name.value = s.name;
    stationForm.sensor_id.value = s.sensor_id;
    delete stationForm.sensor_id.dataset.touched;
    stationForm.latitude.value = s.latitude;
    stationForm.longitude.value = s.longitude;
    stationForm.elevation.value = s.elevation === null || s.elevation === undefined ? '' : s.elevation;
    stationForm.note.value = s.note || '';
    stationForm.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (!window.L) return;
    const here = s.latitude !== '' ? [Number(s.latitude), Number(s.longitude)] : [51.2, 10.4];
    if (!stationMap) {
      stationMap = L.map('station-map', { worldCopyJump: true });
      baseLayers(stationMap);
      stationPin = L.marker(here, { draggable: true, icon: pinIcon() }).addTo(stationMap);
      const place = (latlng) => {
        stationForm.latitude.value = latlng.lat.toFixed(5);
        stationForm.longitude.value = latlng.lng.toFixed(5);
        stationPin.setLatLng(latlng);
      };
      stationPin.on('dragend', () => place(stationPin.getLatLng()));
      stationMap.on('click', (event) => place(event.latlng));
    }
    stationPin.setLatLng(here);
    stationMap.setView(here, s.latitude !== '' ? 15 : 5);
    setTimeout(() => stationMap.invalidateSize(), 60);
  }

  $('add-station').addEventListener('click', async () => {
    if (!state.basemap) {
      try {
        const data = await api('/events');
        state.basemap = data.basemap;
      } catch (error) {
        /* the map just has no tiles */
      }
    }
    openStation(null);
  });
  $('station-cancel').addEventListener('click', () => {
    stationForm.hidden = true;
  });
  stationForm.name.addEventListener('input', () => {
    if (!stationEditing) {
      stationForm.id.value = slugify(stationForm.name.value).slice(0, 40);
      if (!stationForm.sensor_id.dataset.touched) stationForm.sensor_id.value = stationForm.id.value;
    }
  });
  stationForm.sensor_id.addEventListener('input', () => {
    stationForm.sensor_id.dataset.touched = '1';
  });

  stationForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (stationForm.latitude.value === '') {
      say($('station-message'), 'Put it on the map.', 'error');
      return;
    }
    const body = {
      id: stationForm.id.value.trim(),
      name: stationForm.name.value.trim(),
      sensor_id: stationForm.sensor_id.value.trim(),
      latitude: Number(stationForm.latitude.value),
      longitude: Number(stationForm.longitude.value),
      elevation: stationForm.elevation.value === '' ? null : Number(stationForm.elevation.value),
      note: stationForm.note.value.trim(),
    };
    try {
      await api(`/stations/${encodeURIComponent(body.id)}`, { method: 'PUT', body });
      stationForm.hidden = true;
      loadStations();
    } catch (problem) {
      say($('station-message'), problem.message, 'error');
    }
  });

  $('inventory-refresh').addEventListener('click', async () => {
    const button = $('inventory-refresh');
    button.disabled = true;
    button.textContent = 'Fetching...';
    try {
      await api('/stations/inventory', { method: 'POST' });
    } catch (error) {
      /* the facts say how it went */
    } finally {
      button.disabled = false;
      button.textContent = "Fetch NOAA's list now";
      loadStations();
    }
  });

  /* ------------------------------------------------------------ health */

  function meter(label, used, limit) {
    const box = el('div', 'meter');
    const share = limit ? used / limit : 0;
    if (share >= 0.9) box.classList.add('is-full');
    else if (share >= 0.6) box.classList.add('is-high');
    box.append(el('div', 'k', label));
    const value = el('div', 'v', number.format(used));
    value.append(el('small', null, ` of ${number.format(limit)}`));
    box.append(value);
    const bar = el('div', 'bar');
    const fill = el('i');
    fill.style.setProperty('--p', `${Math.min(100, share * 100).toFixed(1)}%`);
    bar.append(fill);
    box.append(bar);
    return box;
  }

  function spark(host, values, todayIndex) {
    host.innerHTML = '';
    const most = Math.max(1, ...values);
    values.forEach((v, i) => {
      const bar = el('i');
      bar.style.setProperty('--h', `${Math.max(v ? 3 : 0, (v / most) * 100).toFixed(1)}%`);
      bar.title = number.format(v);
      if (i === todayIndex) bar.classList.add('is-today');
      host.append(bar);
    });
  }

  /* ---------- the hub line (2026-11-28) ---------- */

  const HUB_TAG = {
    ok: ['healthy', 'is-own'],
    waiting: ['waiting for the first read', 'is-quiet'],
    quiet: ['no read for hours', 'is-sample'],
    problem: ['not reachable', 'is-bad'],
    off: ['off', 'is-quiet'],
  };

  function ago(seconds) {
    if (seconds === null || seconds === undefined) return '';
    if (seconds < 90) return 'just now';
    if (seconds < 5400) return `${Math.round(seconds / 60)} min ago`;
    if (seconds < 172800) return `${Math.round(seconds / 3600)} h ago`;
    return `${Math.round(seconds / 86400)} days ago`;
  }

  function showHubLink(data) {
    const tag = HUB_TAG[data.status] || [data.status, 'is-quiet'];
    $('hublink-tag').textContent = tag[0];
    $('hublink-tag').className = `tag ${tag[1]}`;
    $('hublink-listed').checked = data.listed;
    $('hublink-word').textContent = data.listed ? 'Listed in the hub' : 'Not in the hub';
    $('hublink-url').href = data.hub_url;
    $('hublink-url').textContent = data.hub_url.replace(/^https?:\/\//, '');
    const facts = $('hublink-facts');
    facts.innerHTML = '';
    const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
    const reach = data.reach || {};
    fact('The hub from here', reach.ok
      ? `answers (HTTP ${reach.status}, ${reach.ms} ms)`
      : `does not answer${reach.error ? ` (${reach.error})` : reach.status ? ` (HTTP ${reach.status})` : ''}: the hub or this server's internet may be down`);
    const read = data.last_read;
    fact('Last read by the hub', read
      ? `${whenTime.format(new Date(read.at))} (${ago(data.last_read_age_s)}), ${read.listed ? 'listed' : 'told "not listed"'}`
      : data.listed ? 'not yet: the hub reads within half an hour once its operator has added you' : 'never');
    fact('What the hub gets', data.listed
      ? `${data.venue ? 'your convention, ' : ''}the name, place, picture and upcoming events (no samples), at ${data.manifest_url}`
      : 'only "not listed": nothing else leaves this instance');
    if (data.since) fact(data.listed ? 'Listed since' : 'Off since', whenTime.format(new Date(data.since)));
  }

  async function loadHubLink(check) {
    try {
      showHubLink(await api(`/hublink${check ? '?check=1' : ''}`));
      if (check) say($('hublink-message'), 'Checked just now.', 'ok');
    } catch (problem) {
      say($('hublink-message'), problem.message, 'error');
    }
  }

  $('hublink-check').addEventListener('click', () => loadHubLink(true));
  $('hublink-listed').addEventListener('change', async () => {
    const listed = $('hublink-listed').checked;
    try {
      showHubLink(await api('/hublink', { method: 'PUT', body: { listed } }));
      inst.hub = listed;
      if ($('hub-listed')) $('hub-listed').checked = listed;
      if ($('hub-out')) $('hub-out').hidden = listed;
      say($('hublink-message'), listed
        ? 'Listed again: the hub picks it up at its next read.'
        : 'Off: the hub drops this instance at its next read, within half an hour.', listed ? 'ok' : 'warn');
    } catch (problem) {
      $('hublink-listed').checked = !listed;
      say($('hublink-message'), problem.message, 'error');
    }
  });

  async function loadHealth() {
    try {
      const data = await api('/health');
      const om = data.openmeteo || {};
      const meters = $('om-meters');
      meters.innerHTML = '';
      if (om.error) {
        meters.append(el('p', 'message is-error', om.error));
      } else {
        const limits = om.limits;
        meters.append(
          meter('Last minute', om.minute, limits.minute),
          meter('This hour', om.hour, limits.hour),
          meter('Today (UTC)', om.day, limits.day),
          meter('This month', om.month, limits.month),
        );
        spark($('om-days'), om.days.map((d) => d.calls), om.days.length - 1);
        const axis = $('om-days-axis');
        axis.innerHTML = '';
        axis.append(el('span', null, om.days[0].day.slice(5)), el('span', null, 'today'));
        spark($('om-hours'), om.hours_today.map((h) => h.calls), new Date().getUTCHours());
        $('om-note').textContent = om.own_server_or_key
          ? 'This instance uses its own Open-Meteo server or a paid key: the free limits above do not apply.'
          : 'Open-Meteo may count a request with many variables as more than one call, so its own count can be a little higher. "Last minute" starts again at a restart.';
      }

      api('/instance/health').then((h) => {
        const tag = $('health-models-status');
        tag.textContent = h.status;
        tag.className = `tag ${STATUS_TAG[h.status] || ''}`;
        healthTable($('health-models'), h.models || []);
      }, () => {});

      const facts = $('health-facts');
      facts.innerHTML = '';
      const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
      const w = data.worker || {};
      fact('Native DWD models', w.error ? w.error : w.enabled ? `On: ${w.usage_today_mb} of ${w.budget_mb} MB fetched today${w.last_error ? `. Last error: ${w.last_error}` : ''}` : 'Off (forecasts come through Open-Meteo)');
      const lr = data.longrange || {};
      fact('Long-range outlook', lr.error ? lr.error : `${lr.running ? 'Running' : 'Stopped'}${lr.last_cycle ? `, last looked ${whenTime.format(new Date(lr.last_cycle))}` : ''}`);
      const db = data.database || {};
      if (db.error) {
        fact('Database', db.error);
      } else {
        const c = db.counts || {};
        fact('Database', `${db.path}, ${kb(db.bytes || 0)}: ${c.events} events (${c.event_history} earlier versions), ${c.images} pictures (${kb(db.image_bytes || 0)}), ${c.warnings} furcaster warnings, ${c.stations} own stations, ${c.readings} readings`);
      }
      const st = data.stations || {};
      fact('Stations of the world', `${st.noaa_stations ? `${number.format(st.noaa_stations)} NOAA` : 'NOAA list not fetched yet'}, ${st.poi_stations ? `${number.format(st.poi_stations)} DWD reporting` : 'DWD list not read yet'}`);
      const logins = data.logins || {};
      const login = (entry) => (entry && entry.set ? `set${entry.set_at ? ` on ${when.format(new Date(entry.set_at * 1000))}` : ''}` : 'not set');
      fact('Admin password', login(logins.admin));
      fact('Furcaster password', login(logins.furcaster));
      fact('Data directory', data.data_dir ? `${data.data_dir} (${data.data_dir_writable ? 'writable' : 'read only'})` : 'none: the bundled files are in use');
      fact('Events on the site', String(data.events));
    } catch (problem) {
      $('om-meters').textContent = problem.message;
    }
  }

  /* ------------------------------------------------------------ area and models (2026-11-24) */

  const inst = {
    data: null,
    areas: [],
    sel: 0,
    boxes: [],
    allowed: [],
    chain: { forecast: [], probability: [], fill: [] },
    mayswitch: false,
    venue: { event: '', name: '', latitude: '', longitude: '', image: '' },
    venueChanged: false,
    events: [],
    hub: true,
    pollen: 'auto',
    pin: null,
    map: null,
    domain: null,
    placesLayer: null,
    timer: 0,
    dirty: false,
  };

  const STATUS_TAG = { ok: 'is-own', idle: 'is-quiet', unknown: 'is-quiet', late: 'is-sample', stale: 'is-bad', failing: 'is-bad' };
  const COVER_WORD = { full: 'covers the area', partial: 'part of the area', none: 'outside' };

  function mb(value) {
    if (value === undefined || value === null) return '';
    if (value >= 1024) return `${(value / 1024).toFixed(value >= 10240 ? 0 : 1)} GB`;
    if (value >= 10) return `${Math.round(value)} MB`;
    if (value >= 1) return `${value.toFixed(1)} MB`;
    if (!value) return '0';
    return `${Math.max(1, Math.round(value * 1024))} kB`;
  }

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
      sources: instChainOut(),
      furcasters_may_switch: inst.mayswitch,
      venue: venueOut(),
      hub_listed: inst.hub,
      pollen: inst.pollen,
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

  /* "How it looks" beside Area and models: the convention's own card. */
  function renderInstLook() {
    const host = $('inst-preview');
    host.innerHTML = '';
    const own = venueEvent();
    if (!own) {
      host.append(el('p', 'note', 'Choose your convention to see it here.'));
      return;
    }
    host.append(eventCard(own, (inst.checked || {})[own.slug], { preview: true }));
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
    showTab('events');
    openEditor(raw);
  });
  $('venue-add').addEventListener('click', () => {
    showTab('events');
    openEditor(null);
  });
  $('hub-listed').addEventListener('change', () => { inst.hub = $('hub-listed').checked; $('hub-out').hidden = inst.hub; inst.dirty = true; renderUse(); });

  /* No events yet: "Add an event" first, the area and models wait. */
  function addConFirst() {
    showTab('events');
    openEditor(null);
    say($('editor-message'), 'Add your convention first: the area and the models start around its place. Then come back to Area and models.', 'warn');
  }

  async function loadInstance() {
    try {
      const both = await Promise.all([api('/instance'), api('/events')]);
      const data = both[0];
      inst.events = (both[1].events || []).filter((raw) => raw.location);
      inst.checked = both[1].checked || {};
      evc.pending = {};
      evc.started = {};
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
      inst.mayswitch = Boolean(cur.furcasters_may_switch);
      inst.pollen = cur.pollen || 'auto';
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
      renderInstance();
      instMap();
      showVenue();
      renderEvChains();
      const want = evc.want || evc.slug;
      evc.want = '';
      if (want && inst.events.some((raw) => raw.slug === want)) {
        openEvChain(want);
        setTimeout(() => $('sec-models').scrollIntoView({ block: 'start', behavior: 'smooth' }), 80);
      } else {
        evc.slug = '';
        $('ev-chain-edit').hidden = true;
      }
      loadInstHealth();
    } catch (problem) {
      say($('inst-message'), problem.message, 'error');
    }
  }

  function instChanged() {
    inst.dirty = true;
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
    renderChainParts();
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
  let modelSort = 'origin';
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
    if (sorters[modelSort]) {
      list.sort((a, b) => sorters[modelSort](a, b) || a.name.localeCompare(b.name));
    } else {
      const origins = [];
      for (const m of list) if (origins.indexOf(m.origin) === -1) origins.push(m.origin);
      list.sort((a, b) => origins.indexOf(a.origin) - origins.indexOf(b.origin));
    }
    for (const m of list) host.append(modelRow(m));
  }
  for (const button of document.querySelectorAll('.model-sort button')) {
    button.addEventListener('click', () => {
      modelSort = button.dataset.sort;
      for (const other of document.querySelectorAll('.model-sort button')) other.classList.toggle('is-on', other === button);
      if (inst.data) renderModelGrid();
    });
  }

  function modelRow(m) {
    const tile = el('label', `model-tile cover-${m.coverage}${inst.allowed.indexOf(m.id) !== -1 ? ' is-on' : ''}`);
    const box = el('input');
    box.type = 'checkbox';
    box.checked = inst.allowed.indexOf(m.id) !== -1;
    box.disabled = m.coverage === 'none' && !box.checked;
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

  /* The chain as a bar along the hours (2026-11-29): who covers which days. */
  const BAR_COLORS = ['#2f6fd8', '#2a8f4f', '#c77d0a', '#9a5bd8', '#c93a3f', '#11868f'];
  function chainBar(host, items, infoOf, options) {
    const mini = Boolean(options && options.mini);
    if (!host) return;
    host.innerHTML = '';
    let from = 0;
    const parts = [];
    const skipped = [];
    for (const item of items) {
      const id = typeof item === 'string' ? item : item.model;
      const m = infoOf(id);
      const horizon = (m && m.horizon_h) || 0;
      const to = item.until_h ? Math.min(item.until_h, horizon || item.until_h) : horizon;
      if (to > from) {
        parts.push({ name: m ? m.name : id, from, to });
        from = to;
      } else {
        skipped.push(m ? m.name : id);
      }
    }
    host.hidden = !parts.length;
    if (!parts.length) return;
    const end = from;
    const track = el(mini ? 'span' : 'div', 'cb-track');
    parts.forEach((part, i) => {
      const seg = el('span', 'cb-seg');
      seg.style.flexGrow = String(part.to - part.from);
      seg.style.background = BAR_COLORS[i % BAR_COLORS.length];
      seg.title = `${part.name}: hours ${part.from} to ${part.to} (${(part.from / 24).toFixed(part.from % 24 ? 1 : 0)} to ${(part.to / 24).toFixed(part.to % 24 ? 1 : 0)} days)`;
      seg.append(el('b', null, part.name.replace(/^(DWD|NOAA|ECMWF|Météo-France|Met Office) /, '')));
      track.append(seg);
    });
    host.append(track);
    if (mini) return;
    const axis = el('div', 'cb-axis');
    axis.append(el('span', 'cb-tick is-start', 'now'));
    for (const day of [1, 2, 3, 5, 7, 10, 14]) {
      if (day * 24 >= end * 0.97) continue;
      const tick = el('span', 'cb-tick', `day ${day}`);
      tick.style.left = `${(day * 24 * 100) / end}%`;
      axis.append(tick);
    }
    axis.append(el('span', 'cb-tick is-end', `${Math.round(end / 24)} days`));
    host.append(axis);
    if (skipped.length) {
      host.append(el('p', 'cb-skip', `${skipped.join(', ')} never ${skipped.length === 1 ? 'gets' : 'get'} a turn: the models above already reach further. Move ${skipped.length === 1 ? 'it' : 'them'} up, or give the one above an "until".`));
    }
  }

  function renderChainParts() {
    chainBar($('inst-chain-bar'), inst.chain.forecast, instModel);
    if (inst.events && !$('sec-models').hidden) {
      renderEvChains();
      if (evc.slug) showEvDefault(inst.events.find((item) => item.slug === evc.slug));
    }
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
    const rest = Object.keys(src).filter((k) => ['forecast', 'probability', 'fill'].indexOf(k) === -1).sort().map((k) => [k, src[k]]);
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

  /* Chains per event only when switched on (2026-11-29). It stays on while
     any event has a chain of its own: switching off would not undo those. */
  function showPerEvent() {
    const own = inst.events.filter((raw) => evSources(raw)).length;
    const box = $('per-event');
    if (own) box.checked = true;
    box.disabled = own > 0;
    $('per-event-note').textContent = own
      ? `${own === 1 ? 'One event has' : `${own} events have`} a chain of its own: set ${own === 1 ? 'it' : 'them'} back to Default to switch this off.`
      : 'For events far apart, in different countries for example. Off: every event uses the chain above.';
    $('sec-models').hidden = !box.checked;
  }
  $('per-event').addEventListener('change', showPerEvent);

  function renderEvChains() {
    const host = $('ev-chains');
    host.innerHTML = '';
    showPerEvent();
    for (const raw of inst.events) {
      const src = evSources(raw);
      const loc = raw.location || {};
      const row = el('button', `ev-chain-row${raw.slug === evc.slug ? ' is-on' : ''}${has(evc.pending, raw.slug) ? ' is-dirty' : ''}`);
      row.type = 'button';
      const what = el('span', 'ecr-name');
      what.append(el('b', null, raw.name || raw.slug),
        el('small', null, `${[loc.city, loc.country].filter(Boolean).join(', ')}${raw.sample ? ' (sample)' : ''}`));
      row.append(what);
      // The chain it gets, as a small bar: differences show at a glance.
      const bar = el('span', 'chain-bar is-mini');
      const links = src ? (src.forecast || []) : (inst.chain.forecast.length ? inst.chain.forecast : [{ model: 'mosmix' }]);
      chainBar(bar, links, instModel, { mini: true });
      row.append(bar);
      if (has(evc.pending, raw.slug)) row.append(el('span', 'ecr-dirty', 'not saved'));
      row.append(tag(src ? 'Own choice' : 'Default', src ? 'is-open' : 'is-quiet'));
      row.addEventListener('click', () => openEvChain(raw.slug));
      host.append(row);
    }
    if (!inst.events.length) host.append(el('p', 'note', 'No events yet.'));
  }

  async function openEvChain(slug) {
    const raw = inst.events.find((item) => item.slug === slug);
    if (!raw) return;
    evc.slug = slug;
    const src = evSources(raw);
    chainFrom(src);
    evForm.chain_mode.value = src ? 'own' : 'default';
    $('chain-own').hidden = !src;
    $('ev-chain-edit').hidden = false;
    $('ev-chain-name').textContent = raw.name || slug;
    renderEvChains();
    const loc = raw.location || {};
    const key = `${Number(loc.latitude).toFixed(3)},${Number(loc.longitude).toFixed(3)}`;
    if (state.modelsFor !== key || !state.models) {
      try {
        const data = await api(`/models?lat=${loc.latitude}&lon=${loc.longitude}`);
        state.models = data;
        state.modelsFor = key;
      } catch (problem) {
        $('default-chain').textContent = problem.message;
        return;
      }
    }
    if (evc.slug !== slug) return;
    showEvDefault(raw);
    renderChain();
  }

  /* "Default" is this instance's chain above, as it stands now (saved or
     not): the same the rows show. MOSMIX alone only before one is set. */
  function evDefault() {
    if (inst.chain.forecast.length) return instChainOut();
    return state.models ? state.models.default : { forecast: ['mosmix'] };
  }
  function showEvDefault(raw) {
    const chosen = evDefault();
    const ids = (chosen.forecast || []).map((link) => (typeof link === 'string' ? link : link.model));
    const mosmixOnly = ids.length === 1 && ids[0] === 'mosmix';
    const nameOf = (id) => { const m = instModel(id); return m ? m.name : modelName(id); };
    $('default-chain').textContent = mosmixOnly ? 'DWD MOSMIX alone' : ids.map(nameOf).join(', then ');
    // MOSMIX is DWD's, for Germany: say so for a place abroad.
    const mosmix = $('chain-mosmix');
    mosmix.hidden = !(mosmixOnly && raw && !evGerman(raw));
    mosmix.textContent = "MOSMIX is DWD's forecast for Germany. For a place abroad, set up the chain above and save it, or give this event its own choice.";
  }

  function chainTouched() {
    const raw = inst.events.find((item) => item.slug === evc.slug);
    if (!raw) return;
    const now = evForm.chain_mode.value === 'own' ? chainTo() : null;
    if (chainKey(now) === chainKey(raw.sources || null)) delete evc.pending[raw.slug];
    else evc.pending[raw.slug] = now;
    renderEvChains();
    refreshBar();
  }

  /* Leaving Area and models or Maps without saving: start afresh next time. */
  function dropModelsWork() {
    inst.dirty = false;
    inst.data = null;
    mp.data = null;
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
      (was !== est ? ' Where a value changes, the saved one comes first.' : '');
    const problems = $('inst-problems');
    problems.innerHTML = '';
    for (const p of data.problems || []) problems.append(el('li', 'is-bad', p));
    for (const w of data.warnings || []) problems.append(el('li', 'is-warn', w));
    refreshBar();
  }

  function mapsDirty() {
    return Boolean(mp.data) && JSON.stringify(mapsBody()) !== mp.baseline;
  }

  /* Changes on Area and models a person made (not "never set up"). */
  function modelsUnsaved() {
    return (Boolean(inst.data) && (Boolean(inst.dirty) || mapsDirty())) || Object.keys(evc.pending).length > 0;
  }

  /* The bar: what is unsaved, and what it does to the data use. */
  function refreshBar() {
    if (!inst.data) return;
    const instDirty = Boolean(inst.dirty) || !inst.data.set_up;
    const mapDirty = mapsDirty();
    const parts = [];
    if (instDirty) parts.push(inst.data.set_up ? 'area and models' : 'area and models (not set up yet)');
    const chains = Object.keys(evc.pending).length;
    if (chains) parts.push(`${chains} event chain${chains === 1 ? '' : 's'}`);
    if (mapDirty) parts.push('maps');
    const state = $('bar-state');
    state.textContent = parts.length ? 'Not saved yet' : 'All saved';
    $('bar-what').textContent = parts.length ? parts.join(', ').replace(/^./, (c) => c.toUpperCase()) : '';
    $('models-bar').classList.toggle('is-dirty', parts.length > 0);

    // What this server itself fetches (2026-11-29): Open-Meteo, the maps,
    // and DWD's own ICON files only when that fetcher is on.
    const est = inst.data.estimate || {};
    const was = inst.savedEst || est;
    const om = (e) => e.openmeteo || {};
    const iconFiles = () => {
      let sum = 0;
      for (const id of inst.chain.forecast.concat(inst.chain.probability).map((l) => l.model)) {
        const m = instModel(id);
        if (m && /^dwd_icon/.test(m.family || '') && m.native) sum += m.native.mb_per_day || 0;
      }
      return sum;
    };
    const mapsWas = mp.data ? mapsTotal(mp.saved.models, mp.saved.kinds) : 0;
    const mapsNow = mp.data ? mapsTotal(mp.models, mp.kinds) : 0;
    const filesNow = inst.data.native_enabled ? iconFiles() : 0;
    const rows = [
      ['Forecast calls', om(was).calls_per_day, om(est).calls_per_day, (v) => `${number.format(v)}/day`, 'calls'],
      ['Forecast data', om(was).mb_per_day, om(est).mb_per_day, (v) => `${mb(v)}/day`, 'mb'],
    ];
    if (mp.data) rows.push(['Maps, at most', mapsWas, mapsNow, (v) => `${mb(v)}/day`, 'mb']);
    if (inst.data.native_enabled) rows.push(['DWD ICON files', filesNow, filesNow, (v) => `${mb(v)}/day`, 'mb']);
    const totalWas = (om(was).mb_per_day || 0) + mapsWas + filesNow;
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
    $('inst-save').disabled = !parts.length || (instDirty && (Boolean((inst.data.problems || []).length) || !inst.chain.forecast.length));
  }

  /* A first chain for the area: a suggestion, never a verdict. */
  $('inst-suggest').addEventListener('click', () => {
    if (!inst.data) return;
    const usable = inst.data.models.filter((m) => m.coverage === 'full' && !m.too_much_of_domain);
    const byGrid = (a, b) => (a.grid_km || 99) - (b.grid_km || 99);
    const det = usable.filter((m) => !m.ensemble && m.family !== 'dwd_mosmix' && (m.missing || []).length <= 1);
    // Among regional models of about the same grid, the one the area lies
    // deepest inside: a domain's edge is relaxed towards its driving model.
    // Several areas (2026-11-30): the shallowest of them counts.
    const depth = (m) => {
      const b = m.bbox;
      return Math.min(...inst.areas.map((a) => Math.min((a[0] - b[0]) / (b[2] - b[0]), (b[2] - a[2]) / (b[2] - b[0]), (a[1] - b[1]) / (b[3] - b[1]), (b[3] - a[3]) / (b[3] - b[1]))));
    };
    const gridClass = (m) => ((m.grid_km || 99) <= 3.5 ? 0 : m.grid_km);
    const regional = det.filter((m) => m.bbox).sort((x, y) => gridClass(x) - gridClass(y) || depth(y) - depth(x));
    const lead = regional[0];
    const longer = lead ? regional.filter((m) => m.horizon_h > lead.horizon_h).sort(byGrid)[0] : null;
    const global = det.filter((m) => m.id === 'ecmwf_ifs')[0] || det.filter((m) => !m.bbox).sort(byGrid)[0];
    const forecast = [lead, longer, global].filter(Boolean).filter((m, i, all) => all.indexOf(m) === i);
    const ens = usable.filter((m) => m.ensemble && (m.members || 0) >= 10);
    const regionalEns = ens.filter((m) => m.bbox).sort(byGrid)[0];
    const globalEns = ens.filter((m) => m.id === 'ecmwf_ens')[0] || ens.filter((m) => !m.bbox).sort(byGrid)[0];
    const probability = [regionalEns, globalEns].filter(Boolean);
    const fill = global && forecast.some((m) => m !== global && (m.missing || []).some((v) => v !== 'visibility')) ? [global] : [];
    inst.chain.forecast = forecast.map((m) => ({ model: m.id }));
    inst.chain.probability = probability.map((m) => ({ model: m.id }));
    inst.chain.fill = fill.map((m) => m.id);
    for (const m of forecast.concat(probability, fill)) if (inst.allowed.indexOf(m.id) === -1) inst.allowed.push(m.id);
    instChanged();
  });

  $('inst-save').addEventListener('click', async () => {
    const message = $('inst-message');
    const saveInst = Boolean(inst.dirty) || !inst.data.set_up;
    const saveMaps = mapsDirty();
    const done = [];
    try {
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
        done.push('Events without a chain of their own use the new one from now on.');
        renderInstance();
        renderHistory();
        loadInstHealth();
      }
      if (saveMaps) {
        mapsIn(await api('/maps', { method: 'PUT', body: mapsBody() }));
        done.push('The maps page shows the new maps within five minutes.');
      }
      say(message, `Saved. ${done.join(' ')}`, 'ok');
    } catch (problem) {
      say(message, problem.message, 'error');
    }
    refreshBar();
  });

  /* ---------- health and history ---------- */

  function healthTable(table, rows) {
    table.innerHTML = '';
    const head = el('tr');
    ['Model', 'Status', 'Latest run', 'Delay', 'Fetches', 'Last problem'].forEach((h) => head.append(el('th', null, h)));
    table.append(head);
    if (!rows.length) {
      const tr = el('tr');
      const td = el('td', 'note', 'No models set up yet.');
      td.colSpan = 6;
      tr.append(td);
      table.append(tr);
      return;
    }
    for (const r of rows) {
      const tr = el('tr');
      const name = el('td');
      name.append(el('b', null, r.name));
      if (r.in_chain) name.append(el('small', null, ' in the chain'));
      const status = el('td');
      const tag = el('span', `tag ${STATUS_TAG[r.status] || ''}`, r.status);
      status.append(tag);
      if (r.why) status.append(el('small', null, ` ${r.why}`));
      tr.append(
        name,
        status,
        el('td', null, r.run ? `${whenTime.format(new Date(r.run))} (${r.run_age_h} h ago)` : 'n/a'),
        el('td', null, r.delay_h !== undefined && r.delay_h !== null ? `${r.delay_h} h` : ''),
        el('td', null, `${r.fetches_ok} ok${r.fetches_failed ? `, ${r.fetches_failed} failed` : ''}`),
        el('td', null, r.last_failure ? `${whenTime.format(new Date(r.last_failure))}: ${r.last_error}` : ''),
      );
      table.append(tr);
    }
  }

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
    const chainIds = inst.chain.forecast.concat(inst.chain.probability).map((l) => l.model).concat(inst.chain.fill);
    const ids = inst.allowed.concat(chainIds).filter((id, i, all) => all.indexOf(id) === i);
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

  /* ------------------------------------------------------------ furcasters */

  /* A small traffic light, the lit lamp the warning's level. */
  function light(level) {
    const box = el('span', `tl tl-${level}`);
    box.setAttribute('role', 'img');
    box.setAttribute('aria-label', { green: 'Green', yellow: 'Yellow', red: 'Red' }[level] || level);
    for (const lamp of ['red', 'yellow', 'green']) box.append(el('i', lamp === level ? `is-${lamp} on` : `is-${lamp}`));
    return box;
  }

  async function loadFurcasters() {
    try {
      const data = await api('/furcasters');
      const pw = data.password || {};
      $('furcaster-password-state').textContent = pw.set
        ? `A password is set${pw.set_at ? ` (since ${when.format(new Date(pw.set_at * 1000))})` : ''}: their page is open.`
        : 'No password: their page is closed. Set one and give it to your furcasters.';
      $('furcaster-close').hidden = !pw.set;
      const list = $('furcaster-warnings');
      list.innerHTML = '';
      if (!data.warnings.length) list.append(el('li', 'note', 'None so far.'));
      const now = Date.now();
      for (const w of data.warnings) {
        const row = el('li');
        const what = el('div', 'what');
        const head = el('div', 'fc-head');
        head.append(light(w.level), el('b', null, w.title));
        const ended = new Date(w.end).getTime() <= now;
        const started = new Date(w.start).getTime() <= now;
        head.append(tag(ended ? 'Over' : started ? 'On now' : 'Coming', ended ? 'is-past' : started ? 'is-live' : 'is-quiet'));
        what.append(head);
        what.append(el('p', null, `${w.level_label}: ${w.kind_label}, for ${w.event}, ${whenTime.format(new Date(w.start))} to ${whenTime.format(new Date(w.end))}, by ${w.author}`));
        if (w.text) what.append(el('p', null, w.text));
        const actions = el('div', 'do');
        if (!ended) {
          const end = el('button', 'press is-small', 'End now');
          end.type = 'button';
          end.addEventListener('click', async () => {
            await api(`/furcasters/warnings/${encodeURIComponent(w.id)}/end`, { method: 'POST' });
            loadFurcasters();
          });
          actions.append(end);
        }
        const remove = el('button', 'press is-small is-danger', 'Delete');
        remove.type = 'button';
        twice(remove, 'Click again to delete', async () => {
          await api(`/furcasters/warnings/${encodeURIComponent(w.id)}`, { method: 'DELETE' });
          loadFurcasters();
        });
        actions.append(remove);
        row.append(what, actions);
        list.append(row);
      }
    } catch (problem) {
      $('furcaster-password-state').textContent = problem.message;
    }
  }

  /* ------------------------------------------------------------ feedback (2026-12-04) */

  async function loadFeedback() {
    try {
      const data = await api('/feedback');
      say($('feedback-message'), '');
      const counts = $('feedback-events');
      const texts = $('feedback-texts');
      counts.innerHTML = '';
      texts.innerHTML = '';
      if (!data.events.length) counts.append(el('li', 'note', 'None so far.'));
      for (const e of data.events) {
        const row = el('li');
        const what = el('div', 'what');
        what.append(el('b', null, e.event), el('p', null, `${e.up} liked it, ${e.down} did not`));
        row.append(what);
        counts.append(row);
      }
      if (!data.texts.length) texts.append(el('li', 'note', 'None so far.'));
      for (const t of data.texts) {
        const row = el('li');
        const what = el('div', 'what');
        what.append(el('b', null, `${t.event}, ${whenTime.format(new Date(t.at * 1000))}`), el('p', null, t.text));
        const actions = el('div', 'do');
        const remove = el('button', 'press is-small is-danger', 'Delete');
        remove.type = 'button';
        twice(remove, 'Click again to delete', async () => {
          await api(`/feedback/${t.id}`, { method: 'DELETE' });
          loadFeedback();
        });
        actions.append(remove);
        row.append(what, actions);
        texts.append(row);
      }
    } catch (problem) {
      say($('feedback-message'), problem.message, 'error');
    }
  }

  /* ------------------------------------------------------------ maps (2026-11-25) */

  const STATE_WORDS = { off: 'Off', desk: 'Desk', public: 'Public' };
  const mp = { data: null, models: [], kinds: {}, radar: true, radarForecast: false, radarRuc: false, pollen: true, contours: true, first: '', saved: { models: [], kinds: {} }, baseline: '' };

  async function loadMaps() {
    try {
      const data = await api('/maps');
      mapsIn(data);
    } catch (problem) {
      say($('maps-message'), `Could not read the map settings: ${problem.message}`, 'error');
    }
  }

  function mapsIn(data) {
    mp.data = data;
    const cur = data.settings;
    mp.models = (cur.models || []).slice();
    mp.kinds = Object.assign({}, cur.kinds);
    mp.radar = cur.radar !== false;
    mp.radarForecast = cur.radar_forecast === true;
    mp.radarRuc = cur.radar_ruc === true;
    mp.pollen = cur.pollen !== false;
    mp.contours = cur.contours !== false;
    mp.first = cur.default_model || mp.models[0] || '';
    mp.saved = { models: mp.models.slice(), kinds: Object.assign({}, mp.kinds) };
    $('maps-radar').checked = mp.radar;
    $('maps-radar-forecast').checked = mp.radarForecast;
    $('maps-radar-ruc').checked = mp.radarRuc;
    radarSwitches();
    $('maps-pollen').checked = mp.pollen;
    $('maps-pollen').disabled = !data.pollen_available;
    $('maps-contours').checked = mp.contours;
    const pick = $('maps-test-model');
    const kindPick = $('maps-test-kind');
    const was = pick.value;
    pick.innerHTML = '';
    for (const row of data.models) {
      const option = el('option', '', `${row.name}${row.grid_km ? ` (${row.grid_km} km)` : ''}`);
      option.value = row.id;
      pick.append(option);
    }
    pick.value = was || mp.first || (data.models[0] && data.models[0].id) || '';
    if (!kindPick.options.length) {
      for (const kind of data.kinds) {
        const option = el('option', '', kind.name);
        option.value = kind.key;
        kindPick.append(option);
      }
      kindPick.value = 'temperature';
    }
    mp.baseline = JSON.stringify(mapsBody());
    renderMaps();
  }

  /** MB a day for one model with the maps switched on now (saved or not). */
  function mapsDayMb(row, kindsState) {
    const data = mp.data;
    const state = kindsState || mp.kinds;
    const kinds = Object.keys(state).filter((k) => state[k] !== 'off' && (row.kinds || []).includes(k));
    if (!kinds.length || !row.cost) return 0;
    const fields = kinds.reduce((sum, k) => sum + ((data.fields_per_kind || {})[k] || 1), 0);
    return ((row.cost.open_kb + fields * row.cost.field_kb) * row.cost.hours * row.cost.runs_per_day) / 1000;
  }

  /** MB a day at most for a set of map models and kinds (saved or not). */
  function mapsTotal(models, kinds) {
    if (!mp.data) return 0;
    return mp.data.models.filter((row) => models.includes(row.id)).reduce((sum, row) => sum + mapsDayMb(row, kinds), 0);
  }

  /** Each builds on the one before: the page, its forecast, ICON-RUC after it. */
  function radarSwitches() {
    $('maps-radar-forecast').disabled = !mp.radar;
    $('maps-radar-ruc').disabled = !mp.radar || !mp.radarForecast;
  }

  function mapsBody() {
    return {
      models: mp.models,
      kinds: mp.kinds,
      radar: mp.radar,
      radar_forecast: mp.radarForecast,
      radar_ruc: mp.radarRuc,
      pollen: mp.pollen,
      contours: mp.contours,
      default_model: mp.models.includes(mp.first) ? mp.first : mp.models[0] || '',
    };
  }

  /* A model's map parameters as chips (2026-11-28, was a comma list): short
     technical names, coloured by what the instance does with each now. */
  const KIND_SHORT = {
    temperature: 'T 2 m', dewpoint: 'Td 2 m', feels: 'Apparent T', humidity: 'RH 2 m', pressure: 'MSLP',
    wind: 'Wind 10 m', gusts: 'Gusts 10 m', sun: 'Global rad.', fog: 'Visibility', clouds: 'Total cloud',
    layers: 'Low/mid/high', rain: 'Precip.', snow: 'Snowfall', snowdepth: 'Snow depth', upper: '500 hPa Z',
    t850: '850 hPa T', jet: '300 hPa wind', freezing: '0 °C level', cape: 'CAPE',
    alder: 'Alder', birch: 'Birch', grasses: 'Grass', mugwort: 'Mugwort', olive: 'Olive', ragweed: 'Ragweed',
  };

  /* Small line icons for the maps and for who sees them (2026-11-29). */
  const SVG = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const DROP = 'M12 3c3 4 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 3-7 6-11Z';
  const CLOUD = 'M7 15h10a4 4 0 0 0 .5-8 5.5 5.5 0 0 0-10.5 1.5A3.3 3.3 0 0 0 7 15Z';
  const THERMO = 'M10 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0Z';
  const ICONS = {
    temperature: THERMO,
    dewpoint: `${DROP} M9 15h6`,
    feels: 'M8 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0Z M16 8c1.5 1 1.5 3 0 4 M19 6c2.5 2 2.5 6 0 8',
    humidity: `${DROP} M9.5 16.5l5-5`,
    pressure: 'M4 16a8 8 0 1 1 16 0 M12 16l4-5 M4 20h16',
    wind: 'M3 8h10a3 3 0 1 0-3-3 M3 12h15a3 3 0 1 1-3 3 M3 16h8',
    gusts: 'M3 8h10a3 3 0 1 0-3-3 M3 12h15 M4 19l3-3 3 3 3-3 3 3',
    sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8Z M12 2.5v2.4M12 19.1v2.4M4.6 4.6l1.7 1.7M17.7 17.7l1.7 1.7M2.5 12h2.4M19.1 12h2.4M4.6 19.4l1.7-1.7M17.7 6.3l1.7-1.7',
    fog: 'M4 8h16 M6 12h12 M4 16h16 M7 20h10',
    clouds: 'M7 18h10a4 4 0 0 0 .5-8 5.5 5.5 0 0 0-10.5 1.5A3.3 3.3 0 0 0 7 18Z',
    layers: 'M12 4l9 4-9 4-9-4z M3 12l9 4 9-4 M3 16l9 4 9-4',
    rain: `${CLOUD} M8 18l-1 3 M12 18l-1 3 M16 18l-1 3`,
    snow: 'M12 3v18 M4.2 7.5l15.6 9 M4.2 16.5l15.6-9',
    snowdepth: 'M3 20h18 M5 20c1-4 4-6 7-6s6 2 7 6 M12 4v6 M9 7h6',
    upper: 'M3 9c4-4 8 4 12 0s4-2 6-1 M3 15c4-4 8 4 12 0s4-2 6-1',
    t850: 'M3 20l6-10 4 6 3-4 5 8Z M17 3v5',
    jet: 'M3 12h14 M13 7l5 5-5 5 M3 7h6 M3 17h6',
    freezing: 'M3 14h18 M12 3v8 M8.5 5l7 4 M15.5 5l-7 4',
    cape: 'M13 3L5 14h6l-1 7 8-11h-6z',
    // Pollen: a twig with catkins, a grass ear, a flower.
    alder: 'M5 20L19 4 M9 15.5c-2-.5-3-2-3-4 M13 11c-2-.5-3-2-3-4 M12 16c.5 2 2 3 4 3 M16 12c.5 2 2 3 4 3',
    birch: 'M5 20L19 4 M9 15.5c-2-.5-3-2-3-4 M13 11c-2-.5-3-2-3-4 M12 16c.5 2 2 3 4 3 M16 12c.5 2 2 3 4 3',
    grasses: 'M12 21V8 M12 8c-2-1-2-4 0-5 2 1 2 4 0 5Z M12 13c-2.5-.5-4-2-4-4 M12 13c2.5-.5 4-2 4-4 M12 17c-2.5-.5-4-2-4-4 M12 17c2.5-.5 4-2 4-4',
    mugwort: 'M12 21V5 M12 9l-4-3 M12 9l4-3 M12 13l-5-3 M12 13l5-3 M12 17l-5-3 M12 17l5-3',
    olive: 'M4 20c5-2 10-7 16-16 M9 15c-3 0-4-2-4-4 3 0 4 2 4 4Z M14 10c0-3 2-4 4-4 0 3-2 4-4 4Z M15 15a2 2 0 1 0 .1 0Z',
    ragweed: 'M12 21V6 M12 9c-3 0-5-2-5-4 3 0 5 2 5 4Z M12 9c3 0 5-2 5-4-3 0-5 2-5 4Z M12 14c-3 0-5-2-5-4 3 0 5 2 5 4Z M12 14c3 0 5-2 5-4-3 0-5 2-5 4Z',
    public: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18Z M3 12h18 M12 3c3 3 3 15 0 18 M12 3c-3 3-3 15 0 18',
    desk: 'M4 5h16v10H4z M9 19h6 M12 15v4',
    off: 'M12 4a8 8 0 1 0 0 16 8 8 0 1 0 0-16Z M6.3 6.3l11.4 11.4',
  };
  function icon(name) {
    const box = el('span', 'ico');
    box.innerHTML = SVG(ICONS[name] || ICONS.clouds);
    return box;
  }

  function kindChips(row, data) {
    const box = el('span', 'mt-kinds');
    box.append(el('span', 'mt-count', `${row.kinds.length} of ${data.kinds.length} parameters`));
    const chips = el('span', 'pchips');
    for (const kind of data.kinds) {
      if (!(row.kinds || []).includes(kind.key)) continue;
      const state = mp.kinds[kind.key] || 'off';
      const chip = el('span', `pchip is-${state}`, KIND_SHORT[kind.key] || kind.name);
      chip.title = `${kind.name} (${kind.unit}): ${STATE_WORDS[state].toLowerCase()}`;
      chips.append(chip);
    }
    box.append(chips);
    return box;
  }

  function renderMaps() {
    const data = mp.data;
    if (!data) return;
    const host = $('maps-models');
    host.innerHTML = '';
    for (const row of data.models) {
      const on = mp.models.includes(row.id);
      const tile = el('label', `model-tile${on ? ' is-on' : ''}${row.allowed ? '' : ' is-off'}`);
      const head = el('div', 'mt-head');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = on;
      box.disabled = !row.allowed && !on;
      box.addEventListener('change', () => {
        if (box.checked) mp.models.push(row.id);
        else mp.models = mp.models.filter((id) => id !== row.id);
        if (!mp.models.includes(mp.first)) mp.first = mp.models[0] || '';
        renderMaps();
      });
      head.append(box, el('b', '', row.name));
      if (row.note) head.append(info(row.note));
      const cov = { full: ['cov-full', 'reaches the box'], part: ['cov-partial', 'reaches part of the box'], none: ['cov-none', 'outside the box'] }[row.covers] || ['cov-none', ''];
      const dot = el('span', `cov ${cov[0]}`);
      dot.title = cov[1];
      head.append(dot);
      tile.append(head);
      tile.append(el('span', '', [row.origin, row.grid_km ? `${row.grid_km} km` : '', row.run ? `run ${row.run.slice(5, 16).replace('T', ' ')}` : ''].filter(Boolean).join(', ')));
      if (row.error) tile.append(el('span', 'mt-warn', `No data now: ${row.error}`));
      else tile.append(kindChips(row, data));
      if (!row.allowed) tile.append(el('span', 'mt-warn', 'Allow it under Area and models to offer its maps'));
      const cost = el('span', 'mt-cost');
      const day = mapsDayMb(row);
      cost.append(el('span', '', `${mb(day)}/day at most`));
      cost.title = `If every map switched on is looked at for all ${data.hours_ahead + 1} hours of every run (${row.cost.runs_per_day} runs a day). All ${data.kinds.length} maps would be ${mb(row.cost_all.per_day_mb)}/day.`;
      tile.append(cost);
      if (on && mp.models.length > 1) {
        const first = el('label', 'mt-first');
        const radio = el('input');
        radio.type = 'radio';
        radio.name = 'maps-first';
        radio.checked = mp.first === row.id;
        radio.addEventListener('change', () => { mp.first = row.id; renderMaps(); });
        first.append(radio, document.createTextNode('shown first'));
        first.addEventListener('click', (event) => event.stopPropagation());
        tile.append(first);
      }
      host.append(tile);
    }

    const kinds = $('maps-kinds');
    kinds.innerHTML = '';
    const chosen = data.models.filter((row) => mp.models.includes(row.id));
    for (const kind of data.kinds) {
      const state = mp.kinds[kind.key] || 'off';
      const tile = el('div', `kind-tile is-${state}`);
      const head = el('div', 'mt-head');
      head.append(icon(kind.key), el('b', '', kind.name), el('span', 'kt-unit', kind.unit));
      if (kind.note) head.append(info(kind.note));
      tile.append(head);
      const have = chosen.filter((row) => (row.kinds || []).includes(kind.key)).map((row) => row.name);
      if (!chosen.length) tile.append(el('span', 'kt-none', 'Choose a model above'));
      else if (!have.length) tile.append(el('span', 'kt-none', 'None of the chosen models has it'));
      else tile.append(el('span', 'kt-who', `From ${have.join(', ')}`));
      const seg = el('div', 'seg');
      seg.setAttribute('role', 'group');
      for (const each of ['off', 'desk', 'public']) {
        const button = el('button', each === state ? 'is-on' : '');
        button.append(icon(each), document.createTextNode(STATE_WORDS[each]));
        button.type = 'button';
        button.dataset.state = each;
        button.setAttribute('aria-pressed', String(each === state));
        button.title = { off: 'Not built', desk: 'Only on the furcaster desk', public: 'On the maps page for everyone' }[each];
        button.addEventListener('click', () => { mp.kinds[kind.key] = each; renderMaps(); });
        seg.append(button);
      }
      tile.append(seg);
      kinds.append(tile);
    }

    // The total, for the maps switched on, on the models chosen.
    const on = Object.keys(mp.kinds).filter((k) => mp.kinds[k] !== 'off');
    const perDay = chosen.reduce((sum, row) => sum + mapsDayMb(row), 0);
    const pub = on.filter((k) => mp.kinds[k] === 'public').length;
    const desk = on.length - pub;
    const used = data.usage && data.usage.today_mb !== undefined ? ` Read today so far: ${data.usage.today_mb} MB.` : '';
    $('maps-use').textContent = chosen.length
      ? `${pub} public and ${desk} desk maps from ${chosen.length} model${chosen.length === 1 ? '' : 's'}: at most about ${mb(perDay)} a day, if every hour of every run is looked at; only what someone opens is read.${used}`
      : `No model chosen: the maps page shows only the radar and pollen, if on.${used}`;
    refreshBar();
  }

  // Every map at once (2026-11-29).
  for (const button of document.querySelectorAll('#maps-quick button')) {
    const each = button.dataset.all;
    button.append(icon(each), document.createTextNode(STATE_WORDS[each]));
    button.title = { off: 'Switch every map off', desk: 'Every map on the furcaster desk only', public: 'Every map on the maps page for everyone' }[each];
    button.addEventListener('click', () => {
      if (!mp.data) return;
      for (const kind of mp.data.kinds) mp.kinds[kind.key] = each;
      renderMaps();
    });
  }

  $('maps-radar').addEventListener('change', () => { mp.radar = $('maps-radar').checked; radarSwitches(); refreshBar(); });
  $('maps-radar-forecast').addEventListener('change', () => { mp.radarForecast = $('maps-radar-forecast').checked; radarSwitches(); refreshBar(); });
  $('maps-radar-ruc').addEventListener('change', () => { mp.radarRuc = $('maps-radar-ruc').checked; refreshBar(); });
  $('maps-pollen').addEventListener('change', () => { mp.pollen = $('maps-pollen').checked; refreshBar(); });
  $('maps-contours').addEventListener('change', () => { mp.contours = $('maps-contours').checked; refreshBar(); });

  $('maps-reset').addEventListener('click', async () => {
    try {
      mapsIn(await api('/maps', { method: 'DELETE' }));
      say($('maps-message'), 'Back to the usual maps: ICON-D2 clouds, temperature and wind, radar and pollen.', 'ok');
    } catch (problem) {
      say($('maps-message'), problem.message, 'error');
    }
  });

  /** Six hours from now, in the maps' own short form, or the run's first. */
  function testTime(row) {
    const times = (row && row.times) || [];
    if (!times.length) return '';
    return times[Math.min(times.length - 1, 6)];
  }

  let testRun = 0;

  async function testBuild(pairs) {
    const run = ++testRun;
    const host = $('maps-test');
    host.innerHTML = '';
    const frames = pairs.map(([row, kind]) => {
      const figure = el('figure');
      const img = el('img', 'mt-img');
      img.alt = `${row.name}: ${kind.name}`;
      const caption = el('figcaption');
      caption.append(el('b', '', `${row.name}: ${kind.name}`), el('span', '', 'waiting'));
      figure.append(img, caption);
      host.append(figure);
      return { row, kind, img, caption };
    });
    // One after another: the times are honest, and the bucket is not hammered.
    for (const frame of frames) {
      if (run !== testRun) return;
      const status = frame.caption.lastChild;
      status.textContent = 'building';
      const started = performance.now();
      try {
        const query = `model=${frame.row.id}&kind=${frame.kind.key}&time=${testTime(frame.row)}&width=480&lines=${mp.contours ? 1 : 0}`;
        const response = await fetch(`/admin/api/maps/test.png?${query}`, { credentials: 'same-origin' });
        if (!response.ok) {
          let why = `HTTP ${response.status}`;
          try { why = (await response.json()).detail || why; } catch (e) { /* not JSON */ }
          throw new Error(why);
        }
        const blob = await response.blob();
        frame.img.src = URL.createObjectURL(blob);
        const kb = response.headers.get('X-Read-Kb');
        const ms = response.headers.get('X-Render-Ms');
        const valid = (response.headers.get('X-Valid') || '').slice(5, 16).replace('T', ' ');
        status.textContent = `${valid} UTC, read ${kb} kB, ${(Number(ms) / 1000).toFixed(1)} s`;
        status.title = `Round trip ${((performance.now() - started) / 1000).toFixed(1)} s`;
      } catch (problem) {
        status.textContent = problem.message;
        status.className = 'is-error';
      }
    }
  }

  $('maps-test-go').addEventListener('click', () => {
    const data = mp.data;
    if (!data) return;
    const row = data.models.find((r) => r.id === $('maps-test-model').value);
    if (!row) return;
    testBuild(data.kinds.filter((k) => (row.kinds || []).includes(k.key)).map((k) => [row, k]));
  });

  $('maps-test-all').addEventListener('click', () => {
    const data = mp.data;
    if (!data) return;
    const kind = data.kinds.find((k) => k.key === $('maps-test-kind').value);
    if (!kind) return;
    testBuild(data.models.filter((r) => (r.kinds || []).includes(kind.key)).map((r) => [r, kind]));
  });

  /* ------------------------------------------------------------ hub (phase 3) */

  function ago(seconds) {
    if (!seconds) return 'never';
    return whenTime.format(new Date(seconds * 1000));
  }

  function hubButton(label, className, run) {
    const button = el('button', `press is-small${className ? ` ${className}` : ''}`, label);
    button.type = 'button';
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        renderHub((await run()).hub);
      } catch (problem) {
        button.disabled = false;
        button.textContent = problem.message;
      }
    });
    return button;
  }

  function hubEvent(inst, ev) {
    const row = el('li');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    head.append(el('b', null, ev.name || ev.slug));
    const tags = { pending: ['Waiting for you', 'is-open'], approved: ['Shown', 'is-live'], rejected: ['Not shown', 'is-past'] };
    const [label, kind] = tags[ev.status] || [ev.status, 'is-quiet'];
    head.append(tag(label, kind));
    if (ev.note) head.append(tag(ev.note, 'is-bad'));
    what.append(head);
    what.append(el('p', null, `/e/${ev.slug}: ${(ev.start || '').slice(0, 10)} to ${(ev.end || '').slice(0, 10)}${ev.city ? `, ${ev.city}` : ''}`));
    const page = el('a', null, ev.page);
    page.href = ev.page;
    page.target = '_blank';
    page.rel = 'noopener noreferrer';
    const pageLine = el('p', 'note', 'Its page: ');
    pageLine.append(page);
    what.append(pageLine);
    const shown = ev.status === 'approved' ? ev.approved : { website: ev.website, logo_src: ev.logo_src };
    what.append(el('p', 'note', `Website: ${shown.website || 'none'}. Logo: ${shown.logo_src ? (ev.status === 'approved' ? (shown.logo ? 'copied here' : `left out (${shown.logo_error || 'none'})`) : 'offered') : 'none'}.`));
    const waiting = ev.waiting || {};
    if (Object.keys(waiting).length) {
      const changes = [];
      if (has(waiting, 'website')) changes.push(`website to ${waiting.website || 'none'}`);
      if (has(waiting, 'logo_src')) changes.push(waiting.logo_src ? 'a new logo' : 'no logo');
      what.append(el('p', 'message is-warn', `They changed ${changes.join(' and ')}. Until you accept it, the hub keeps what you approved.`));
    }
    const actions = el('div', 'do');
    const base = `/hub/events/${encodeURIComponent(inst.id)}/${encodeURIComponent(ev.slug)}`;
    if (ev.status !== 'approved') actions.append(hubButton('Show it', 'is-primary', () => api(`${base}/approve`, { method: 'POST' })));
    if (ev.status !== 'rejected') actions.append(hubButton(ev.status === 'approved' ? 'Hide it' : 'Not this one', '', () => api(`${base}/reject`, { method: 'POST' })));
    if (Object.keys(waiting).length) {
      actions.append(hubButton('Accept the change', 'is-primary', () => api(`${base}/accept-changes`, { method: 'POST' })));
      actions.append(hubButton('Keep the old', '', () => api(`${base}/decline-changes`, { method: 'POST' })));
    }
    row.append(what, actions);
    return row;
  }

  function renderHub(data) {
    $('hub-every').textContent = data.refresh_minutes;
    const testing = data.testing || {};
    const on = [testing.allow_private && 'hub.allow_private', testing.allow_http && 'hub.allow_http'].filter(Boolean);
    say($('hub-testing'), on.length ? `${on.join(' and ')} on: this hub may read machines on the home network and plain http. For testing only; switch it off before the hub is public.` : '', 'error');
    const host = $('hub-instances');
    host.innerHTML = '';
    if (!data.instances.length) host.append(el('p', 'note', 'No instances yet.'));
    for (const inst of data.instances) {
      const card = el('div', 'card');
      const head = el('div', 'fc-head');
      head.append(el('h2', null, inst.name || inst.base_url));
      if (inst.listed === false) head.append(tag('They do not want to be listed', 'is-past'));
      else if (inst.last_error) head.append(tag('Last read failed', 'is-bad'));
      else if (inst.stale) head.append(tag('Not read for a while', 'is-bad'));
      else if (inst.last_ok) head.append(tag('Read', 'is-live'));
      card.append(head);
      card.append(el('p', 'note', `${inst.base_url}: last read ${ago(inst.last_ok)}, last tried ${ago(inst.last_try)}${inst.failures ? `, ${inst.failures} failures in a row` : ''}.`));
      if (inst.last_error) card.append(el('p', 'message is-error', inst.last_error));
      if (inst.problems && inst.problems.length) {
        const list = el('ul', 'note');
        for (const problem of inst.problems) list.append(el('li', null, `Left out: ${problem}`));
        card.append(list);
      }
      const rows = el('ul', 'rows');
      for (const ev of inst.events) rows.append(hubEvent(inst, ev));
      if (!inst.events.length) rows.append(el('li', 'note', inst.listed === false ? 'Nothing: they took their consent back.' : 'No upcoming events offered.'));
      card.append(rows);
      const actions = el('div', 'actions');
      actions.append(hubButton('Read it now', '', () => api(`/hub/instances/${encodeURIComponent(inst.id)}/refresh`, { method: 'POST' })));
      const remove = el('button', 'press is-small is-danger', 'Take off the list');
      remove.type = 'button';
      twice(remove, 'Click again: its events go too', async () => {
        renderHub((await api(`/hub/instances/${encodeURIComponent(inst.id)}`, { method: 'DELETE' })).hub);
      });
      actions.append(remove);
      card.append(actions);
      host.append(card);
    }
  }

  async function loadHub() {
    try {
      renderHub(await api('/hub'));
    } catch (problem) {
      $('hub-instances').textContent = problem.message;
    }
  }

  $('hub-add-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const message = $('hub-add-message');
    say(message, 'Reading it ...');
    try {
      const data = await api('/hub/instances', { method: 'POST', body: { base_url: form.base_url.value.trim() } });
      const r = data.result || {};
      say(message, r.outcome === 'failed' ? `Added, but reading failed: ${r.error}` : r.outcome === 'not listed' ? 'Added. They have not agreed to be listed yet.' : `Added and read: ${r.new || 0} events wait for you.`, r.outcome === 'failed' ? 'error' : 'ok');
      form.reset();
      renderHub(data.hub);
    } catch (problem) {
      say(message, problem.message, 'error');
    }
  });

  function passwordForm(formId, messageId, role) {
    $(formId).addEventListener('submit', async (event) => {
      event.preventDefault();
      const f = event.currentTarget;
      const message = $(messageId);
      if (f.password.value !== f.again.value) {
        say(message, 'The two passwords differ.', 'error');
        return;
      }
      try {
        await api('/password', { method: 'POST', body: { role, password: f.password.value } });
        f.reset();
        say(message, role === 'admin' ? 'Changed. Log in again with the new one.' : 'Set. Give it to your furcasters.', 'ok');
        if (role === 'admin') setTimeout(() => showLogin({ password_set: true }), 1500);
        else loadFurcasters();
      } catch (problem) {
        say(message, problem.message, 'error');
      }
    });
  }
  passwordForm('furcaster-password-form', 'furcaster-password-message', 'furcaster');
  passwordForm('admin-password-form', 'admin-password-message', 'admin');

  twice($('furcaster-close'), 'Click again: no furcaster can log in', async () => {
    await api('/password', { method: 'POST', body: { role: 'furcaster', password: '' } });
    loadFurcasters();
  });

  /* ------------------------------------------------------------ start */

  (async function boot() {
    try {
      const session = await api('/session');
      applySite(session.site);
      if (session.role === 'admin') showApp();
      else showLogin(session);
    } catch (problem) {
      showLogin({ password_set: true });
      say($('login-error'), problem.message, 'error');
    }
  })();
})();
