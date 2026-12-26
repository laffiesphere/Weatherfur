/* The furcaster desk: what is posted (part of the desk, see desk-core.js).

   Every furcaster warning of this instance in three sections, On now,
   Coming and Ended, each with the same heading and a count, each warning
   as the pages show it, with big buttons to act on it: one hour longer,
   edit (fills the form, desk-write.js), end now, delete (tap twice). The
   ended ones fold away. Fetched again after every change and once a
   minute. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const REFRESH_MS = 60000;

  const opened = new Set(); // the warnings shown with all their words

  /** 'live', 'coming' or 'ended'. */
  function stage(w, now) {
    if (new Date(w.end).getTime() <= now) return 'ended';
    return new Date(w.start).getTime() <= now ? 'live' : 'coming';
  }
  const STAGE_WORD = { live: 'On now', coming: 'Coming', ended: 'Ended' };
  const STAGES = ['live', 'coming', 'ended'];

  /** Trouble with a button here is said here, not in the write part. */
  const oops = (problem) => D.say($('live-message'), problem.message, 'error');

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
      oops(problem);
    }
    load();
  }

  async function endNow(w) {
    try {
      await D.api(`/warnings/${encodeURIComponent(w.id)}/end`, { method: 'POST' });
    } catch (problem) {
      oops(problem);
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
        oops(problem);
      }
      D.emit('deleted', w.id);
      load();
    });
    row.append(remove);
    return row;
  }

  /** One warning: the card as the pages show it and the buttons under it.
      The section says where it stands; the event's name only shows when it
      is not the one picked at the top. */
  function entry(w, where) {
    const item = el('article', `dk-post is-${where}`);
    const chosen = D.currentEvent();
    if (!chosen || chosen.slug !== w.event) item.append(el('p', 'dk-post-event', D.eventName(w.event)));
    const card = D.card(Object.assign({}, w, { active: where === 'live' }));
    // Small on the desk: a click or Enter shows all of its words. The list is
    // drawn again every minute, so what is open is kept by id.
    const open = (on) => {
      item.classList.toggle('is-open', on);
      card.setAttribute('aria-expanded', String(on));
      if (on) opened.add(w.id);
      else opened.delete(w.id);
    };
    card.tabIndex = 0;
    card.setAttribute('role', 'button');
    card.addEventListener('click', () => open(!opened.has(w.id)));
    card.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      open(!opened.has(w.id));
    });
    open(opened.has(w.id));
    item.append(card, actions(w, where === 'ended'));
    return item;
  }

  /** "On now 2": the same heading for every section, a dot in its colour. */
  function sectionHead(where, count, tag) {
    const head = el(tag, 'dk-sec-head');
    head.append(el('i', 'dk-sec-dot'), document.createTextNode(STAGE_WORD[where]), el('span', 'dk-count', String(count)));
    return head;
  }

  let timer = null;
  let endedOpen = false; // the fold stays as it was when the list is drawn again

  /** On now and Coming as open sections; Ended folds, as it was left. */
  function section(where, items) {
    const ended = where === 'ended';
    const box = el(ended ? 'details' : 'section', `dk-sec dk-post-sec is-${where}`);
    box.append(sectionHead(where, items.length, ended ? 'summary' : 'h3'));
    if (ended) {
      box.open = endedOpen;
      box.addEventListener('toggle', () => { endedOpen = box.open; });
    }
    for (const w of items) box.append(entry(w, where));
    return box;
  }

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
    const by = { live: [], coming: [], ended: [] };
    const sorted = data.warnings.slice().sort((a, b) => String(a.start).localeCompare(String(b.start)));
    for (const w of sorted) by[stage(w, now)].push(w);
    by.ended.sort((a, b) => String(b.end).localeCompare(String(a.end))); // the latest to end first
    const open = by.live.length + by.coming.length;
    list.innerHTML = '';
    $('posted-count').textContent = open ? String(open) : '';
    $('tab-count').textContent = open ? String(open) : '';
    if (!open) list.append(el('p', 'dk-note', 'Nothing on the pages now. What you post shows here, to change or end it.'));
    for (const where of STAGES) {
      if (by[where].length) list.append(section(where, by[where]));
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
