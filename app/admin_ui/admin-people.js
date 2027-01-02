/* People (clean round 2026-12-13): three sections about the people around
   the site, each a page of its own in the sidebar.

     Warnings    what the furcasters posted: end one now, or delete it
                 (/admin/api/furcasters, app/desk/furcasters.py).
     Furcasters  their shared password: set it, or close their desk. And the
                 second factor for advisories: who is ready, a setup code for
                 whoever is not or has a new phone (app/desk/second.py).
     Feedback    how happy people were with each event's forecast (1 to 5),
                 and what they wrote (/admin/api/feedback, app/feedback.py).

   Was the Furcasters and Feedback tabs of admin.js. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice, tag, when, whenTime } = A;

  /* ------------------------------------------------------------ furcasters: warnings */

  /* A small traffic light, the lit lamp the warning's level. */
  function light(level) {
    const box = el('span', `tl tl-${level}`);
    box.setAttribute('role', 'img');
    box.setAttribute('aria-label', { green: 'Green', yellow: 'Yellow', red: 'Red' }[level] || level);
    for (const lamp of ['red', 'yellow', 'green']) box.append(el('i', lamp === level ? `is-${lamp} on` : `is-${lamp}`));
    return box;
  }

  const isOver = (w) => new Date(w.end).getTime() <= Date.now();

  function warningRow(w) {
    const row = el('li');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    head.append(light(w.level), el('b', null, w.title));
    const ended = isOver(w);
    const started = new Date(w.start).getTime() <= Date.now();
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
    return row;
  }

  /* One read for both pages: the warnings, and whether their desk is open. */
  async function loadFurcasters() {
    try {
      const data = await api('/furcasters');
      const pw = data.password || {};
      $('furcaster-password-state').textContent = pw.set
        ? `A password is set${pw.set_at ? ` (since ${when.format(new Date(pw.set_at * 1000))})` : ''}: their desk is open.`
        : 'No password: their desk is closed. Set one and give it to your furcasters.';
      $('furcaster-close').hidden = !pw.set;
      const list = $('furcaster-warnings');
      list.innerHTML = '';
      if (!data.warnings.length) list.append(el('li', 'note', 'None so far.'));
      // On now and coming first, then the ones that are over.
      const sorted = data.warnings.filter((w) => !isOver(w)).concat(data.warnings.filter(isOver));
      for (const w of sorted) list.append(warningRow(w));
      A.count('warnings', data.warnings.filter((w) => !isOver(w)).length);
    } catch (problem) {
      $('furcaster-password-state').textContent = problem.message;
    }
  }

  /* ------------------------------------------------------------ furcasters: their password */

  A.passwordForm('furcaster-password-form', 'furcaster-password-message', 'furcaster', loadFurcasters);

  twice($('furcaster-close'), 'Click again: no furcaster can log in', async () => {
    await api('/password', { method: 'POST', body: { role: 'furcaster', password: '' } });
    loadFurcasters();
  });

  /* ------------------------------------------------------------ furcasters: the second factor */

  const SECOND = {
    ready: ['Ready', 'is-ok', (p) => `Since ${when.format(new Date(p.since * 1000))}`],
    waiting: ['Has a setup code', 'is-late', (p) => `Good until ${whenTime.format(new Date(p.until * 1000))}`],
    none: ['Not set up', 'is-quiet', (p) => `Last at the desk ${when.format(new Date(p.seen * 1000))}`],
  };

  function secondRow(person, hours) {
    const [word, look, more] = SECOND[person.state];
    const row = el('li');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    head.append(el('b', null, person.name), tag(word, look));
    what.append(head, el('p', null, more(person)));
    const actions = el('div', 'do');
    const give = el('button', 'press is-small', { ready: 'New phone', waiting: 'New setup code', none: 'Give a setup code' }[person.state]);
    give.type = 'button';
    const run = async () => {
      try {
        const data = await api(`/furcasters/second/${encodeURIComponent(person.id)}/invite`, { method: 'POST' });
        drawSecond(data);
        $('second-code-for').textContent = `Setup code for ${person.name}`;
        $('second-code-text').textContent = data.code;
        $('second-code-note').textContent = `Tell them in person or by phone, not through Discord: whoever has their Discord account could read it there. Good once, for ${hours} hours, and shown only now.`;
        $('second-code').hidden = false;
        $('second-code').scrollIntoView({ block: 'nearest' });
      } catch (problem) {
        say($('second-message'), problem.message, 'error');
      }
    };
    // Someone's working phone stops with it: that asks twice.
    if (person.state === 'ready') twice(give, 'Click again: the old phone stops', run);
    else give.addEventListener('click', run);
    actions.append(give);
    row.append(what, actions);
    return row;
  }

  function drawSecond(data) {
    $('second-on').checked = data.required;
    const list = $('second-people');
    list.replaceChildren(...data.people.map((p) => secondRow(p, data.hours)));
    if (!data.people.length) list.append(el('li', 'note', 'Nobody yet. A furcaster shows up here after logging in to the desk with Discord.'));
    const ready = data.people.filter((p) => p.state === 'ready').length;
    say($('second-message'), data.required && !ready ? 'Nobody is ready yet: only you can post advisories, from the admin.' : '', 'warn');
  }

  async function loadSecond() {
    $('second-code').hidden = true;
    try {
      drawSecond(await api('/furcasters/second'));
    } catch (problem) {
      say($('second-message'), problem.message, 'error');
    }
  }

  $('second-on').addEventListener('change', async (event) => {
    const box = event.currentTarget;
    try {
      drawSecond(await api('/furcasters/second', { method: 'PUT', body: { required: box.checked } }));
    } catch (problem) {
      box.checked = !box.checked;
      say($('second-message'), problem.message, 'error');
    }
  });

  A.section('warnings', { show: loadFurcasters, counts: loadFurcasters });
  A.section('furcasters', {
    show: () => {
      loadFurcasters();
      loadSecond();
    },
  });

  /* ------------------------------------------------------------ feedback (2026-12-13: the slider) */

  /* 1 to 5, as the slider under each forecast says them (static/feedback.js). */
  const SCALE = { 1: 'Very unhappy', 2: 'Unhappy', 3: 'Okay', 4: 'Happy', 5: 'Very happy' };

  /* The slider's own faces (the same drawing as static/feedback.js): the
     mouth a curve from corner to corner, pulled up for a frown, down for a
     smile; worried brows at 1, laughing eyes and a grin at 5. */
  const MOUTH_PULL = { 1: 23, 2: 28, 3: 32, 4: 37 };
  function face(n) {
    const box = el('span', `fb-face fb-${n}`);
    const eyes = n === 5
      ? '<path class="fb-line" d="M13.5 21.5q3.5-4.5 7 0M27.5 21.5q3.5-4.5 7 0"/>'
      : '<circle cx="17" cy="20" r="2.7"/><circle cx="31" cy="20" r="2.7"/>';
    const brows = n === 1 ? '<path class="fb-line" d="M12 15.5l7-3M36 15.5l-7-3"/>' : '';
    const mouth = n === 5
      ? '<path d="M14 29q10 14 20 0z"/>'
      : `<path class="fb-line" d="M15 32Q24 ${MOUTH_PULL[n]} 33 32"/>`;
    box.innerHTML = `<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false"><circle class="fb-skin" cx="24" cy="24" r="22"/>${brows}${eyes}${mouth}</svg>`;
    return box;
  }

  /* How the answers spread from 1 to 5: one bar, a part per step as wide
     as its share, the count on each part that has room. */
  function spread(distribution, count) {
    const bar = el('div', 'fb-spread');
    bar.setAttribute('role', 'img');
    const words = [];
    for (let n = 1; n <= 5; n++) {
      const many = Number(distribution[String(n)] || 0);
      words.push(`${SCALE[n]}: ${many}`);
      if (!many) continue;
      const part = el('span', `fb-part fb-${n}`, many / count >= 0.08 ? String(many) : '');
      part.style.flexGrow = String(many);
      part.title = `${SCALE[n]}: ${many}`;
      bar.append(part);
    }
    bar.setAttribute('aria-label', words.join(', '));
    return bar;
  }

  function summaryRow(entry, names) {
    const row = el('li', 'fb-row');
    const step = Math.min(5, Math.max(1, Math.round(entry.average)));
    row.append(face(step));
    const what = el('div', 'what');
    what.append(el('b', null, names[entry.event] || entry.event));
    const bits = [`${entry.count} answer${entry.count === 1 ? '' : 's'}`];
    if (entry.texts) bits.push(`${entry.texts} wrote something`);
    // Likes and dislikes from before the slider count as 4 and 2.
    const old = entry.old || {};
    const many = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
    if (old.likes || old.dislikes) bits.push(`with ${many(old.likes || 0, 'like')} and ${many(old.dislikes || 0, 'dislike')} from before the slider`);
    if (entry.last) bits.push(`last ${whenTime.format(new Date(entry.last * 1000))}`);
    what.append(el('p', null, bits.join(', ')));
    row.append(what);
    const score = el('div', 'fb-score');
    score.append(el('b', null, entry.average.toFixed(1)), el('small', null, SCALE[step]));
    row.append(score, spread(entry.distribution || {}, entry.count));
    return row;
  }

  /* On a hub: one row per event of another instance, the same face, score
     and bar. Only approved ones show on the hub; the rest are greyed here. */
  const HUB_STATUS = { approved: 0, pending: 1, rejected: 2 };
  function hubRow(entry) {
    const row = el('li', `fb-row${entry.status === 'approved' ? '' : ' is-muted'}`);
    const count = Number(entry.count || 0);
    const average = Number(entry.average || 0);
    const step = Math.min(5, Math.max(1, Math.round(average || 3)));
    row.append(face(step));
    const what = el('div', 'what');
    const name = el('b');
    const link = el('a', null, entry.name || entry.slug);
    link.href = `${String(entry.base_url || '').replace(/\/$/, '')}/e/${encodeURIComponent(entry.slug)}`;
    link.target = '_blank';
    link.rel = 'noopener';
    name.append(link);
    if (entry.status === 'pending') name.append(tag('Waiting', 'is-quiet'));
    if (entry.status === 'rejected') name.append(tag('Not shown', 'is-quiet'));
    what.append(name);
    const bits = [entry.instance_name || entry.instance, `${count} answer${count === 1 ? '' : 's'}`];
    if (entry.updated) bits.push(`updated ${entry.updated}`);
    what.append(el('p', null, bits.join(', ')));
    row.append(what);
    const score = el('div', 'fb-score');
    score.append(el('b', null, count ? average.toFixed(1) : '-'), el('small', null, count ? SCALE[step] : ''));
    row.append(score, spread(entry.distribution || {}, count || 1));
    return row;
  }

  function showHub(data) {
    $('feedback-hub-card').hidden = !data.hub_enabled;
    if (!data.hub_enabled) return;
    const list = $('feedback-hub');
    list.innerHTML = '';
    const rows = (data.hub || []).slice().sort((a, b) => (HUB_STATUS[a.status] || 0) - (HUB_STATUS[b.status] || 0));
    if (!rows.length) list.append(el('li', 'note', 'None so far: instances share their totals when they switch it on.'));
    for (const entry of rows) list.append(hubRow(entry));
  }

  // Sharing the totals with the hub: the same setting as under System.
  $('feedback-share').addEventListener('change', async () => {
    const on = $('feedback-share').checked;
    try {
      await api('/hublink', { method: 'PUT', body: { share_feedback: on } });
      say($('feedback-message'), on
        ? 'Shared: the hub gets the totals at its next read.'
        : 'Not shared any more: the hub drops the totals at its next read.', on ? 'ok' : 'warn');
    } catch (problem) {
      $('feedback-share').checked = !on;
      say($('feedback-message'), problem.message, 'error');
    }
  });

  function textRow(t, names) {
    const row = el('li');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    if (t.happy) head.append(face(t.happy), el('span', 'fb-word', SCALE[t.happy]));
    head.append(el('b', null, names[t.event] || t.event), el('small', 'note', whenTime.format(new Date(t.at * 1000))));
    what.append(head, el('p', null, t.text));
    const actions = el('div', 'do');
    const remove = el('button', 'press is-small is-danger', 'Delete');
    remove.type = 'button';
    twice(remove, 'Click again to delete', async () => {
      await api(`/feedback/${t.id}`, { method: 'DELETE' });
      loadFeedback();
    });
    actions.append(remove);
    row.append(what, actions);
    return row;
  }

  async function loadFeedback() {
    try {
      const both = await Promise.all([api('/feedback'), A.events.names()]);
      const data = both[0];
      const names = both[1];
      say($('feedback-message'), '');
      const counts = $('feedback-events');
      const texts = $('feedback-texts');
      counts.innerHTML = '';
      texts.innerHTML = '';
      if (data.summary) {
        if (!data.summary.length) counts.append(el('li', 'note', 'None so far.'));
        for (const entry of data.summary) counts.append(summaryRow(entry, names));
      } else {
        // An older server without the summary: the likes and dislikes.
        if (!data.events.length) counts.append(el('li', 'note', 'None so far.'));
        for (const e of data.events) {
          const row = el('li');
          const what = el('div', 'what');
          what.append(el('b', null, names[e.event] || e.event), el('p', null, `${e.up} liked it, ${e.down} did not`));
          row.append(what);
          counts.append(row);
        }
      }
      if (!data.texts.length) texts.append(el('li', 'note', 'None so far.'));
      for (const t of data.texts) texts.append(textRow(t, names));
      $('feedback-share').checked = Boolean(data.share_feedback);
      showHub(data);
    } catch (problem) {
      say($('feedback-message'), problem.message, 'error');
    }
  }

  A.section('feedback', { show: loadFeedback });
})(window.FW_ADMIN);
