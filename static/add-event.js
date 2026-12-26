/* Add your event (2026-12-22, app/applications.py).

   The form, then the request's own page: after sending, the address gets
   "#<id>.<key>". The fragment never goes to the server, so the key is in no
   log; it is sent as the X-Application-Key header. The same address brings
   the applicant back to their request: its state, and how to show that the
   website is theirs (a file or a DNS record), with a Check button.

   Words: static/i18n.js (apply.*), English and German; the flag in the top
   bar switches (nav.js, data-plain) and "fw:lang" tells this file. What the
   server says (a refused field, what a check found) stays in English.

   Cloudflare Turnstile: when the site has a key (/api/applications/ticket
   names it), the check sits above the button and its token goes with the
   form. The map: OpenStreetMap's tiles, one click puts the pin. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const I18N = window.EFW_I18N;
  const T = (key, vars) => (I18N ? I18N.T(key, vars) : key);
  const form = $('apply-form');
  let ticket = '';
  let pin = null;
  let place = null;
  let mine = null; // { id, key }
  let shown = null; // the request on show, redrawn in the other language
  let turnstile = { key: '', widget: null, token: '' };

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `apply-message${kind ? ` is-${kind}` : ''}`;
  }

  /** A sentence with a {name} that is a node (code, bold), not text. */
  function fill(node, key, parts) {
    node.textContent = '';
    const text = T(key);
    const pieces = text.split(/(\{[a-z]+\})/);
    for (const piece of pieces) {
      const name = /^\{([a-z]+)\}$/.exec(piece);
      if (name && parts[name[1]]) node.append(parts[name[1]]);
      else if (piece) node.append(document.createTextNode(piece));
    }
  }

  function code(text, tag) {
    const node = document.createElement(tag || 'code');
    node.textContent = text;
    return node;
  }

  async function call(path, options) {
    const opts = options || {};
    const headers = { 'X-FW-Request': '1' };
    if (opts.body) headers['Content-Type'] = 'application/json';
    if (mine) headers['X-Application-Key'] = mine.key;
    const response = await fetch(path, {
      method: opts.method || 'GET', headers, credentials: 'same-origin',
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok) {
      let text = T('apply.failed', { status: response.status });
      if (data && typeof data.detail === 'string') text = data.detail;
      else if (data && Array.isArray(data.detail)) text = T('apply.fieldsWrong');
      throw new Error(text);
    }
    return data;
  }

  /* ---------- words ---------- */

  function words() {
    if (I18N) I18N.apply();
    for (const node of document.querySelectorAll('[data-i18n-ph]')) node.placeholder = T(node.dataset.i18nPh);
    document.title = `${T('apply.title')} – Weatherfur`;
    if (place) showPin();
    if (shown) show(shown.app, shown.fresh);
  }
  document.addEventListener('fw:lang', words);

  /* ---------- the map ---------- */

  function startMap() {
    if (!window.L) return;
    const map = L.map('apply-map', { worldCopyJump: true });
    FW_MAPFENCE.world(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    map.setView([50, 10], 4);
    const icon = L.divIcon({ className: 'place-pin', iconSize: [22, 30], iconAnchor: [11, 30], html: '<span></span>' });
    map.on('click', (event) => {
      place = { lat: event.latlng.lat, lon: event.latlng.lng };
      if (!pin) {
        pin = L.marker(event.latlng, { draggable: true, icon }).addTo(map);
        pin.on('dragend', () => { const at = pin.getLatLng(); place = { lat: at.lat, lon: at.lng }; showPin(); });
      } else pin.setLatLng(event.latlng);
      showPin();
    });
  }

  function showPin() {
    const node = $('apply-pin');
    node.removeAttribute('data-i18n');
    node.textContent = T('apply.pinAt', { at: `${place.lat.toFixed(4)}, ${place.lon.toFixed(4)}` });
    node.classList.add('is-set');
  }

  /* ---------- Turnstile ---------- */

  function startTurnstile(key) {
    turnstile.key = key;
    const box = $('apply-turnstile');
    box.hidden = false;
    window.fwTurnstileReady = () => {
      turnstile.widget = window.turnstile.render(box, {
        sitekey: key,
        action: 'add-event',
        language: I18N && I18N.getLang() === 'de' ? 'de' : 'en',
        callback: (token) => { turnstile.token = token; },
        'expired-callback': () => { turnstile.token = ''; },
        'error-callback': () => { turnstile.token = ''; },
      });
    };
    const script = document.createElement('script');
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=fwTurnstileReady';
    script.async = true;
    script.defer = true;
    document.head.append(script);
  }

  function resetTurnstile() {
    turnstile.token = '';
    if (window.turnstile && turnstile.widget !== null) window.turnstile.reset(turnstile.widget);
  }

  /* ---------- sending ---------- */

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = $('apply-message');
    const f = form.elements;
    if (!f.name.value.trim()) return say(message, T('apply.needName'), 'error');
    if (!f.start.value || !f.end.value) return say(message, T('apply.needDates'), 'error');
    if (!place) return say(message, T('apply.needPin'), 'error');
    if (!/^https:\/\//i.test(f.website.value.trim())) return say(message, T('apply.needWebsite'), 'error');
    if (turnstile.key && !turnstile.token) return say(message, T('apply.needCheck'), 'error');
    const body = {
      ticket, fax: f.fax.value, turnstile: turnstile.token, name: f.name.value.trim(), kind: f.kind.value,
      start: f.start.value, end: f.end.value, venue: f.venue.value.trim(), city: f.city.value.trim(),
      latitude: Number(place.lat.toFixed(5)), longitude: Number(place.lon.toFixed(5)),
      website: f.website.value.trim(), email: f.email.value.trim(),
      discord_guild: f.discord_guild.value.trim(), discord_role: f.discord_role.value.trim(), note: f.note.value.trim(),
    };
    $('apply-send').disabled = true;
    say(message, T('apply.sending'));
    try {
      const answer = await call('/api/applications', { method: 'POST', body });
      mine = { id: answer.id, key: answer.key };
      history.replaceState(null, '', `#${answer.id}.${answer.key}`);
      form.hidden = true;
      show(answer.application, true);
      window.scrollTo(0, 0);
    } catch (problem) {
      say(message, problem.message, 'error');
      $('apply-send').disabled = false;
      resetTurnstile();
    }
    return undefined;
  });

  /* ---------- the request's own page ---------- */

  const STATES = { approved: 'apply.approved', declined: 'apply.declined', withdrawn: 'apply.withdrawn', expired: 'apply.expired' };

  function show(app, fresh) {
    shown = { app, fresh };
    $('apply-status').hidden = false;
    const title = $('st-title');
    title.removeAttribute('data-i18n');
    title.textContent = fresh ? T('apply.sent') : app.name;
    const state = $('st-state');
    const proof = app.proof || {};
    state.textContent = '';
    if (app.status === 'open') {
      state.textContent = T(proof.ok ? 'apply.waitingProof' : 'apply.waiting');
    } else {
      state.textContent = STATES[app.status] ? T(STATES[app.status]) : app.status;
      if (app.status === 'approved' && app.event) {
        const link = document.createElement('a');
        link.href = `/e/${encodeURIComponent(app.event)}`;
        link.textContent = ` ${T('apply.openPage')}`;
        state.append(link);
      }
      if (app.status === 'declined' && app.decided_note) state.append(document.createTextNode(` ${app.decided_note}`));
    }
    $('st-keep').hidden = app.status !== 'open';
    $('st-proof').hidden = app.status !== 'open' || !app.how;
    if (app.how) {
      fill($('st-lead'), 'apply.proofLead', { domain: code(app.domain, 'b') });
      fill($('st-file-lead'), 'apply.fileLead', { url: code(app.how.file_url) });
      $('st-file').textContent = app.how.file;
      fill($('st-dns'), 'apply.dnsLead', { name: code(app.how.dns_name), value: code(app.how.dns_value) });
    }
    if (app.status === 'open' && proof.at && !proof.ok) say($('st-message'), T('apply.notFound', { detail: proof.detail }), 'error');
    else if (proof.ok && app.status === 'open') say($('st-message'), T('apply.found'), 'ok');
  }

  $('st-check').addEventListener('click', async () => {
    const button = $('st-check');
    button.disabled = true;
    say($('st-message'), T('apply.checking'));
    try {
      show(await call(`/api/applications/${mine.id}/check`, { method: 'POST' }));
    } catch (problem) {
      say($('st-message'), problem.message, 'error');
    }
    button.disabled = false;
  });

  $('st-withdraw').addEventListener('click', async () => {
    if (!window.confirm(T('apply.withdrawAsk'))) return;
    try {
      show(await call(`/api/applications/${mine.id}/withdraw`, { method: 'POST' }));
    } catch (problem) {
      say($('st-message'), problem.message, 'error');
    }
  });

  $('st-copy').addEventListener('click', () => {
    if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(() => { $('st-copy').textContent = T('apply.copied'); }, () => {});
  });

  /* ---------- start ---------- */

  async function start() {
    words();
    const found = /^#(a[0-9a-f]{6,20})\.([A-Za-z0-9_-]{10,80})$/.exec(location.hash);
    if (found) {
      mine = { id: found[1], key: found[2] };
      form.hidden = true;
      try {
        show(await call(`/api/applications/${mine.id}`));
      } catch (problem) {
        $('apply-status').hidden = false;
        $('st-title').removeAttribute('data-i18n');
        $('st-title').textContent = T('apply.notFoundTitle');
        $('st-state').textContent = T('apply.notFoundText');
        $('st-keep').hidden = true;
        $('st-proof').hidden = true;
      }
      return;
    }
    startMap();
    try {
      const data = await call('/api/applications/ticket');
      ticket = data.ticket;
      if (data.turnstile) startTurnstile(data.turnstile);
    } catch (problem) {
      say($('apply-message'), T('apply.cannotSend'), 'error');
      $('apply-send').disabled = true;
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
