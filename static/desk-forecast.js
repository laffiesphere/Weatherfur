/* The furcaster desk: a forecast in your own words (part of the desk, see
   desk-core.js; app/forecasts.py, 2026-12-26).

   The write part has two sides, Advisory and Forecast. The forecast side is
   a headline, the text and the day it is about, a preview as the event page
   shows it, and under it the ones already written for this event, to change
   or delete. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const form = $('fc-form');
  const pane = $('pane-write');

  let data = { forecasts: [], events: {} };
  let day = '';
  let editing = null; // the id of the forecast being changed

  const about = () => data.events[(D.currentEvent() || {}).slug] || null;

  function side(name) {
    pane.classList.toggle('is-forecast', name === 'forecast');
    for (const b of $('dk-side').querySelectorAll('button')) {
      const on = b.dataset.side === name;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    if (name === 'forecast') load();
  }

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
    const name = D.authorName();
    const face = (D.state.session.profiles || []).find((p) => p.name === name) || {};
    $('fc-preview').replaceChildren(FW_FORECAST.card({
      author: name || 'you', author_icon: face.icon, day,
      title: form.title.value.trim() || 'Your headline', text: form.text.value.trim(),
    }, { lang: 'en', plain: true, open: true }));
  }

  function clear() {
    editing = null;
    day = '';
    form.reset();
    $('fc-heading').textContent = 'New forecast';
    $('fc-post').textContent = 'Publish forecast';
    $('fc-cancel').hidden = true;
    renderDays();
    preview();
  }

  function edit(f) {
    editing = f.id;
    day = f.day;
    form.title.value = f.title;
    form.text.value = f.text;
    D.setAuthor(f.author);
    $('fc-heading').textContent = 'Change forecast';
    $('fc-post').textContent = 'Save change';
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
        if (editing === f.id) clear();
      } catch (problem) {
        D.say($('fc-message'), problem.message, 'error');
      }
      load();
    });
    acts.append(remove);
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

  async function publish(event) {
    event.preventDefault();
    const message = $('fc-message');
    const chosen = D.currentEvent();
    const author = D.authorName();
    const title = form.title.value.trim();
    const text = form.text.value.trim();
    const missing = !chosen ? 'There is no event to forecast for: the admin adds them.'
      : !author ? 'Say who you are: pick your name at the top or type it.'
        : !title ? 'Give it a headline.'
          : !text ? 'Write your forecast.' : '';
    if (missing) {
      D.say(message, missing, 'error');
      return;
    }
    D.rememberName(author);
    const body = { event: chosen.slug, day, title, text, author };
    $('fc-post').disabled = true;
    try {
      if (editing) await D.api(`/forecasts/${encodeURIComponent(editing)}`, { method: 'PUT', body });
      else await D.api('/forecasts', { method: 'POST', body });
      const done = editing ? 'Changed.' : 'Published.';
      clear();
      D.say(message, `${done} The event page shows it within two minutes.`, 'ok');
      await load();
    } catch (problem) {
      D.say(message, `Not published: ${problem.message}`, 'error');
    } finally {
      $('fc-post').disabled = false;
    }
  }

  for (const b of $('dk-side').querySelectorAll('button')) b.addEventListener('click', () => side(b.dataset.side));
  form.addEventListener('submit', publish);
  form.addEventListener('input', preview);
  $('fc-cancel').addEventListener('click', clear);

  D.on('start', (session) => {
    // A login whose role does not include forecasts gets no such side.
    const may = !session.can || session.can.indexOf('forecasts') !== -1;
    $('dk-side').hidden = !may;
    side('advisory');
  });
  D.on('author', preview);
  D.on('event', () => {
    D.say($('fc-message'), '');
    // Words about one event are not another's: a change under way is dropped.
    if (editing && !data.forecasts.some((f) => f.id === editing && f.event === (D.currentEvent() || {}).slug)) clear();
    render();
  });
})();
