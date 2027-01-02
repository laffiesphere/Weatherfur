/* Add your event (2026-12-22, app/signup/applications.py).

   The form. After sending, the address gets "#<id>.<key>" and the event's own
   page takes over (static/my-event.js); the same address, which is also the
   link in the email (app/signup/letters.py), brings the con back there. The fragment
   never goes to the server, so the key is in no log; it is sent as the
   X-Application-Key header.

   Words: static/i18n.js (apply.*), English and German; the flag in the top
   bar switches (nav.js, data-plain) and "fw:lang" tells this file. What the
   server says (a refused field, what a check found) stays in English.

   Cloudflare Turnstile: when the site has a key (/api/applications/ticket
   names it), the check sits above the button and its token goes with the
   form. The map: OpenStreetMap's tiles, one click puts the pin. The search
   takes a venue, an address or coordinates (static/coords.js).

   For my-event.js: FW_APPLY. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const I18N = window.EFW_I18N;
  const T = (key, vars) => (I18N ? I18N.T(key, vars) : key);
  const form = $('apply-form');
  let ticket = '';
  let pin = null;
  let place = null; // { lat, lon }
  let mine = null; // { id, key }
  let map = null;
  let turnstile = { key: '', widget: null, token: '' };

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `apply-message${kind ? ` is-${kind}` : ''}`;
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
      body: opts.file || (opts.body ? JSON.stringify(opts.body) : undefined),
    });
    if (opts.blob && response.ok) return response.blob();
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
    document.title = `${T(mine ? 'apply.titleMine' : 'apply.title')} – Weatherfur`;
    $('apply-kept').textContent = T(form.elements.keep.checked ? 'apply.keepYes' : 'apply.keepNo');
    showPin();
  }
  document.addEventListener('fw:lang', words);
  form.elements.keep.addEventListener('change', words);

  /* ---------- a field that needs another look ---------- */

  function clearWrong() {
    for (const node of form.querySelectorAll('.apply-wrong')) node.remove();
    for (const node of form.querySelectorAll('[aria-invalid]')) node.removeAttribute('aria-invalid');
  }

  /** Say it at the field itself, and go there. */
  function wrong(input, key) {
    clearWrong();
    const text = code(T(key), 'span');
    text.className = 'apply-wrong';
    text.setAttribute('role', 'alert');
    input.setAttribute('aria-invalid', 'true');
    (input.type === 'checkbox' ? input.closest('label') : input).after(text);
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

  let took = null; // told of every new spot: (place, { venue, city } or null)

  function startMap() {
    if (map || !window.L) return;
    map = L.map('apply-map', { worldCopyJump: true });
    FW_MAPFENCE.world(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    map.setView([50, 10], 4);
    map.on('click', (event) => setPin(event.latlng.lat, event.latlng.lng));
  }

  function moved(names) {
    showPin();
    clearWrong();
    if (took) took(place, names || null);
  }

  /** The pin to a spot. ``quiet``: only shown, nobody chose it just now. */
  function setPin(lat, lon, names, quiet) {
    place = { lat: Number(lat.toFixed(5)), lon: Number(lon.toFixed(5)) };
    if (quiet) showPin();
    else moved(names);
    if (!map) return;
    if (!pin) {
      const icon = L.divIcon({ className: 'place-pin', iconSize: [22, 30], iconAnchor: [11, 30], html: '<span></span>' });
      pin = L.marker([lat, lon], { draggable: true, icon }).addTo(map);
      pin.on('dragend', () => { const at = pin.getLatLng().wrap(); place = { lat: Number(at.lat.toFixed(5)), lon: Number(at.lng.toFixed(5)) }; moved(); });
    } else pin.setLatLng([lat, lon]);
  }

  function showPin() {
    $('apply-pin').textContent = place ? T('apply.pinAt', { at: `${place.lat.toFixed(5)}, ${place.lon.toFixed(5)}` }) : T('apply.noPin');
  }

  function found(text) {
    $('apply-found').hidden = !text;
    $('apply-found').textContent = text || '';
  }

  /** The venue by its name, its address or its coordinates: on the button or
      Enter (OpenStreetMap allows no search while typing). */
  async function find() {
    const input = $('apply-find');
    const typed = input.value.trim();
    if (typed.length < 3) return input.focus();
    const spot = FW_COORDS(typed);
    if (spot && spot.bad) return found(T('apply.findBad'));
    if (spot) {
      found('');
      setPin(spot.lat, spot.lon, {});
      if (map) map.setView([spot.lat, spot.lon], 16);
      // The city's name, for its field: a nicety.
      const asked = place;
      try {
        const { city } = await call(`/api/applications/place?latitude=${asked.lat}&longitude=${asked.lon}`);
        if (city && place === asked && took) took(place, { city });
      } catch (problem) { /* typed by hand then */ }
      return undefined;
    }
    $('apply-find-go').disabled = true;
    found(T('apply.finding'));
    try {
      const { places } = await call(`/api/applications/places?q=${encodeURIComponent(typed)}`);
      found(places.length ? '' : T('apply.findNone'));
      if (places.length === 1) take(places[0]);
      else if (places.length) {
        $('apply-found').hidden = false;
        $('apply-found').append(...places.map((one) => {
          const button = code(one.label, 'button');
          button.type = 'button';
          button.addEventListener('click', () => take(one));
          return button;
        }));
      }
    } catch (problem) {
      found(problem.message);
    }
    $('apply-find-go').disabled = false;
    return undefined;
  }

  function take(one) {
    found('');
    setPin(one.latitude, one.longitude, { venue: one.venue, city: one.city });
    if (map) map.setView([one.latitude, one.longitude], 16);
  }

  $('apply-find-go').addEventListener('click', find);
  $('apply-find').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    event.preventDefault(); // it would send the form
    find();
  });

  /** The picker into another part of the page, at a spot. */
  function movePicker(parent, at, then) {
    parent.append($('place-picker'));
    took = then;
    found('');
    $('apply-find').value = '';
    // Leaflet measures its box: only now does it have one.
    startMap();
    if (map) {
      map.invalidateSize();
      map.setView([at.lat, at.lon], 15);
    }
    setPin(at.lat, at.lon, null, true);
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
    clearWrong();
    say(message, '');
    if (!f.name.value.trim()) return wrong(f.name, 'apply.needName');
    if (!f.start.value) return wrong(f.start, 'apply.needDates');
    if (!f.end.value) return wrong(f.end, 'apply.needDates');
    if (f.end.value < f.start.value) return wrong(f.end, 'apply.needOrder');
    if (!place) return wrong($('apply-find'), 'apply.needPin');
    if (!/^\S+@\S+\.\S+$/.test(f.email.value.trim())) return wrong(f.email, 'apply.needEmail');
    if (/^(?!https:)[a-z]+:/i.test(f.website.value.trim())) return wrong(f.website, 'apply.needWebsite');
    if (FW_DISCORD.problem()) {
      $('apply-more').open = true;
      return wrong($('discord-pick'), FW_DISCORD.problem());
    }
    if (!f.agree.checked) return wrong(f.agree, 'apply.needAgree');
    if (turnstile.key && !turnstile.token) return say(message, T('apply.needCheck'), 'error');
    const body = {
      lang: I18N ? I18N.getLang() : 'en', name: f.name.value.trim(), kind: f.kind.value,
      start: f.start.value, end: f.end.value, venue: f.venue.value.trim(), city: f.city.value.trim(),
      latitude: place.lat, longitude: place.lon,
      website: f.website.value.trim(), email: f.email.value.trim(), keep: f.keep.checked, agree: f.agree.checked,
      note: f.note.value.trim(), ticket, fax: f.fax.value, turnstile: turnstile.token,
    };
    Object.assign(body, FW_DISCORD.body());
    $('apply-send').disabled = true;
    say(message, T('apply.sending'));
    try {
      const answer = await call('/api/applications', { method: 'POST', body });
      setKey(answer.id, answer.key);
      await openMine(answer.application);
    } catch (problem) {
      say(message, problem.message, 'error');
      $('apply-send').disabled = false;
      resetTurnstile();
    }
    return undefined;
  });

  /* ---------- a lost link ---------- */

  function askForLink(shown) {
    $('lost-form').hidden = !shown;
    $('lost-open').setAttribute('aria-expanded', String(shown));
  }

  $('lost-open').addEventListener('click', () => {
    askForLink($('lost-form').hidden);
    if (!$('lost-form').hidden) $('lost-email').focus();
  });

  $('lost-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const email = $('lost-email').value.trim();
    const message = $('lost-message');
    if (!/^\S+@\S+\.\S+$/.test(email)) { message.textContent = T('apply.lostNeed'); return; }
    $('lost-send').disabled = true;
    try {
      await call('/api/applications/link', { method: 'POST', body: { email, lang: I18N ? I18N.getLang() : 'en' } });
      message.textContent = T('apply.lostSent');
    } catch (problem) {
      message.textContent = problem.message;
    }
    $('lost-send').disabled = false;
  });

  /* ---------- start ---------- */

  function setKey(id, key) {
    mine = { id, key };
    history.replaceState(null, '', `#${id}.${key}`);
  }

  async function openMine(app) {
    form.hidden = true;
    $('apply-head').hidden = true;
    $('apply-again').hidden = true;
    words();
    await FW_MINE.open(app);
    window.scrollTo(0, 0);
  }

  window.FW_APPLY = { $, T, code, say, call, movePicker, setKey, id: () => mine.id };

  async function start() {
    words();
    const link = /^#(a[0-9a-f]{6,20})\.([A-Za-z0-9_-]{10,80})$/.exec(location.hash);
    if (link) {
      mine = { id: link[1], key: link[2] };
      form.hidden = true;
      $('apply-head').hidden = true;
      try {
        await openMine(await call(`/api/applications/${mine.id}`));
      } catch (problem) {
        // Not a dead end: the address brings a new link.
        FW_MINE.close();
        $('apply-head').hidden = false;
        for (const [node, key] of [[$('apply-head').querySelector('.title'), 'apply.notFoundTitle'], [$('apply-head').querySelector('.apply-lead'), 'apply.notFoundText']]) {
          node.dataset.i18n = key;
          node.textContent = T(key);
        }
        call('/api/applications/ticket').then((data) => {
          $('apply-again').hidden = !data.mail;
          $('lost-open').hidden = true;
          askForLink(true);
        }, () => {});
      }
      return;
    }
    took = (_at, names) => {
      if (names && names.venue) form.elements.venue.value = names.venue;
      if (names && names.city) form.elements.city.value = names.city;
    };
    startMap();
    try {
      const data = await call('/api/applications/ticket');
      ticket = data.ticket;
      if (data.turnstile) startTurnstile(data.turnstile);
      FW_DISCORD.init(data.discord);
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
