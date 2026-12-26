/* The furcaster desk: a forecast in your own words (part of the desk, see
   desk-core.js; app/forecasts.py, 2026-12-26).

   A headline, the text, the day it is about and who signs it, a preview as
   the event page shows it, and under it the ones already written for this
   event. Any of them can be worked on by everyone at the desk; a draft waits
   there until someone publishes it. When two save the same one, the second
   is told and keeps their words in the form. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const form = $('fc-form');

  let data = { forecasts: [], events: {} };
  let day = '';
  let editing = null; // the forecast being changed, as it was opened

  const about = () => data.events[(D.currentEvent() || {}).slug] || null;

  const signed = D.chooser($('fc-signed'), preview);

  function renderDays() {
    const host = $('fc-days');
    host.innerHTML = '';
    const days = (about() || {}).days || [];
    if (day && days.indexOf(day) === -1) day = '';
    for (const value of [''].concat(days.length > 1 ? days : [])) {
      const b = el('button', value === day ? 'on' : '', FW_FORECAST.dayName(value, { lang: 'en' }));
      b.type = 'button';
      b.setAttribute('aria-pressed', value === day ? 'true' : 'false');
      b.addEventListener('click', () => {
        day = value;
        renderDays();
        preview();
      });
      host.append(b);
    }
  }

  function preview() {
    $('fc-title-count').textContent = form.title.value.length;
    $('fc-text-count').textContent = form.text.value.length;
    const names = signed.value();
    $('fc-preview').replaceChildren(FW_FORECAST.card({
      authors: names.length ? names.map(D.person) : [{ name: 'Nobody yet' }], day,
      title: form.title.value.trim() || 'Your headline', text: form.text.value.trim(),
    }, { lang: 'en', plain: true, open: true }));
  }

  function clear() {
    editing = null;
    day = '';
    form.reset();
    $('fc-heading').textContent = 'New forecast';
    $('fc-post').textContent = 'Publish forecast';
    $('fc-draft').textContent = 'Save as draft';
    $('fc-cancel').hidden = true;
    signed.set(D.me());
    renderDays();
    preview();
  }

  function edit(f) {
    editing = f;
    day = f.day;
    form.title.value = f.title;
    form.text.value = f.text;
    // Whoever works on a draft signs it too, unless they untick themselves.
    const names = f.authors.map((p) => p.name);
    signed.set(f.draft ? names.concat(D.me()) : names);
    $('fc-heading').textContent = f.draft ? 'Work on the draft' : 'Change forecast';
    $('fc-post').textContent = f.draft ? 'Publish forecast' : 'Save change';
    $('fc-draft').textContent = f.draft ? 'Save draft' : 'Take off the page';
    $('fc-cancel').hidden = false;
    D.say($('fc-message'), '');
    renderDays();
    preview();
    $('fc-part').scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  function entry(f) {
    const item = el('article', `dk-post${f.over ? ' is-ended' : ''}`);
    const acts = el('div', 'dk-acts');
    if (!f.over) {
      const change = el('button', 'dk-act', 'Edit');
      change.type = 'button';
      change.addEventListener('click', () => edit(f));
      acts.append(change);
    }
    const remove = el('button', 'dk-act is-danger', 'Delete');
    remove.type = 'button';
    D.twice(remove, 'Tap again', async () => {
      try {
        await D.api(`/forecasts/${encodeURIComponent(f.id)}`, { method: 'DELETE' });
        if (editing && editing.id === f.id) clear();
      } catch (problem) {
        D.say($('fc-message'), problem.message, 'error');
      }
      load();
    });
    acts.append(remove);
    if (f.draft) item.append(el('p', 'dk-draft', 'Draft, not on the page yet'));
    item.append(FW_FORECAST.card(f, { lang: 'en', plain: true, open: true }), acts);
    return item;
  }

  function render() {
    const chosen = D.currentEvent();
    const here = about();
    const closed = Boolean(here && !here.allowed);
    // Where the weather law forbids it, why, instead of the form.
    form.hidden = closed;
    $('fc-law').hidden = !closed;
    $('fc-law').textContent = closed ? here.note : '';
    const mine = data.forecasts.filter((f) => chosen && f.event === chosen.slug);
    $('fc-list-head').hidden = !mine.length;
    $('fc-list').replaceChildren(...mine.map(entry));
    renderDays();
    preview();
  }

  async function load() {
    try {
      data = await D.api('/forecasts');
    } catch (problem) {
      D.say($('fc-message'), problem.message, 'error');
      return;
    }
    render();
  }

  async function save(draft) {
    const message = $('fc-message');
    const chosen = D.currentEvent();
    const authors = signed.value();
    const title = form.title.value.trim();
    const text = form.text.value.trim();
    const missing = !chosen ? 'There is no event to forecast for: the admin adds them.'
      : !authors.length ? 'Pick who signs it.'
        : !title ? 'Give it a headline.'
          : !text ? 'Write your forecast.' : '';
    if (missing) {
      D.say(message, missing, 'error');
      return;
    }
    if (D.me().length) D.rememberName(D.authorName());
    const body = { event: chosen.slug, day, title, text, authors, draft, base: editing ? editing.updated : '' };
    $('fc-post').disabled = $('fc-draft').disabled = true;
    try {
      if (editing) await D.api(`/forecasts/${encodeURIComponent(editing.id)}`, { method: 'PUT', body });
      else await D.api('/forecasts', { method: 'POST', body });
      clear();
      D.say(message, draft ? 'Saved as a draft. The others at the desk can work on it now.'
        : 'Published. The event page shows it within two minutes.', 'ok');
      await load();
    } catch (problem) {
      if (problem.status === 409) {
        // Their version is in the list now; the words here stay in the form.
        const id = editing.id;
        await load();
        editing = data.forecasts.find((f) => f.id === id) || null;
        D.say(message, 'Not saved: someone else changed it in the meantime. Their version is below, yours is still in the form. Saving again replaces theirs.', 'error');
      } else D.say(message, `Not saved: ${problem.message}`, 'error');
    } finally {
      $('fc-post').disabled = $('fc-draft').disabled = false;
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    save(false);
  });
  $('fc-draft').addEventListener('click', () => save(true));
  form.addEventListener('input', preview);
  $('fc-cancel').addEventListener('click', clear);

  D.on('start', clear);
  D.on('side', (name) => { if (name === 'forecast') load(); });
  D.on('author', () => { if (!editing) signed.set(D.me()); });
  D.on('event', () => {
    D.say($('fc-message'), '');
    // Words about one event are not another's: a change under way is dropped.
    if (editing && editing.event !== (D.currentEvent() || {}).slug) clear();
    render();
  });
})();
