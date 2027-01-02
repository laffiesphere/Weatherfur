/* Ask for an API token (2027-01-02, app/apikeys/keyrequests.py).

   The form sends the request; nothing is given by it. With "#<id>.<key>" in the
   address (the link in the approval email) the page hands over the token
   instead: the server makes it when the button is pressed, not when the page
   opens, so an email scanner that opens the link uses nothing up. The
   fragment never goes to the server, so the key is in no log.

   Protection as on /add-event: the ticket, Cloudflare Turnstile when the site
   has its key, a trap field. Words: static/i18n.js (key.*, apply.*), English
   and German. What the server says stays in English. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const I18N = window.EFW_I18N;
  const T = (key, vars) => (I18N ? I18N.T(key, vars) : key);
  const form = $('key-form');
  let ticket = '';
  const turnstile = { key: '', widget: null, token: '' };

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `apply-message${kind ? ` is-${kind}` : ''}`;
  }

  async function call(path, options) {
    const opts = options || {};
    const headers = { 'X-FW-Request': '1' };
    if (opts.body) headers['Content-Type'] = 'application/json';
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

  function words() {
    if (I18N) I18N.apply();
    document.title = `${T('key.title')} – Weatherfur`;
  }
  document.addEventListener('fw:lang', words);

  /* ---------- Turnstile ---------- */

  function startTurnstile(key) {
    turnstile.key = key;
    const box = $('key-turnstile');
    box.hidden = false;
    window.fwTurnstileReady = () => {
      // The same widget and action as /add-event: the site's one Turnstile key.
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

  /* ---------- the form ---------- */

  function wrong(field, key) {
    field.setAttribute('aria-invalid', 'true');
    say($('key-message'), T(key), 'error');
    field.focus();
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const f = form.elements;
    const message = $('key-message');
    for (const field of form.querySelectorAll('[aria-invalid]')) field.removeAttribute('aria-invalid');
    say(message, '');
    if (f.name.value.trim().length < 2) return wrong(f.name, 'key.needName');
    if (!f.purpose.value.trim()) return wrong(f.purpose, 'key.needPurpose');
    if (!/^\S+@\S+\.\S+$/.test(f.email.value.trim())) return wrong(f.email, 'apply.needEmail');
    if (/^(?!https:)[a-z]+:/i.test(f.website.value.trim())) return wrong(f.website, 'apply.needWebsite');
    if (!f.agree.checked) return wrong(f.agree, 'apply.needAgree');
    if (turnstile.key && !turnstile.token) return say(message, T('apply.needCheck'), 'error');
    $('key-send').disabled = true;
    say(message, T('apply.sending'));
    try {
      await call('/api/api-key/request', {
        method: 'POST',
        body: {
          lang: I18N ? I18N.getLang() : 'en', name: f.name.value.trim(), purpose: f.purpose.value.trim(),
          email: f.email.value.trim(), website: f.website.value.trim(), agree: f.agree.checked,
          ticket, fax: f.fax.value, turnstile: turnstile.token,
        },
      });
      form.hidden = true;
      $('key-sent').hidden = false;
    } catch (problem) {
      say(message, problem.message, 'error');
      $('key-send').disabled = false;
      turnstile.token = '';
      if (window.turnstile && turnstile.widget !== null) window.turnstile.reset(turnstile.widget);
    }
    return undefined;
  });

  /* ---------- the link from the email ---------- */

  function claim(id, key) {
    form.hidden = true;
    $('key-claim').hidden = false;
    const message = $('key-claim-message');
    const go = $('key-claim-go');
    const body = { id, key };
    call('/api/api-key/peek', { method: 'POST', body }).then((data) => {
      $('key-claim-for').textContent = T('key.claimFor', { name: data.name });
    }, (problem) => {
      go.hidden = true;
      say(message, problem.message, 'error');
    });
    go.addEventListener('click', async () => {
      go.disabled = true;
      try {
        const data = await call('/api/api-key/claim', { method: 'POST', body });
        $('key-token-text').value = data.token;
        $('key-token').hidden = false;
        $('key-claim-note').hidden = false;
        go.hidden = true;
        $('key-token-text').select();
        // The key has done its work: it no longer stays in the address.
        history.replaceState(null, '', location.pathname);
      } catch (problem) {
        say(message, problem.message, 'error');
        go.hidden = true;
      }
    });
    $('key-copy').addEventListener('click', async () => {
      const field = $('key-token-text');
      field.select();
      try {
        await navigator.clipboard.writeText(field.value);
      } catch (e) {
        document.execCommand('copy'); // no clipboard on plain http
      }
      $('key-copy').textContent = T('key.copied');
    });
  }

  async function start() {
    words();
    const opened = /^#([0-9a-f]+)\.([\w-]+)$/.exec(location.hash);
    if (opened) return claim(opened[1], opened[2]);
    try {
      const data = await call('/api/api-key/ticket');
      ticket = data.ticket;
      if (data.turnstile) startTurnstile(data.turnstile);
    } catch (problem) {
      say($('key-message'), T('apply.cannotSend'), 'error');
    }
    return undefined;
  }
  start();
})();
