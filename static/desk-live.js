/* The furcaster desk: what is posted (part of the desk, see desk-core.js).

   Every furcaster warning of this instance, on now first, then the coming
   ones, each as the pages show it, with big buttons to act on it: one hour
   longer, edit (fills the form, desk-write.js), end now, delete (tap
   twice). Ended ones fold away under "Ended". Fetched again after every
   change and once a minute. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const REFRESH_MS = 60000;

  /** 'live', 'coming' or 'ended'. */
  function stage(w, now) {
    if (new Date(w.end).getTime() <= now) return 'ended';
    return new Date(w.start).getTime() <= now ? 'live' : 'coming';
  }
  const STAGE_WORD = { live: 'On now', coming: 'Coming', ended: 'Ended' };

  function button(text, title, run) {
    const b = el('button', 'dk-act', text);
    b.type = 'button';
    if (title) b.title = title;
    if (run) b.addEventListener('click', run);
    return b;
  }

  /** One hour longer, without opening the form. */
  async function longer(w, b) {
    const body = {
      event: w.event, kind: w.kind, level: w.level, title: w.title, text: w.text || '',
      start: w.start, end: new Date(new Date(w.end).getTime() + 3600000).toISOString(), author: w.author,
    };
    b.disabled = true;
    try {
      await D.api(`/warnings/${encodeURIComponent(w.id)}`, { method: 'PUT', body });
    } catch (problem) {
      D.say($('post-message'), problem.message, 'error');
    }
    load();
  }

  async function endNow(w) {
    try {
      await D.api(`/warnings/${encodeURIComponent(w.id)}/end`, { method: 'POST' });
    } catch (problem) {
      D.say($('post-message'), problem.message, 'error');
    }
    load();
  }

  function actions(w, ended) {
    const row = el('div', 'dk-acts');
    if (!ended) {
      const plus = button('+1 h', 'It lasts an hour longer');
      plus.addEventListener('click', () => longer(w, plus));
      row.append(
        plus,
        button('Edit', 'Change it in the form', () => D.edit(w)),
        button('End now', 'Ends it now: it leaves the pages', () => endNow(w))
      );
    }
    const remove = button('Delete', 'Gone for good: tap twice');
    remove.classList.add('is-danger');
    D.twice(remove, 'Tap again', async () => {
      try {
        await D.api(`/warnings/${encodeURIComponent(w.id)}`, { method: 'DELETE' });
      } catch (problem) {
        D.say($('post-message'), problem.message, 'error');
      }
      D.emit('deleted', w.id);
      load();
    });
    row.append(remove);
    return row;
  }

  function entry(w, now) {
    const where = stage(w, now);
    const item = el('article', `dk-post is-${where}`);
    const head = el('p', 'dk-post-head');
    head.append(el('span', `dk-state is-${where}`, STAGE_WORD[where]));
    // The event's name only when it is not the one picked at the top.
    const chosen = D.currentEvent();
    if (!chosen || chosen.slug !== w.event) head.append(el('span', 'dk-post-event', D.eventName(w.event)));
    item.append(head, D.card(Object.assign({}, w, { active: where === 'live' })), actions(w, where === 'ended'));
    return item;
  }

  let timer = null;
  let endedOpen = false; // the fold stays as it was when the list is drawn again

  async function load() {
    const list = $('warning-rows');
    clearTimeout(timer);
    timer = setTimeout(load, REFRESH_MS);
    let data;
    try {
      data = await D.api('/warnings');
    } catch (problem) {
      list.innerHTML = '';
      list.append(el('p', 'dk-note', problem.message));
      return;
    }
    const now = Date.now();
    const rank = { live: 0, coming: 1, ended: 2 };
    const sorted = data.warnings.slice().sort((a, b) => rank[stage(a, now)] - rank[stage(b, now)] || String(a.start).localeCompare(String(b.start)));
    const open = sorted.filter((w) => stage(w, now) !== 'ended');
    const ended = sorted.filter((w) => stage(w, now) === 'ended');
    list.innerHTML = '';
    $('posted-count').textContent = open.length ? String(open.length) : '';
    $('tab-count').textContent = open.length ? String(open.length) : '';
    if (!open.length) list.append(el('p', 'dk-note', 'Nothing on the pages now. What you post shows here, to change or end it.'));
    for (const w of open) list.append(entry(w, now));
    if (ended.length) {
      const fold = el('details', 'dk-fold dk-ended');
      fold.open = endedOpen;
      fold.addEventListener('toggle', () => { endedOpen = fold.open; });
      fold.append(el('summary', null, `Ended (${ended.length})`));
      for (const w of ended) fold.append(entry(w, now));
      list.append(fold);
    }
    D.emit('warnings', data.warnings);
  }

  D.on('start', load);
  D.on('changed', load);
  // The event's name shows on the others' warnings: draw again on a new pick.
  D.on('event', () => {
    if (D.state.events.length && $('warning-rows').childElementCount) load();
  });
})();
