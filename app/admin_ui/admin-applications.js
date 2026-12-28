/* Applications (2026-12-22, app/applications.py).

   Cons asking to be listed through /add-event. Open ones first: what they
   sent, whether the website is shown to be theirs, and Approve (the event is
   saved, verified as its proof allows, its Discord set up) or Decline. The
   applicant's text is always inserted as text. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice } = A;
  const STATUS = { open: 'Waiting', approved: 'Approved', declined: 'Declined', withdrawn: 'Taken back', expired: 'Expired' };
  const PROOF = { 'well-known': 'the file on its website (becomes the Verified tick, checked daily)', dns: 'a DNS record (approved: vouched for by you)' };

  function day(seconds) {
    return new Date(seconds * 1000).toLocaleString();
  }

  function pair(list, term, value) {
    if (value === undefined || value === null || value === '') return;
    list.append(el('dt', null, term));
    const dd = el('dd');
    if (value instanceof Node) dd.append(value);
    else dd.textContent = value;
    list.append(dd);
  }

  function link(href, text) {
    const a = el('a', null, text);
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  function render(item) {
    const card = el('article', `card ap-item${item.status === 'open' || item.asks ? '' : ' is-done'}`);
    const head = el('h2', null, item.name);
    head.append(el('span', 'adm-count', STATUS[item.status] || item.status));
    if (item.asks) head.lastChild.textContent = 'Change waiting';
    card.append(head, el('p', 'note', `Sent ${day(item.created)}${item.decided_at ? `, decided ${day(item.decided_at)}` : ''}`));
    const list = el('dl');
    pair(list, 'When', `${item.start} to ${item.end} (${item.kind})`);
    const where = el('span', null, [item.venue, item.city].filter(Boolean).join(', ') || 'Only the pin');
    where.append(document.createTextNode(' '), link(`https://www.openstreetmap.org/?mlat=${item.latitude}&mlon=${item.longitude}#map=17/${item.latitude}/${item.longitude}`, 'Map'));
    pair(list, 'Where', where);
    pair(list, 'Website', /^https:\/\//.test(item.website) ? link(item.website, item.website) : item.website);
    const proof = item.proof || {};
    const proofNode = el('span', proof.ok ? 'ap-proof-ok' : 'ap-proof-no',
      proof.ok ? `Yes, by ${PROOF[proof.method] || proof.method}` : proof.at ? `Not found: ${proof.detail}` : 'Not checked yet');
    pair(list, 'Proof', proofNode);
    if (item.email) {
      const mail = { sent: 'Got the link to change the request.', failed: 'The email with the link could not be sent.', sending: 'The email with the link is on its way.' };
      pair(list, 'Email', [item.email, mail[item.mail]].filter(Boolean).join('. '));
    }
    if (item.discord_guild) {
      const named = item.discord_names;
      pair(list, 'Own Discord', named ? `${named.server}, role ${named.role}. Connected by somebody who manages that server.`
        : `Server ${item.discord_guild}, Furcaster role ${item.discord_role}. IDs typed by hand.`);
    }
    if (item.note) {
      const note = el('span', 'ap-note', item.note);
      pair(list, 'Note', note);
    }
    if (item.event) pair(list, 'Event', link(`/e/${encodeURIComponent(item.event)}`, `/e/${item.event}`));
    if (item.decided_note) pair(list, item.status === 'approved' ? 'Verification' : 'Your note', item.decided_note);
    const changes = item.changes || [];
    if (changes.length) {
      // What the con changed since it applied, and what stood there before.
      const box = el('span', 'ap-changes');
      for (const c of changes.slice().reverse()) {
        const was = Object.keys(c.before || {}).map((k) => `${k} was ${c.before[k] ? `“${c.before[k]}”` : 'empty'}`);
        const others = (c.fields || []).filter((f) => !(f in (c.before || {})));
        box.append(el('span', null, `${day(c.at)}: ${was.concat(others.map((f) => `${f} changed`)).join(', ')}`));
      }
      pair(list, 'Changed', box);
    }
    if (!item.email && item.status === 'approved' && item.mail) {
      pair(list, 'Email', { sent: 'The con was told, with its link to change the event. Address deleted.', failed: 'The email to the con could not be sent. Address deleted.', sending: 'The email to the con is on its way.' }[item.mail]);
    }
    card.append(list);
    const message = el('p', 'message');
    message.hidden = true;
    if (item.asks) card.append(asks(item, message));
    if (item.status === 'open') card.append(decide(item, message));
    else {
      const forget = el('button', 'press', 'Remove from the list');
      forget.type = 'button';
      if (item.status === 'approved') forget.title = "The event stays. The con's link to change it stops working.";
      twice(forget, item.status === 'approved' ? "Click again: the con's link goes too" : 'Click again: it goes', async () => {
        try {
          await api(`/applications/${item.id}`, { method: 'DELETE' });
          load();
        } catch (problem) {
          say(message, problem.message, 'error');
        }
      });
      const actions = el('div', 'actions');
      actions.append(forget);
      card.append(actions);
    }
    card.append(message);
    return card;
  }

  /** The con wants its live event changed: old, new, and one button. */
  function asks(item, message) {
    const box = el('div', 'ap-asks');
    box.append(el('h3', null, 'Wants to change'));
    const list = el('dl');
    for (const a of item.asks) {
      const value = el('span');
      if (a.old) value.append(el('s', null, a.old), document.createTextNode(' '));
      value.append(el('b', null, a.new || 'empty'));
      pair(list, a.field, value);
    }
    if (item.asks_pin) {
      const p = item.asks_pin;
      const value = el('span', null, `Moves ${p.km} km. `);
      value.append(link(`https://www.openstreetmap.org/?mlat=${p.latitude}&mlon=${p.longitude}#map=17/${p.latitude}/${p.longitude}`, 'Map'));
      if (p.far) value.append(document.createTextNode(' Stations and warning areas picked by hand go back to automatic.'));
      pair(list, 'Pin', value);
    }
    if (item.ask_proof) {
      const p = item.ask_proof;
      pair(list, 'New website', el('span', p.ok ? 'ap-proof-ok' : 'ap-proof-no', p.ok ? `Proven by ${PROOF[p.method] || p.method}` : 'Not proven: a Verified tick would go.'));
    }
    if (item.ask_note) pair(list, 'Note', el('span', 'ap-note', item.ask_note));
    const noteLabel = el('label', null, 'Note if you refuse (the con sees it)');
    const note = el('input');
    note.type = 'text';
    note.maxLength = 600;
    noteLabel.append(note);
    const act = (button, path, body, done) => async () => {
      button.disabled = true;
      say(message, 'One moment ...');
      try {
        await api(`/applications/${item.id}/change/${path}`, { method: 'POST', body: Object.assign({ rev: item.rev || 0 }, body()) });
        say($('ap-message'), done, 'ok');
        load();
      } catch (problem) {
        say(message, problem.message, 'error');
        button.disabled = false;
      }
    };
    const accept = el('button', 'press is-primary', 'Put it online');
    accept.type = 'button';
    accept.addEventListener('click', act(accept, 'accept', () => ({}), `${item.name}: the change is online.`));
    const refuse = el('button', 'press is-danger', 'Refuse');
    refuse.type = 'button';
    twice(refuse, 'Click again: refused', act(refuse, 'refuse', () => ({ note: note.value.trim() }), `${item.name}: the page stays as it was.`));
    const row = el('div', 'ap-decide');
    row.append(accept, noteLabel, refuse);
    box.append(list, row);
    return box;
  }

  function decide(item, message) {
    const box = el('div', 'ap-decide');
    const slugLabel = el('label', null, 'Link (/e/...)');
    const slug = el('input');
    slug.type = 'text';
    slug.value = item.slug;
    slug.maxLength = 48;
    slugLabel.append(slug);
    const noteLabel = el('label', null, 'Note if you decline (the applicant sees it)');
    const note = el('input');
    note.type = 'text';
    note.maxLength = 600;
    noteLabel.append(note);
    const check = el('button', 'press', 'Check the proof');
    check.type = 'button';
    check.addEventListener('click', async () => {
      check.disabled = true;
      try {
        await api(`/applications/${item.id}/check`, { method: 'POST' });
        load();
      } catch (problem) {
        say(message, problem.message, 'error');
      }
      check.disabled = false;
    });
    const approve = el('button', 'press is-primary', 'Approve');
    approve.type = 'button';
    approve.addEventListener('click', async () => {
      approve.disabled = true;
      say(message, 'Saving the event, reading the proof and the place ...');
      try {
        const done = await api(`/applications/${item.id}/approve`, { method: 'POST', body: { slug: slug.value.trim(), rev: item.rev || 0 } });
        say($('ap-message'), `${done.name} is on the site as /e/${done.event}. Add a cover and the rest in Events.`, 'ok');
        load();
      } catch (problem) {
        say(message, problem.message, 'error');
        approve.disabled = false;
      }
    });
    const decline = el('button', 'press is-danger', 'Decline');
    decline.type = 'button';
    twice(decline, 'Click again: declined', async () => {
      try {
        await api(`/applications/${item.id}/decline`, { method: 'POST', body: { note: note.value.trim() } });
        load();
      } catch (problem) {
        say(message, problem.message, 'error');
      }
    });
    box.append(slugLabel, check, approve, noteLabel, decline);
    return box;
  }

  async function load() {
    try {
      const data = await api('/applications');
      const list = $('ap-list');
      list.innerHTML = '';
      if (!data.applications.length) list.append(el('p', 'note', 'No applications yet.'));
      for (const item of data.applications) list.append(render(item));
      $('applications-count').textContent = data.open ? String(data.open) : '';
    } catch (problem) {
      say($('ap-message'), problem.message, 'error');
    }
  }

  async function counts() {
    try {
      const data = await api('/applications');
      $('applications-count').textContent = data.open ? String(data.open) : '';
    } catch (problem) { /* the count is a nicety */ }
  }

  A.section('applications', { show: load, counts });
})(window.FW_ADMIN);
