/* The furcaster desk: the second factor for advisories (part of the desk,
   see desk-core.js; the server's side and the rules are app/desk/second.py).

   Nothing shows until it is needed. When the server refuses a change because
   it wants a code, desk-core.js calls D.second(needs): a dialog asks for the
   six digits, and the change goes on by itself. Nothing typed is lost.
   Someone who has not set it up is asked to, in a line over the templates.
   It is optional unless the admin made it a must: "Later" puts the line away
   for a week. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const dialog = $('second-dialog');
  const notice = $('second-notice');
  let settle = null; // answers whoever waits for the dialog
  let asking = null; // the one question open now
  let invite = ''; // the setup code, between the two steps
  let passed = false;

  const LATER_KEY = 'fw.furcaster.second.later';
  const WEEK_MS = 7 * 86400000;

  const info = () => D.state.session.second || {};

  function field(label, attributes) {
    const box = el('label', 'dk-second-field');
    const input = el('input', 'dk-input');
    for (const name of Object.keys(attributes)) input.setAttribute(name, attributes[name]);
    box.append(el('span', 'dk-field-label', label), input);
    return { box, input };
  }

  /** The six digits. inputmode and one-time-code bring up the phone's number
      keys, and its password app offers the code by itself. */
  const digits = () => field('Code from the app', {
    type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7', required: '', class: 'dk-input dk-second-code',
  });

  /** One step: a heading, its parts, a button. `run` gets the button's press. */
  function step(title, parts, action, run) {
    const form = el('form', 'dk-second-step');
    form.noValidate = true;
    const heading = el('h2', null, title);
    heading.id = 'second-title';
    const message = el('p', 'dk-message');
    message.hidden = true;
    message.setAttribute('role', 'alert');
    const row = el('div', 'dk-postrow');
    const go = el('button', 'press is-primary dk-post', action);
    go.type = 'submit';
    const cancel = el('button', 'press', 'Cancel');
    cancel.type = 'button';
    cancel.addEventListener('click', () => dialog.close());
    row.append(go, cancel);
    form.append(heading, ...parts, message, row);
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (go.disabled) return;
      go.disabled = true;
      D.say(message, '');
      try {
        await run();
      } catch (problem) {
        D.say(message, problem.message, 'error');
        const input = form.querySelector('.dk-input');
        input.focus();
        input.select();
      } finally {
        go.disabled = false;
      }
    });
    dialog.replaceChildren(form);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    return form;
  }

  /** Six digits are the whole answer: no need to press the button too. */
  function sendWhenFull(input, form) {
    input.addEventListener('input', () => {
      if (input.value.replace(/\D/g, '').length === 6) form.querySelector('[type="submit"]').click();
    });
  }

  function done(state) {
    D.state.session.second = state;
    drawNotice();
    passed = true;
    dialog.close();
  }

  function askCode() {
    const { box, input } = digits();
    const form = step('Your code', [
      box,
      el('p', 'dk-note', `Then advisories are unlocked here for ${info().minutes || 30} minutes. Lost your phone? Your admin gives you a new setup code.`),
    ], 'Confirm', async () => done(await D.api('/second/unlock', { method: 'POST', body: { code: input.value } })));
    sendWhenFull(input, form);
    input.focus();
  }

  function askInvite() {
    const { box, input } = field('Setup code', {
      type: 'text', autocomplete: 'off', autocapitalize: 'characters', spellcheck: 'false', maxlength: '12', required: '', placeholder: 'XXXX-XXXX', class: 'dk-input dk-second-code',
    });
    step('Set up your second factor', [
      el('p', null, 'From then on your advisories also need a code from your phone, so nobody can post them with your Discord login alone. Ask your admin for a setup code.'),
      box,
    ], 'Next', async () => {
      const key = await D.api('/second/setup', { method: 'POST', body: { invite: input.value } });
      invite = input.value;
      await library();
      showKey(key);
    });
    input.focus();
  }

  /** The QR code's drawing code, only fetched when someone sets up. Without
      it the button and the typed key still work. */
  function library() {
    if (typeof window.qrcode === 'function') return Promise.resolve();
    return new Promise((resolve) => {
      const script = el('script');
      script.src = '/vendor/qrcode.js';
      script.onload = resolve;
      script.onerror = resolve;
      document.head.append(script);
    });
  }

  function qr(text) {
    const code = window.qrcode(0, 'M');
    code.addData(text);
    code.make();
    const box = el('div', 'dk-second-qr');
    box.innerHTML = code.createSvgTag({ cellSize: 4, margin: 16, scalable: true });
    box.setAttribute('role', 'img');
    box.setAttribute('aria-label', 'QR code for your authenticator app');
    return box;
  }

  function showKey(key) {
    const open = el('a', 'press dk-second-open', 'Open in my authenticator app');
    open.href = key.uri;
    const typed = el('details', 'dk-fold');
    typed.append(el('summary', null, 'Type the key instead'), el('code', 'dk-second-key', key.key.replace(/(.{4})(?=.)/g, '$1 ')));
    const { box, input } = digits();
    const parts = [el('p', null, 'Add this to your authenticator app, then type the code it shows.')];
    if (typeof window.qrcode === 'function') parts.push(qr(key.uri));
    const form = step('Your phone', parts.concat(open, typed, box), 'Finish', async () => {
      done(await D.api('/second/confirm', { method: 'POST', body: { invite, code: input.value } }));
      invite = '';
    });
    sendWhenFull(input, form);
  }

  /** Ask for what is missing ("code" or "setup"); true once it is there. */
  D.second = (needs) => {
    if (asking) return asking;
    passed = false;
    asking = new Promise((resolve) => {
      settle = resolve;
    });
    if (needs === 'setup') askInvite();
    else askCode();
    return asking;
  };

  dialog.addEventListener('close', () => {
    dialog.replaceChildren();
    const answer = settle;
    settle = null;
    asking = null;
    if (answer) answer(passed);
  });

  /** Over the templates: only for someone who has something to do. */
  function drawNotice() {
    const now = info();
    const can = (D.state.session.can || []).indexOf('advisories') !== -1;
    const must = now.needs === 'setup' || now.needs === 'discord';
    const later = Date.now() - Number(D.remember(LATER_KEY) || 0) < WEEK_MS;
    notice.hidden = !can || !(must || (now.suggest && !later));
    if (notice.hidden) return;
    notice.replaceChildren(el('span', null, now.needs === 'discord'
      ? 'Advisories need a login that says who you are. Log out, then log in with Discord.'
      : must
        ? 'Advisories need a code from your phone. Set it up first.'
        : 'Protect your advisories with a code from your phone.'));
    if (now.needs === 'discord') return;
    const go = el('button', 'press is-small is-primary', 'Set it up');
    go.type = 'button';
    go.addEventListener('click', () => D.second('setup'));
    const buttons = el('span', 'dk-second-do');
    buttons.append(go);
    if (!must) {
      const wait = el('button', 'press is-small', 'Later');
      wait.type = 'button';
      wait.addEventListener('click', () => {
        D.remember(LATER_KEY, String(Date.now()));
        notice.hidden = true;
      });
      buttons.append(wait);
    }
    notice.append(buttons);
  }

  D.on('start', drawNotice);
})();
