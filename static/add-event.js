/* Add your event (2026-12-22, app/applications.py).

   The form, then the request's own page: after sending, the address gets
   "#<id>.<key>". The fragment never goes to the server, so the key is in no
   log; it is sent as the X-Application-Key header. The same address brings
   the applicant back to their request: its state, what they sent, and how to
   show that the website is theirs (a file or a DNS record), with a Check
   button. Until the request is decided the same form changes it (edit,
   2026-12-28). The link in the email (app/letters.py) is this address.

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
  let map = null;
  let editing = false; // the form changes the request instead of sending one
  let live = false; // ... of an event that is online already: a suggestion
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
    relabel($('apply-title'), mine ? 'apply.titleMine' : 'apply.title');
    $('apply-tagline').hidden = Boolean(mine);
    document.title = `${$('apply-title').textContent} – Weatherfur`;
    if (mailBy) emailNote(true, mailBy);
    if (place) showPin();
    if (shown) show(shown.app, shown.fresh);
  }
  document.addEventListener('fw:lang', words);

  /* ---------- a field that needs another look ---------- */

  function clearWrong() {
    for (const node of form.querySelectorAll('.apply-wrong')) node.remove();
    for (const node of form.querySelectorAll('[aria-invalid]')) node.removeAttribute('aria-invalid');
  }

  /** Say it at the field itself, and go there. */
  function wrong(input, key) {
    const text = code(T(key), 'span');
    text.className = 'apply-wrong';
    text.setAttribute('role', 'alert');
    input.setAttribute('aria-invalid', 'true');
    input.after(text);
    input.scrollIntoView({ block: 'center' });
    input.focus({ preventScroll: true });
  }

  form.addEventListener('input', clearWrong);
  // Most furwalks and meets are one day: the last day follows the first.
  form.elements.start.addEventListener('change', () => {
    const f = form.elements;
    if (f.start.value && (!f.end.value || f.end.value < f.start.value)) f.end.value = f.start.value;
  });

  /* ---------- the map ---------- */

  function startMap() {
    if (!window.L) return;
    map = L.map('apply-map', { worldCopyJump: true });
    FW_MAPFENCE.world(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    map.setView([50, 10], 4);
    map.on('click', (event) => setPin(event.latlng.lat, event.latlng.lng));
  }

  function setPin(lat, lon) {
    place = { lat, lon };
    showPin();
    clearWrong();
    if (!map) return;
    if (!pin) {
      const icon = L.divIcon({ className: 'place-pin', iconSize: [22, 30], iconAnchor: [11, 30], html: '<span></span>' });
      pin = L.marker([lat, lon], { draggable: true, icon }).addTo(map);
      pin.on('dragend', () => { const at = pin.getLatLng(); place = { lat: at.lat, lon: at.lng }; showPin(); });
    } else pin.setLatLng([lat, lon]);
  }

  function showPin() {
    const node = $('apply-pin');
    node.removeAttribute('data-i18n');
    node.textContent = T('apply.pinAt');
    node.classList.add('is-set');
  }

  /** The venue by its name or address: asked once, on the button or Enter
      (OpenStreetMap allows no search while typing). */
  async function find() {
    const words = $('apply-find').value.trim();
    const box = $('apply-found');
    if (words.length < 3) return $('apply-find').focus();
    $('apply-find-go').disabled = true;
    box.hidden = false;
    box.textContent = T('apply.finding');
    try {
      const { places } = await call(`/api/applications/places?q=${encodeURIComponent(words)}`);
      box.textContent = places.length ? '' : T('apply.findNone');
      if (places.length === 1) take(places[0]);
      else box.append(...places.map((found) => {
        const button = code(found.label, 'button');
        button.type = 'button';
        button.addEventListener('click', () => take(found));
        return button;
      }));
    } catch (problem) {
      box.textContent = problem.message;
    }
    $('apply-find-go').disabled = false;
    return undefined;
  }

  function take(found) {
    $('apply-found').hidden = true;
    form.elements.venue.value = found.venue || form.elements.venue.value;
    form.elements.city.value = found.city || form.elements.city.value;
    setPin(found.latitude, found.longitude);
    clearWrong();
    if (map) map.setView([found.latitude, found.longitude], 16);
  }

  $('apply-find-go').addEventListener('click', find);
  $('apply-find').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    event.preventDefault(); // it would send the form
    find();
  });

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
    clearWrong();
    say(message, '');
    if (!f.name.value.trim()) return wrong(f.name, 'apply.needName');
    if (!f.start.value) return wrong(f.start, 'apply.needDates');
    if (!f.end.value) return wrong(f.end, 'apply.needDates');
    if (f.end.value < f.start.value) return wrong(f.end, 'apply.needOrder');
    if (!place) return wrong($('apply-find'), 'apply.needPin');
    if (!live && !/^\S+@\S+\.\S+$/.test(f.email.value.trim())) return wrong(f.email, 'apply.needEmail');
    if (/^(?!https:)[a-z]+:/i.test(f.website.value.trim())) return wrong(f.website, 'apply.needWebsite');
    if (FW_DISCORD.problem()) {
      $('apply-more').open = true;
      return wrong($('discord-pick'), FW_DISCORD.problem());
    }
    if (!editing && turnstile.key && !turnstile.token) return say(message, T('apply.needCheck'), 'error');
    const body = {
      lang: I18N ? I18N.getLang() : 'en', name: f.name.value.trim(), kind: f.kind.value,
      start: f.start.value, end: f.end.value, venue: f.venue.value.trim(), city: f.city.value.trim(),
      latitude: Number(place.lat.toFixed(5)), longitude: Number(place.lon.toFixed(5)),
      website: f.website.value.trim(), email: f.email.value.trim(),
      note: f.note.value.trim(),
    };
    Object.assign(body, FW_DISCORD.body());
    $('apply-send').disabled = true;
    say(message, T(editing ? 'apply.saving' : 'apply.sending'));
    if (editing) {
      try {
        const app = await call(`/api/applications/${mine.id}/edit`, { method: 'POST', body });
        stopEdit();
        show(app);
        if (!live) say($('st-saved'), T('apply.saved'), 'ok');
        window.scrollTo(0, 0);
      } catch (problem) {
        say(message, problem.message, 'error');
      }
      $('apply-send').disabled = false;
      return undefined;
    }
    Object.assign(body, { ticket, fax: f.fax.value, turnstile: turnstile.token });
    try {
      const answer = await call('/api/applications', { method: 'POST', body });
      mine = { id: answer.id, key: answer.key };
      history.replaceState(null, '', `#${answer.id}.${answer.key}`);
      words();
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

  /* ---------- changing it ---------- */

  function relabel(node, key) {
    node.dataset.i18n = key;
    node.textContent = T(key);
  }

  /** What happens to the address, and who carries the letters. */
  let mailBy = '';
  function emailNote(can, by) {
    mailBy = can ? by : '';
    const node = $('apply-email-note');
    node.removeAttribute('data-i18n');
    node.textContent = T(mailBy ? 'apply.emailMail' : 'apply.emailNote', { by: mailBy });
  }

  async function startEdit() {
    const button = $('st-change');
    button.disabled = true;
    say($('st-saved'), '');
    try {
      const sent = await call(`/api/applications/${mine.id}/details`);
      const f = form.elements;
      for (const name of ['name', 'kind', 'start', 'end', 'venue', 'city', 'website', 'email', 'discord_guild', 'discord_role', 'note']) f[name].value = sent[name] || '';
      FW_DISCORD.init(sent.discord_connect);
      FW_DISCORD.set(sent);
      editing = true;
      live = Boolean(sent.live);
      // An event online: no address is kept, and who logs in to the desk is
      // not changed from here.
      $('apply-live-note').hidden = !live;
      $('apply-email-row').hidden = live;
      $('apply-more').hidden = live;
      $('apply-status').hidden = true;
      $('apply-turnstile').hidden = true;
      $('apply-cancel').hidden = false;
      $('apply-send').disabled = false;
      $('apply-more').open = Boolean(sent.discord_guild);
      say($('apply-message'), '');
      relabel($('apply-send'), live ? 'apply.suggestSend' : 'apply.save');
      relabel($('apply-website-note'), 'apply.websiteChange');
      emailNote(sent.can_mail, sent.mail_by);
      form.hidden = false;
      // Leaflet measures its box: only now does it have one.
      if (!map) startMap();
      if (map) {
        map.invalidateSize();
        map.setView([sent.latitude, sent.longitude], 15);
      }
      setPin(sent.latitude, sent.longitude);
      window.scrollTo(0, 0);
      f.name.focus({ preventScroll: true });
    } catch (problem) {
      say($('st-saved'), problem.message, 'error');
    }
    button.disabled = false;
  }

  function stopEdit() {
    editing = false;
    form.hidden = true;
    $('apply-status').hidden = false;
  }

  $('st-change').addEventListener('click', startEdit);
  $('apply-cancel').addEventListener('click', () => { stopEdit(); window.scrollTo(0, 0); });

  /** What they sent, in three lines; of a change only what is new. */
  function details(node, app) {
    const day = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString(I18N ? I18N.locale() : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    const when = !app.start ? '' : app.start === app.end ? day(app.start) : `${day(app.start)} – ${day(app.end)}`;
    const where = [app.venue, app.city].filter(Boolean).join(', ');
    const kind = app.asks && app.kind ? T(`apply.kind.${app.kind}`) : '';
    const pinned = app.asks && app.latitude !== undefined ? T('apply.pinMoved') : '';
    node.replaceChildren(...[
      ...(app.name ? [code(app.name, 'b')] : []),
      ...[kind, when, where, pinned, app.website].filter(Boolean).map((text) => code(text, 'span')),
    ]);
  }

  /* ---------- a lost link ---------- */

  function askForLink(shownNow) {
    $('lost-form').hidden = !shownNow;
    $('apply-again').hidden = shownNow;
  }

  $('lost-open').addEventListener('click', () => { askForLink(true); $('lost-email').focus(); });

  $('lost-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const email = $('lost-email').value.trim();
    if (!/^\S+@\S+\.\S+$/.test(email)) return say($('lost-message'), T('apply.lostNeed'), 'error');
    $('lost-send').disabled = true;
    try {
      await call('/api/applications/link', { method: 'POST', body: { email, lang: I18N ? I18N.getLang() : 'en' } });
      say($('lost-message'), T('apply.lostSent'), 'ok');
    } catch (problem) {
      say($('lost-message'), problem.message, 'error');
    }
    $('lost-send').disabled = false;
    return undefined;
  });

  $('st-renew').addEventListener('click', async () => {
    if (!window.confirm(T('apply.renewAsk'))) return;
    try {
      const answer = await call(`/api/applications/${mine.id}/renew`, { method: 'POST' });
      mine.key = answer.key;
      history.replaceState(null, '', `#${mine.id}.${mine.key}`);
      relabel($('st-copy'), 'apply.copy');
      show(answer.application);
      say($('st-saved'), T('apply.renewed'), 'ok');
    } catch (problem) {
      say($('st-saved'), problem.message, 'error');
    }
  });

  /* ---------- the request's own page ---------- */

  const STATES = { approved: 'apply.approved', declined: 'apply.declined', withdrawn: 'apply.withdrawn', expired: 'apply.expired' };

  function show(app, fresh) {
    shown = { app, fresh };
    $('apply-again').hidden = true;
    $('lost-form').hidden = true;
    $('apply-status').hidden = editing; // another language while the form is open
    const title = $('st-title');
    title.removeAttribute('data-i18n');
    title.textContent = fresh ? T('apply.sent') : app.name;
    const state = $('st-state');
    const proof = app.proof || {};
    state.textContent = '';
    if (app.status === 'open') {
      const mailed = app.mail === 'sent' || app.mail === 'sending';
      state.textContent = T(mailed ? 'apply.waitingMail' : proof.ok ? 'apply.waitingProof' : 'apply.waiting');
    } else {
      state.textContent = STATES[app.status] ? T(STATES[app.status]) : app.status;
      if (app.status === 'approved' && app.pending) state.textContent = T('apply.waitingChange');
      else if (app.last && app.last.state === 'accepted') state.textContent = T('apply.accepted');
      else if (app.last && app.last.state === 'refused') state.textContent = `${T('apply.refused')}${app.last.note ? ` ${app.last.note}` : ''}`;
      else if (app.status === 'approved' && !app.editable) state.textContent = T('apply.over');
      if (app.status === 'approved' && app.event) {
        const link = document.createElement('a');
        link.href = `/e/${encodeURIComponent(app.event)}`;
        link.textContent = ` ${T('apply.openPage')}`;
        state.append(link);
      }
      if (app.status === 'declined' && app.decided_note) state.append(document.createTextNode(` ${app.decided_note}`));
    }
    const online = app.status === 'approved';
    $('st-keep').hidden = !app.editable;
    const mailed = app.mail === 'sent' || app.mail === 'sending';
    relabel($('st-keep-words'), online ? 'apply.keepLive' : mailed ? 'apply.mailed' : 'apply.keep');
    if (app.again) $('st-keep-words').append(` ${T('apply.again')}`);
    if (app.mail === 'failed') $('st-keep-words').prepend(`${T('apply.mailFailed')} `);
    $('st-yours').hidden = !app.editable;
    relabel($('st-yours-title'), online ? 'apply.yourPage' : 'apply.yours');
    relabel($('st-change'), online ? 'apply.changeEvent' : 'apply.change');
    relabel($('st-withdraw'), online ? 'apply.takeBack' : 'apply.withdraw');
    $('st-withdraw').hidden = online && !app.pending;
    details($('st-details'), app);
    $('st-asked').hidden = !app.pending;
    if (app.pending) {
      // A new first day alone still reads as a span of days.
      const days = app.pending.start || app.pending.end ? { start: app.pending.start || app.start, end: app.pending.end || app.end } : {};
      details($('st-asked-details'), Object.assign({ asks: true }, app.pending, days));
    }
    $('st-proof').hidden = !app.how;
    if (app.how) {
      fill($('st-lead'), 'apply.proofLead', { domain: code(app.domain, 'b') });
      fill($('st-file-lead'), 'apply.fileLead', { url: code(app.how.file_url) });
      $('st-file').textContent = app.how.file;
      fill($('st-dns'), 'apply.dnsLead', { name: code(app.how.dns_name), value: code(app.how.dns_value) });
    }
    // A new website of a live event: its tick goes unless this is done.
    if (app.how && (proof.at || online)) $('st-proof').open = true;
    if (app.how && proof.at && !proof.ok) say($('st-message'), T('apply.notFound', { detail: proof.detail }), 'error');
    else if (proof.ok && app.how) say($('st-message'), T('apply.found'), 'ok');
    else say($('st-message'), '');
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
    if (!window.confirm(T(shown && shown.app.status === 'approved' ? 'apply.takeBackAsk' : 'apply.withdrawAsk'))) return;
    try {
      show(await call(`/api/applications/${mine.id}/withdraw`, { method: 'POST' }));
    } catch (problem) {
      say($('st-saved'), problem.message, 'error');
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
      words();
      try {
        show(await call(`/api/applications/${mine.id}`));
      } catch (problem) {
        $('apply-status').hidden = false;
        $('st-title').removeAttribute('data-i18n');
        $('st-title').textContent = T('apply.notFoundTitle');
        $('st-state').textContent = T('apply.notFoundText');
        $('st-keep').hidden = true;
        $('st-yours').hidden = true;
        $('st-proof').hidden = true;
        // Not a dead end: the address brings a new link.
        call('/api/applications/ticket').then((data) => {
          if (!data.mail) return;
          $('apply-status').after($('lost-form'));
          askForLink(true);
        }, () => {});
      }
      return;
    }
    startMap();
    try {
      const data = await call('/api/applications/ticket');
      ticket = data.ticket;
      if (data.turnstile) startTurnstile(data.turnstile);
      FW_DISCORD.init(data.discord);
      emailNote(data.mail, data.mail_by);
      $('apply-again').hidden = !data.mail;
    } catch (problem) {
      say($('apply-message'), T('apply.cannotSend'), 'error');
      $('apply-send').disabled = true;
    }
  }
  // The link from the email, opened over this very page: only the fragment
  // changes, and the browser would not load anything.
  window.addEventListener('hashchange', () => location.reload());
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
