/* The admin's core (clean round 2026-12-13; was the first part of admin.js).

   What every section of /admin shares, in one object, window.FW_ADMIN:
     - small helpers ($, el, api, say, twice, tag, info, the date words),
     - logging in and out,
     - the sections: each admin-*.js file calls FW_ADMIN.section(name, hooks)
       and this file shows one at a time from the sidebar (#tabs),
     - the "Leave without saving?" dialog,
     - the base maps every Leaflet map in the admin starts from.

   A section's hooks: show() when it opens, hide() when another one does,
   unsaved() a sentence when it holds unsaved work ('' when not), drop() to
   let that work go, and shares: a name two sections give when they keep one
   save between them (Forecast models and Model maps).

   Reads and writes /admin/api (app/admin.py). Every write carries the header
   X-FW-Request: 1, which app/auth.py requires: a page on another site cannot
   send it. English only for now. ES2018 (tests/test_frontend_syntax.py). */
window.FW_ADMIN = (function () {
  'use strict';

  const A = {};

  /* ------------------------------------------------------------ small helpers */

  const $ = (id) => document.getElementById(id);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const has = (object, key) => Object.prototype.hasOwnProperty.call(object, key);

  function detail(data, status) {
    if (data && typeof data.detail === 'string') return data.detail;
    if (data && Array.isArray(data.detail)) {
      return data.detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ');
    }
    return `The server answered ${status}`;
  }

  /** The admin API: JSON in and out; a 401 anywhere means "log in again". */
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

  /** A message line: shown with its text, hidden without one. */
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

  /** A small status label: "On now", "Sample", "Beta". */
  function tag(text, kind) {
    return el('span', `tag${kind ? ` ${kind}` : ''}`, text);
  }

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

  /* ------------------------------------------------------------ dates and numbers */

  const when = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
  const whenTime = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const number = new Intl.NumberFormat('en-GB');
  const kb = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} kB`);

  /** Megabytes in words: "740 kB", "3.2 MB", "18 GB". */
  function mb(value) {
    if (value === undefined || value === null) return '';
    if (value >= 1024) return `${(value / 1024).toFixed(value >= 10240 ? 0 : 1)} GB`;
    if (value >= 10) return `${Math.round(value)} MB`;
    if (value >= 1) return `${value.toFixed(1)} MB`;
    if (!value) return '0';
    return `${Math.max(1, Math.round(value * 1024))} kB`;
  }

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

  /** "Eurofurence 31" -> "eurofurence-31": the part of a link after /e/. */
  function slugify(text) {
    const swaps = { ä: 'ae', ö: 'oe', ü: 'ue', ß: 'ss', Ä: 'ae', Ö: 'oe', Ü: 'ue', æ: 'ae', ø: 'o', å: 'a', ł: 'l', Ł: 'l' };
    let out = String(text || '').replace(/[äöüßÄÖÜæøåłŁ]/g, (c) => swaps[c] || c);
    if (out.normalize) out = out.normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
    return out.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48).replace(/-+$/, '');
  }

  /* ------------------------------------------------------------ the instance */

  // Its name and public address, from /session and /events.
  A.site = { name: 'Weatherfur', public_url: '', home_event: null };

  function applySite(info) {
    if (info) A.site = info;
  }

  /** "https://weatherfur.org": the address links are copied with. */
  const publicBase = () => (A.site.public_url || location.origin).replace(/\/+$/, '');

  /* ------------------------------------------------------------ the maps (Leaflet) */

  // The basemap the server names (basemap.de by default), from /events.
  A.basemap = null;
  const GERMANY_BOX = [[47.2, 5.8], [55.1, 15.1]];

  /** Europe's outlines, OpenStreetMap, and basemap.de (added in Germany only). */
  function baseLayers(target) {
    if (window.FW_EUROPE) FW_EUROPE.addTo(target, { cities: true });
    const base = A.basemap || {};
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

  function germanBasemap(target, german) {
    const layer = target && target.fwBasemap;
    if (!layer) return;
    if (german && !target.hasLayer(layer)) layer.addTo(target);
    if (!german && target.hasLayer(layer)) target.removeLayer(layer);
  }

  const pinIcon = () => L.divIcon({ className: 'place-pin', iconSize: [22, 30], iconAnchor: [11, 30], html: '<span></span>' });

  /* ------------------------------------------------------------ leaving unsaved work */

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

  /* ------------------------------------------------------------ the sections */

  const sections = {};
  let current = '';

  /** Called by each admin-*.js file: see the hooks at the top. */
  function section(name, hooks) {
    sections[name] = hooks || {};
  }

  /** Show one section, hide the rest, and keep its name in the address. */
  function show(name) {
    const hooks = sections[name] || {};
    for (const button of document.querySelectorAll('#tabs [data-tab]')) {
      const on = button.dataset.tab === name;
      button.classList.toggle('active', on);
      if (on) {
        button.setAttribute('aria-current', 'page');
        // On a phone the sections are a row that slides: bring this one in.
        const row = button.parentElement;
        if (row.scrollWidth > row.clientWidth) row.scrollLeft = button.offsetLeft - (row.clientWidth - button.offsetWidth) / 2;
      }
      else button.removeAttribute('aria-current');
    }
    for (const node of document.querySelectorAll('.adm-sec')) node.hidden = node.id !== `tab-${name}`;
    const was = current;
    current = name;
    if (was && was !== name && sections[was] && sections[was].hide) sections[was].hide();
    if (hooks.show) hooks.show(was);
    if (was && was !== name) window.scrollTo(0, 0);
    keepAddress(name);
  }

  /** The address shows the section, so a reload or a bookmark comes back to it. */
  function keepAddress(name) {
    try {
      history.replaceState(null, '', name === 'events' ? '/admin' : `/admin#${name}`);
    } catch (error) {
      /* fine */
    }
  }

  /** The sidebar: asks first when the section being left has unsaved work. */
  async function go(name) {
    if (name === current) return;
    const from = sections[current] || {};
    const to = sections[name] || {};
    // Moving between two sections with one save loses nothing.
    const between = Boolean(from.shares) && from.shares === to.shares;
    const what = between || !from.unsaved ? '' : from.unsaved();
    if (what && !(await askLeave(what))) {
      keepAddress(current);
      return;
    }
    if (what && from.drop) from.drop();
    show(name);
  }

  for (const button of document.querySelectorAll('#tabs [data-tab]')) {
    button.addEventListener('click', () => go(button.dataset.tab));
  }

  /** The section the address asks for ("" when it names none). */
  function fromAddress() {
    return location.hash.replace('#', '');
  }

  // A link to "#models" or a typed "/admin#feedback" opens that section too.
  window.addEventListener('hashchange', () => {
    const wanted = fromAddress() || 'events';
    if (sections[wanted] && !$('app-view').hidden) go(wanted);
  });

  // Closing the page: the browser asks when the section on screen, or an
  // event left open in the editor, has changes that are not saved.
  window.addEventListener('beforeunload', (event) => {
    const here = sections[current] || {};
    const events = sections.events || {};
    if ((here.unsaved && here.unsaved()) || (events.unsaved && events.unsaved())) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  /** The little number beside a sidebar entry; empty hides it. */
  function count(name, value) {
    const node = $(`nav-count-${name}`);
    if (node) node.textContent = value ? String(value) : '';
  }

  /* ------------------------------------------------------------ passwords */

  /** A "new password, again" form for a role: the admin's own (System) or
      the furcasters' (Furcasters). after() runs once it is set. */
  function passwordForm(formId, messageId, role, after) {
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
        if (after) after();
      } catch (problem) {
        say(message, problem.message, 'error');
      }
    });
  }

  /* ------------------------------------------------------------ logging in */

  let setupMode = false;
  let discordLogin = false;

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
    // Discord (app/discord.py): the Admin role logs in without the password.
    if ('discord' in session) discordLogin = Boolean(session.discord);
    $('login-discord').hidden = !discordLogin;
    if (!session.password_set && !session.can_setup) {
      $('login-lead').textContent = 'There is no admin password yet. Set one on the server: docker compose exec <service> python -m app.cli password admin';
      $('login-button').disabled = true;
    } else {
      $('login-lead').textContent = setupMode
        ? `No admin password yet. Choose one, at least ${session.min_length || 10} characters. It is kept as a hash in the data directory, never as it is.`
        : discordLogin
          ? "Log in with Discord if you have the Admin role, or with this instance's admin password."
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

  function showApp() {
    $('login-view').hidden = true;
    $('app-view').hidden = false;
    $('logout').hidden = false;
    // The Hub entry only on a hub (hub.enabled): /hub answers 404 elsewhere.
    fetch('/admin/api/hub', { credentials: 'same-origin' }).then((r) => {
      $('hub-tab').hidden = !r.ok;
    }, () => {});
    // The sidebar's counts, whatever section opens first.
    for (const name of Object.keys(sections)) {
      if (sections[name].counts) sections[name].counts();
    }
    const wanted = fromAddress();
    if (sections[wanted]) {
      show(wanted);
      return;
    }
    // A new instance starts with its area and models.
    api('/instance/health').then((h) => show(h.models && h.models.length ? 'events' : 'models'), () => show('events'));
  }

  /* ------------------------------------------------------------ start */

  // Every section script has registered by the time the page is parsed.
  document.addEventListener('DOMContentLoaded', async () => {
    try {
      const session = await api('/session');
      applySite(session.site);
      if (session.role === 'admin') showApp();
      else showLogin(session);
    } catch (problem) {
      showLogin({ password_set: true });
      say($('login-error'), problem.message, 'error');
    }
  });

  return Object.assign(A, {
    $, el, clone, has, api, say, twice, tag, info,
    when, whenTime, number, kb, mb, dayParts, dayRange, daysBetween, slugify,
    applySite, publicBase, baseLayers, germanBasemap, pinIcon,
    askLeave, section, show, count, showLogin, passwordForm,
  });
})();
