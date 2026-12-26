/* The furcaster desk: which furcaster is at the event, and when (part of the
   desk, see desk-core.js; app/duties.py). Times are the event's own, as
   typed: no time zone of this device comes into it. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const form = $('du-form');
  let duties = [];
  let editing = null; // the id of the one being changed

  const who = D.chooser($('du-who'), () => {});

  /** The event's time there, for a datetime-local field. */
  function there(at, zone) {
    const parts = {};
    for (const p of new Intl.DateTimeFormat('en-GB', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(at))) parts[p.type] = p.value;
    return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
  }

  /** "Sat 2 Jan, 10:00" of a time without a zone. */
  const said = (text) => new Date(`${text}Z`).toLocaleString('en-GB', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  /** Empty again: whoever is at the desk, for the whole event. */
  function clear() {
    const chosen = D.currentEvent();
    editing = null;
    form.reset();
    if (chosen) {
      form.start.value = there(chosen.start, chosen.timezone);
      form.end.value = there(chosen.end, chosen.timezone);
    }
    $('du-zone').textContent = chosen ? `the time there, ${chosen.timezone.replace(/_/g, ' ')}` : '';
    who.set(D.me());
    $('du-post').textContent = 'Assign';
    $('du-cancel').hidden = true;
  }

  function edit(d) {
    editing = d.id;
    who.set(d.who.map((p) => p.name));
    form.start.value = d.start_there;
    form.end.value = d.end_there;
    form.place.value = d.place;
    $('du-post').textContent = 'Save change';
    $('du-cancel').hidden = false;
    D.say($('du-message'), '');
    $('du-part').scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  function entry(d) {
    const item = el('article', `dk-post${d.over ? ' is-ended' : ''}`);
    const words = el('div', 'du-entry');
    words.append(FW_ASK.people(d.who, null), el('span', null, `${said(d.start_there)} to ${said(d.end_there)}${d.place ? `, ${d.place}` : ''}`));
    const acts = el('div', 'dk-acts');
    if (!d.over) {
      const change = el('button', 'dk-act', 'Edit');
      change.type = 'button';
      change.addEventListener('click', () => edit(d));
      acts.append(change);
    }
    const remove = el('button', 'dk-act is-danger', 'Delete');
    remove.type = 'button';
    D.twice(remove, 'Tap again', async () => {
      try {
        await D.api(`/duties/${encodeURIComponent(d.id)}`, { method: 'DELETE' });
        if (editing === d.id) clear();
      } catch (problem) {
        D.say($('du-message'), problem.message, 'error');
      }
      load();
    });
    acts.append(remove);
    item.append(words, acts);
    return item;
  }

  function render() {
    const chosen = D.currentEvent();
    const mine = duties.filter((d) => chosen && d.event === chosen.slug);
    $('du-list-head').hidden = !mine.length;
    $('du-list').replaceChildren(...mine.map(entry));
  }

  async function load() {
    try {
      duties = (await D.api('/duties')).duties;
    } catch (problem) {
      D.say($('du-message'), problem.message, 'error');
      return;
    }
    render();
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = $('du-message');
    const chosen = D.currentEvent();
    const names = who.value();
    const missing = !chosen ? 'There is no event: the admin adds them.'
      : !names.length ? 'Pick who.'
        : !form.start.value || !form.end.value ? 'Say from when until when.' : '';
    if (missing) {
      D.say(message, missing, 'error');
      return;
    }
    const body = { event: chosen.slug, who: names, start: form.start.value, end: form.end.value, place: form.place.value.trim() };
    $('du-post').disabled = true;
    try {
      if (editing) await D.api(`/duties/${encodeURIComponent(editing)}`, { method: 'PUT', body });
      else await D.api('/duties', { method: 'POST', body });
      clear();
      D.say(message, 'Saved. The event page shows it within two minutes.', 'ok');
      await load();
    } catch (problem) {
      D.say(message, `Not saved: ${problem.message}`, 'error');
    } finally {
      $('du-post').disabled = false;
    }
  });
  $('du-cancel').addEventListener('click', clear);

  D.on('side', (name) => { if (name === 'duties') load(); });
  D.on('author', () => { if (!editing) who.set(D.me()); });
  D.on('event', () => {
    D.say($('du-message'), '');
    clear();
    render();
  });
})();
