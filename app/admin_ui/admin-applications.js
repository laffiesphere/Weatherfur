/* Applications (2026-12-22, app/signup/applications.py).

   Cons asking to be listed through /add-event. On top what waits for the
   admin, a card each: a new request (Approve: the event is saved, verified as
   its proof allows, its Discord set up; or Decline) or a change to an event
   that is online, old beside new, its pictures and colours too (Put it online,
   or Refuse). Saying no opens
   one field for the reason, which the con reads. What is decided is folded
   away below. The applicant's text is always inserted as text. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice } = A;
  const STATUS = { open: 'New', approved: 'Online', declined: 'Declined', withdrawn: 'Taken back', expired: 'Expired' };
  const PROOF = { 'well-known': 'by the file on it, checked daily', dns: 'by a DNS record' };
  const KIND = { convention: 'Convention', meet: 'Meet', furwalk: 'Furwalk', dance: 'Dance', party: 'Party', other: 'Event' };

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

  function button(words, kind, act) {
    const node = el('button', `press${kind ? ` ${kind}` : ''}`, words);
    node.type = 'button';
    node.addEventListener('click', () => act(node));
    return node;
  }

  function dates(item) {
    const said = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    return item.start === item.end ? said(item.start) : `${said(item.start)} to ${said(item.end)}`;
  }

  const osm = (at) => `https://www.openstreetmap.org/?mlat=${at.latitude}&mlon=${at.longitude}#map=17/${at.latitude}/${at.longitude}`;

  /** The pin on a small map; of a move also where it was. */
  function drawMap(box, at, was) {
    if (!window.L) return;
    const map = L.map(box, { scrollWheelZoom: false });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    const dot = (p, color, words) => L.circleMarker([p.latitude, p.longitude], { radius: 8, color: '#fff', weight: 2, fillColor: color, fillOpacity: 1 }).bindTooltip(words).addTo(map);
    dot(at, '#2f6fdb', was ? 'New' : 'The pin');
    if (was) {
      dot(was, '#7a8594', 'Now');
      map.fitBounds([[at.latitude, at.longitude], [was.latitude, was.longitude]], { padding: [30, 30], maxZoom: 15 });
    } else map.setView([at.latitude, at.longitude], 14);
  }

  /** A page in small, as it would look: banner, logo, name and a button, by day
      and by night. ``looks``: app/signup/applook.py, with its shades worked out. */
  function mini(item, looks, name, words) {
    const box = el('figure', 'ap-mini');
    const own = (address) => {
      const id = /^\/uploads\/([0-9a-f]+)\.webp$/.exec(address);
      return id ? `/admin/api/applications/${item.id}/image/${id[1]}` : address;
    };
    const picture = (address, cls) => {
      const img = el('img', cls);
      img.src = own(address);
      img.alt = '';
      return img;
    };
    if (words) box.append(el('figcaption', null, words));
    if (looks.cover) {
      const cover = picture(looks.cover, 'ap-mini-cover');
      cover.style.objectPosition = `50% ${looks.cover_focus}%`;
      const whole = link(own(looks.cover), '');
      whole.title = 'The whole picture';
      whole.append(cover);
      box.append(whole);
    } else box.append(el('p', 'ap-mini-none', 'No banner'));
    const halves = el('div', 'ap-mini-halves');
    for (const time of ['day', 'night']) {
      const shade = looks.shades[time];
      const half = el('div');
      half.style.background = shade.ground;
      half.style.color = shade.strong;
      if (looks.logo) half.append(picture(looks.logo, 'ap-mini-logo'));
      const go = el('span', null, time === 'day' ? 'Day' : 'Night');
      go.style.background = shade.button;
      go.style.color = shade.ink;
      half.append(el('b', null, name), go);
      halves.append(half);
    }
    box.append(halves);
    if (looks.cover_credit) box.append(el('small', null, `Photo: ${looks.cover_credit}`));
    return box;
  }

  /** What the con said about itself. */
  function facts(item, message) {
    const list = el('dl');
    pair(list, 'When', `${dates(item)} (${KIND[item.kind] || item.kind})`);
    const where = el('span', null, [item.venue, item.city].filter(Boolean).join(', ') || 'Only the pin');
    where.append(document.createTextNode(' '), link(osm(item), 'Map'));
    pair(list, 'Where', where);
    const site = el('span', null, item.website ? '' : 'None');
    if (item.website) site.append(/^https:\/\//.test(item.website) ? link(item.website, item.website.replace(/^https:\/\/|\/$/g, '')) : document.createTextNode(item.website));
    const proof = item.proof || {};
    if (item.provable) {
      const words = proof.ok ? `Confirmed ${PROOF[proof.method] || proof.method}` : 'Not confirmed. That is optional.';
      const node = el('span', proof.ok ? 'ap-proof-ok' : 'ap-proof-no', words);
      if (!proof.ok && proof.detail) node.title = proof.detail;
      site.append(el('br'), node);
      if (item.status === 'open' && !proof.ok) {
        site.append(document.createTextNode(' '), button('Check again', 'is-small', async (node_) => {
          node_.disabled = true;
          try {
            await api(`/applications/${item.id}/check`, { method: 'POST' });
            load();
          } catch (problem) {
            say(message, problem.message, 'error');
            node_.disabled = false;
          }
        }));
      }
    }
    pair(list, 'Website', site);
    if (item.email) {
      const mail = el('span');
      const to = el('a', null, item.email);
      to.href = `mailto:${encodeURIComponent(item.email).replace('%40', '@')}?subject=${encodeURIComponent(`[Weatherfur] ${item.name}`)}`;
      mail.append(to);
      if (item.keep) mail.append(el('br'), el('span', 'ap-proof-no', 'We may keep it while the event is listed.'));
      if (item.mail === 'failed') mail.append(el('br'), el('span', 'ap-proof-no', 'Our email to it could not be sent.'));
      pair(list, 'Email', mail);
    } else if (item.mail && (item.status === 'approved' || item.status === 'declined')) {
      pair(list, 'Email', { sent: 'The con got our answer. Address deleted.', failed: 'Our answer could not be sent. Address deleted.', sending: 'Our answer is on its way.' }[item.mail]);
    }
    if (item.discord_guild) {
      const named = item.discord_names;
      pair(list, 'Own Discord', named ? `${named.server}, role ${named.role}. Connected by somebody who manages that server.`
        : `Server ${item.discord_guild}, Furcaster role ${item.discord_role}. IDs typed by hand.`);
    }
    if (item.note) pair(list, 'Note', el('span', 'ap-note', item.note));
    if (item.event) pair(list, 'Page', link(`/e/${encodeURIComponent(item.event)}`, `/e/${item.event}`));
    if (item.decided_note) pair(list, item.status === 'approved' ? 'Verified' : 'Your reason', item.decided_note);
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
    return list;
  }

  /** Yes in one click; no opens the reason. ``run(path, body, said)``. */
  function answer(message, yes, no, before) {
    const box = el('div', 'ap-answer');
    const row = el('div', 'ap-decide');
    const why = el('div', 'ap-why');
    why.hidden = true;
    const label = el('label', null, no.label);
    const reason = el('textarea');
    reason.rows = 2;
    reason.maxLength = 600;
    label.append(reason);
    const run = (act) => async (node) => {
      for (const b of box.querySelectorAll('button')) b.disabled = true;
      say(message, 'One moment ...');
      try {
        say($('ap-message'), await act(reason.value.trim()), 'ok');
        load();
        $('ap-message').scrollIntoView({ block: 'center' });
      } catch (problem) {
        say(message, problem.message, 'error');
        for (const b of box.querySelectorAll('button')) b.disabled = false;
        node.focus();
      }
    };
    const open = (shown) => { why.hidden = !shown; row.hidden = shown; if (shown) reason.focus(); };
    row.append(button(yes.words, 'is-primary', run(yes.act)), button(`${no.words} ...`, '', () => open(true)));
    const last = el('div', 'ap-decide');
    last.append(button(no.words, 'is-danger', run(no.act)), button('Cancel', '', () => open(false)));
    why.append(label, last);
    if (before) box.append(before);
    box.append(row, why);
    return box;
  }

  function decide(item, message) {
    const more = el('details', 'ap-link');
    const slug = el('input');
    slug.type = 'text';
    slug.value = item.slug;
    slug.maxLength = 48;
    slug.setAttribute('aria-label', 'Page address');
    const summary = el('summary', null, `Its page will be /e/${item.slug}`);
    slug.addEventListener('input', () => { summary.textContent = `Its page will be /e/${slug.value.trim()}`; });
    more.append(summary, slug);
    return answer(message, {
      words: 'Approve',
      act: async () => {
        const done = await api(`/applications/${item.id}/approve`, { method: 'POST', body: { slug: slug.value.trim(), rev: item.rev || 0 } });
        return `${done.name} is online as /e/${done.event}.${item.looks && item.looks.cover ? '' : ' It has no banner yet: add one in Events.'}`;
      },
    }, {
      words: 'Decline', label: 'Why? The con reads this. You can leave it empty.',
      act: async (note) => {
        await api(`/applications/${item.id}/decline`, { method: 'POST', body: { note } });
        return `${item.name} was declined.`;
      },
    }, more);
  }

  /** The con wants its live event changed: old and new, and two buttons. */
  function asks(item, message) {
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
      value.append(link(osm(p), 'Map'));
      if (p.far) value.append(document.createTextNode(' Stations and warning areas picked by hand go back to automatic.'));
      pair(list, 'Pin', value);
    }
    if (item.ask_proof) {
      const p = item.ask_proof;
      pair(list, 'Verified', el('span', p.ok ? 'ap-proof-ok' : 'ap-proof-no', p.ok ? `New website confirmed ${PROOF[p.method] || p.method}` : 'New website not confirmed: a Verified tick would go.'));
    }
    if (item.ask_note) pair(list, 'Note', el('span', 'ap-note', item.ask_note));
    const act = (path, said) => async (note) => {
      await api(`/applications/${item.id}/change/${path}`, { method: 'POST', body: { rev: item.rev || 0, note } });
      return said;
    };
    return [list, answer(message,
      { words: 'Put it online', act: act('accept', `${item.name}: the change is online.`) },
      { words: 'Refuse', label: 'Why? The con reads this on its page. You can leave it empty.', act: act('refuse', `${item.name}: the page stays as it was.`) })];
  }

  /** A card for something that waits. */
  function waiting(item) {
    const card = el('article', 'card ap-item');
    const head = el('h2', null, item.name);
    head.append(el('span', 'adm-count', item.asks ? 'Change to a page that is online' : 'New'));
    const message = el('p', 'message');
    message.hidden = true;
    const body = el('div', 'ap-cols');
    const left = el('div');
    if (item.asks) {
      const [list, buttons] = asks(item, message);
      const page = el('p', 'note', `Asked ${day(item.asked_at)}. `);
      page.append(link(`/e/${encodeURIComponent(item.event)}`, 'Its page now'));
      left.append(page, list, buttons);
    } else left.append(el('p', 'note', `Sent ${day(item.created)}`), facts(item, message), decide(item, message));
    if (item.looks) {
      const pair_ = el('div', 'ap-minis');
      if (item.looks_now) pair_.append(mini(item, item.looks_now, item.name, 'Now'), mini(item, item.looks, item.name, 'Asked for'));
      else pair_.append(mini(item, item.looks, item.name, ''));
      left.querySelector('.ap-answer').before(pair_);
    }
    left.append(message);
    body.append(left);
    const at = item.asks ? item.asks_pin : item;
    if (at) {
      const box = el('div', 'ap-map');
      box.setAttribute('role', 'img');
      box.setAttribute('aria-label', 'Map with the pin');
      body.append(box);
      // Leaflet measures its box: once the card is on the page.
      setTimeout(() => { if (box.isConnected) drawMap(box, at, item.asks ? item : null); }, 0);
    }
    card.append(head, body);
    return card;
  }

  let canMail = false;

  /** The con lost its link and its mailbox, or somebody else took over. */
  function relink(item, message) {
    const box = el('details', 'ap-link');
    box.hidden = !item.editable || !canMail;
    const label = el('label', null, 'Its email address. All older links stop working.');
    const address = el('input');
    address.type = 'text'; // the admin's look is for text fields
    address.inputMode = 'email';
    address.maxLength = 200;
    label.append(address);
    const row = el('div', 'ap-decide');
    row.append(button('Send a new link', 'is-small', async (node) => {
      node.disabled = true;
      try {
        await api(`/applications/${item.id}/link`, { method: 'POST', body: { email: address.value.trim() } });
        say(message, 'A new link is on its way.', 'ok');
        box.open = false;
        address.value = '';
      } catch (problem) {
        say(message, problem.message, 'error');
      }
      node.disabled = false;
    }));
    box.append(el('summary', null, 'The con has a new contact'), label, row);
    return box;
  }

  /** One line for what is decided; the rest unfolds. */
  function decided(item) {
    const row = el('details', 'ap-row');
    const head = el('summary');
    head.append(el('b', null, item.name), el('span', null, dates(item)), el('span', null, STATUS[item.status] || item.status));
    const message = el('p', 'message');
    message.hidden = true;
    const forget = el('button', 'press is-small', 'Remove from the list');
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
    row.append(head, el('p', 'note', `Sent ${day(item.created)}${item.decided_at ? `, decided ${day(item.decided_at)}` : ''}`), facts(item, message), relink(item, message), forget, message);
    return row;
  }

  let doneOpen = false;

  async function load() {
    try {
      const data = await api('/applications');
      canMail = data.mail;
      const list = $('ap-list');
      list.innerHTML = '';
      const waits = data.applications.filter((i) => i.status === 'open' || i.asks);
      const done = data.applications.filter((i) => !waits.includes(i));
      if (!waits.length) list.append(el('p', 'note', 'Nothing waits for you.'));
      for (const item of waits) list.append(waiting(item));
      if (done.length) {
        const fold = el('details', 'card fold ap-done');
        fold.open = doneOpen;
        fold.addEventListener('toggle', (event) => { if (event.target === fold) doneOpen = fold.open; });
        fold.append(el('summary', null, `Decided (${done.length})`), ...done.map(decided));
        list.append(fold);
      }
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
