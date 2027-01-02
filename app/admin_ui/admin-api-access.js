/* API access (2027-01-02, app/apikeys/admin.py).

   The API's tokens: who has one, how much it is used, and the few things an
   admin does with one: change its limit, stop it, start it again, replace it
   (the old one stops at once), delete a stopped one. A token is shown once, when it is made or
   replaced; the server keeps only its hash. Requests for a token wait in
   #ak-requests (app/apikeys/keyrequests.py). Everything a person typed is
   inserted as text. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice, number } = A;
  const form = $('ak-form');
  const TOKEN_NOTE = 'Shown once. Pass it on now. It is not stored and cannot be read again.';

  function button(words, kind, act) {
    const node = el('button', `press${kind ? ` ${kind}` : ''}`, words);
    node.type = 'button';
    node.addEventListener('click', () => act(node));
    return node;
  }

  /** Run a change, then draw the list the server sends back. */
  async function change(path, body) {
    const message = $('ak-message');
    try {
      const data = await api(`/api-access${path}`, { method: 'POST', body: body || {} });
      say(message, '');
      draw(data);
      return data;
    } catch (problem) {
      say(message, problem.message, 'error');
      return null;
    }
  }

  function reveal(token, title, note) {
    $('ak-shown-note').textContent = note || TOKEN_NOTE;
    $('ak-shown-title').textContent = title;
    $('ak-token').value = token;
    $('ak-shown').hidden = false;
    $('ak-copy').textContent = 'Copy';
    $('ak-token').select();
    $('ak-shown').scrollIntoView({ block: 'nearest' });
  }

  function hideToken() {
    $('ak-token').value = '';
    $('ak-shown').hidden = true;
  }

  $('ak-copy').addEventListener('click', async () => {
    const field = $('ak-token');
    field.select();
    try {
      await navigator.clipboard.writeText(field.value);
    } catch (error) {
      document.execCommand('copy'); // no clipboard on plain http
    }
    $('ak-copy').textContent = 'Copied';
  });
  $('ak-shown-close').addEventListener('click', hideToken);

  function card(t, data) {
    const item = el('div', `card ak-item${t.status === 'active' ? '' : ' is-stopped'}`);
    const left = el('div');
    const title = el('h2', null, t.name);
    if (t.status !== 'active') title.append(A.tag('Stopped', 'is-past'));
    left.append(title);
    const who = [t.purpose, t.contact].filter(Boolean).join(' · ');
    if (who) left.append(el('p', 'ak-who', who));
    const use = el('p', 'ak-use', `${number.format(t.today)} of ${number.format(t.limit)} today · ${number.format(t.month)} in 30 days`);
    left.append(use);
    const bar = el('div', 'ak-bar');
    const fill = el('i');
    fill.style.width = `${Math.min(100, Math.round((t.today / t.limit) * 100))}%`;
    bar.append(fill);
    left.append(bar);

    const actions = el('div', 'ak-do');
    const label = el('label', null, 'A day');
    const limit = el('input');
    limit.type = 'number';
    limit.min = '1';
    limit.step = '1';
    limit.value = t.own_limit ? String(t.limit) : '';
    limit.placeholder = String(data.default_limit);
    limit.setAttribute('aria-label', `Requests a day for ${t.name}`);
    label.append(limit);
    const save = button('Set', 'is-small', () => {
      const wanted = limit.value.trim();
      change(`/tokens/${t.id}/limit`, { limit: wanted ? Number(wanted) : null });
    });
    actions.append(label, save);
    if (t.status === 'active') {
      const stop = el('button', 'press is-small', 'Stop');
      stop.type = 'button';
      twice(stop, 'Click again: it stops', () => change(`/tokens/${t.id}/stop`));
      actions.append(stop);
    } else {
      actions.append(button('Start again', 'is-small', () => change(`/tokens/${t.id}/start`)));
      const gone = el('button', 'press is-small', 'Delete');
      gone.type = 'button';
      gone.title = 'The token, its counts and the email go for good.';
      twice(gone, 'Click again: it goes for good', () => change(`/tokens/${t.id}/delete`));
      actions.append(gone);
    }
    const replace = el('button', 'press is-small', 'Replace');
    replace.type = 'button';
    replace.title = 'A new token. The old one stops at once.';
    twice(replace, 'Click again: the old one stops', async () => {
      const done = await change(`/tokens/${t.id}/replace`);
      if (done && done.token) reveal(done.token, `New token for ${t.name}`);
    });
    actions.append(replace);
    item.append(left, actions);
    return item;
  }

  /** A request that waits: what they wrote, and the two answers. An approved
      one whose token nobody fetched yet can get a new link. */
  function request(r) {
    const item = el('div', 'card ak-item');
    const left = el('div');
    left.append(el('h2', null, r.name), el('p', 'ak-who', r.purpose));
    const who = el('p', 'ak-who', r.email);
    if (/^https:\/\//.test(r.website)) {
      const site = el('a', null, r.website.replace(/^https:\/\/|\/$/g, ''));
      site.href = r.website;
      site.target = '_blank';
      site.rel = 'noopener noreferrer';
      who.append(document.createTextNode(' · '), site);
    }
    left.append(who);
    const actions = el('div', 'ak-do');
    if (r.status === 'open') {
      const note = el('input');
      note.type = 'text';
      note.maxLength = 300;
      note.placeholder = 'Note for the no (optional)';
      note.setAttribute('aria-label', `Note for ${r.name}`);
      const no = el('button', 'press is-small', 'Decline');
      no.type = 'button';
      twice(no, 'Click again: it goes', () => change(`/requests/${r.id}/decline`, { note: note.value.trim() }));
      actions.append(note, no, button('Approve', 'is-primary is-small', () => approve(r)));
    } else {
      left.append(el('p', 'ak-use', 'Approved. The token is made when the developer opens the link.'));
      actions.append(button('New link', 'is-small', () => approve(r)));
    }
    item.append(left, actions);
    return item;
  }

  /** Approve. With email the developer gets the link; without, it is shown here to pass on. */
  async function approve(r) {
    const done = await change(`/requests/${r.id}/approve`);
    if (!done) return;
    if (done.link) {
      reveal(done.link, `Link for ${r.name}`, 'Pass this link on. It works once. The developer opens it and presses the button to get the token.');
    } else {
      say($('ak-message'), `The link is on its way to ${r.email}.`, 'ok');
    }
  }

  function draw(data) {
    $('ak-line').textContent = `${number.format(data.day_limit)} requests a day for everyone. A token raises that to ${number.format(data.default_limit)}.`;
    const box = $('ak-requests');
    box.innerHTML = '';
    for (const r of data.requests || []) box.append(request(r));
    const list = $('ak-list');
    list.innerHTML = '';
    if (!data.tokens.length) list.append(el('p', 'note', 'No tokens yet.'));
    for (const t of data.tokens) list.append(card(t, data));
    const waiting = (data.requests || []).length;
    $('api-access-count').textContent = waiting ? String(waiting) : '';
  }

  $('ak-make').addEventListener('click', () => {
    form.hidden = !form.hidden;
    if (!form.hidden) form.elements.name.focus();
  });
  $('ak-cancel').addEventListener('click', () => {
    form.hidden = true;
    form.reset();
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const wanted = form.elements.limit.value.trim();
    const done = await change('/tokens', {
      name: form.elements.name.value.trim(),
      purpose: form.elements.purpose.value.trim(),
      email: form.elements.email.value.trim(),
      limit: wanted ? Number(wanted) : null,
    });
    if (done && done.token) {
      reveal(done.token, `New token for ${form.elements.name.value.trim()}`);
      form.hidden = true;
      form.reset();
    }
  });

  async function load() {
    try {
      draw(await api('/api-access'));
    } catch (problem) {
      say($('ak-message'), problem.message, 'error');
    }
  }

  async function counts() {
    try {
      const data = await api('/api-access');
      const waiting = (data.requests || []).length;
      $('api-access-count').textContent = waiting ? String(waiting) : '';
    } catch (problem) { /* the count is a nicety */ }
  }

  // A token on screen is not kept when the admin moves on.
  A.section('api-access', { show: load, hide: hideToken, counts });
})(window.FW_ADMIN);
