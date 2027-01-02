/* The furcaster desk: writing a warning (part of the desk, see desk-core.js).

   Templates first, in sections by what they are about (the kind groups
   the server sends: Storms, Rain and water, ...): one tap fills everything,
   then Post. Until then only the templates show; a template or "Write your
   own" opens the fields, in the order a furcaster thinks: how serious (the
   traffic light: green good to know, yellow take care, red act now), what
   about, the words, when. A preview shows the card exactly as the pages
   will, and the Post button stays at the foot of the part. Changing a
   posted warning uses the same form (edit, called from desk-live.js).
   ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const form = $('post-form');
  const LIGHTS = ['green', 'yellow', 'red'];

  let level = 'yellow';
  let kind = 'thunderstorm';
  let editing = null; // the id of the warning being changed
  let was = null; // and that warning as it was posted
  let kindsOpen = false;
  let titleAuto = true; // the headline is ours until someone types in it

  /* ---------- templates ---------- */

  /** One tap fills the form: level, kind, headline, what to do, how long. */
  const TEMPLATES = [
    { level: 'red', kind: 'thunderstorm', hours: 2, title: 'Thunderstorm close: suits inside', text: 'Lightning within reach. Take suits and heads inside, the outdoor programme pauses.' },
    { level: 'yellow', kind: 'thunderstorm', ahead: 2, hours: 4, title: 'Thunderstorms possible later', text: 'Keep an eye on the sky and a way inside close by.' },
    { level: 'yellow', kind: 'heavy_rain', hours: 3, title: 'Heavy showers: covers ready', text: 'Rain covers for suits and props. Paths get slippery.' },
    { level: 'yellow', kind: 'gusts', hours: 3, title: 'Storm gusts: hold on to heads and props', text: 'Signs and light props can fly. Take care on open ground.' },
    { level: 'yellow', kind: 'heat', hours: 6, title: 'Heat: short suit rounds', text: 'Suit in short rounds, drink often, use the headless lounge.' },
    { level: 'red', kind: 'heat', hours: 4, title: 'Strong heat: no fullsuits outside', text: 'Stay in the shade or indoors. Breaks every 20 minutes.' },
    { level: 'yellow', kind: 'ice', hours: 6, title: 'Slippery ground outside', text: 'Paws have little grip. Walk slowly, use the gritted paths.' },
    // Its own section, last: "Anything else" would hide the all clear.
    { level: 'green', kind: 'other', hours: 2, title: 'All clear again', text: 'The weather has settled. Enjoy the con.', section: 'All clear' },
  ];

  /** The kinds most posts are about, first, with a line icon each. */
  const COMMON = ['thunderstorm', 'heavy_rain', 'gusts', 'heat', 'sun', 'cold', 'ice', 'fog', 'other'];
  const ICONS = {
    thunderstorm: '<path d="M7 15a4 4 0 0 1 .5-8 5 5 0 0 1 9.6 1.4A3.3 3.3 0 0 1 17 15"/><path d="M12.5 12l-2.5 4h3l-2 4"/>',
    heavy_rain: '<path d="M7 13a4 4 0 0 1 .5-8 5 5 0 0 1 9.6 1.4A3.3 3.3 0 0 1 17 13"/><path d="M8 16l-1 3M12 16l-1 3M16 16l-1 3"/>',
    gusts: '<path d="M3 8h10a2.5 2.5 0 1 0-2.5-2.5M3 12h15a3 3 0 1 1-3 3M3 16h7"/>',
    heat: '<path d="M14 14.8V5a2 2 0 1 0-4 0v9.8a4 4 0 1 0 4 0z"/><path d="M18 6v5M16 8l2-2 2 2"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/>',
    cold: '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5L12 7l2.5-2.5M9.5 19.5L12 17l2.5 2.5"/>',
    ice: '<path d="M4 18h16"/><path d="M9 15c-1-2 .5-4 2-4.5M14 8.5a1.5 1.5 0 1 0 0-.01"/><path d="M11 10.5l3.5 3.5L17 13"/>',
    fog: '<path d="M4 9h16M6 13h14M4 17h12M8 5h8"/>',
    other: '<circle cx="6" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18" cy="12" r="1.3"/>',
  };

  function icon(id) {
    const span = el('span', 'dk-icon');
    span.setAttribute('aria-hidden', 'true');
    span.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[id] || ICONS.other}</svg>`;
    return span;
  }

  /** "Act now, 2 h" or "Take care, in 2 h for 4 h". */
  const howLong = (t) => `${D.levelInfo(t.level).label}, ${t.ahead ? `in ${t.ahead} h for ` : ''}${t.hours} h`;

  function templateButton(t) {
    const button = el('button', `dk-tpl is-${t.level}`);
    button.type = 'button';
    button.style.setProperty('--c', D.levelInfo(t.level).color);
    button.append(icon(t.kind));
    const words = el('span', 'dk-tpl-words');
    words.append(el('b', null, t.title), el('small', null, howLong(t)));
    button.append(words);
    button.addEventListener('click', () => {
      useTemplate(t);
      for (const b of document.querySelectorAll('.dk-tpl')) b.classList.toggle('on', b === button);
    });
    return button;
  }

  function useTemplate(t) {
    level = t.level;
    kind = t.kind;
    renderLights();
    renderKinds();
    form.title.value = t.title;
    titleAuto = false;
    countTitle();
    form.text.value = t.text;
    setDuration(t.hours, t.ahead);
    openFields();
    preview();
    $('post-button').focus({ preventScroll: true });
  }

  /** A section: a small heading over its row of template buttons. */
  function section(name, templates, extraClass) {
    const box = el('section', `dk-tpl-sec${extraClass ? ` ${extraClass}` : ''}`);
    box.style.setProperty('--n', String(Math.min(2, templates.length)));
    box.append(el('h3', 'dk-sec-head', name));
    const row = el('div', 'dk-tpl-grid');
    for (const t of templates) row.append(templateButton(t));
    box.append(row);
    return box;
  }

  /** The templates sorted into the server's kind groups, in its order; a
      template may name its own section. With no groups (an old server) they
      stay together. */
  function sections() {
    const out = [];
    for (const group of D.state.session.kinds || []) {
      const ids = group.kinds.map((k) => k.id);
      const mine = TEMPLATES.filter((t) => !t.section && ids.indexOf(t.kind) !== -1);
      if (mine.length) out.push([group.group, mine]);
    }
    const own = {};
    for (const t of TEMPLATES) {
      if (t.section) (own[t.section] = own[t.section] || []).push(t);
    }
    for (const name of Object.keys(own)) out.push([name, own[name]]);
    return out.length ? out : [['Templates', TEMPLATES]];
  }

  function renderTemplates() {
    const host = $('templates');
    host.innerHTML = '';
    for (const [name, templates] of sections()) host.append(section(name, templates));
  }

  /** Beside the templates, the last warnings posted from this desk: one tap
      fills the form with them again, starting now, for as long as they ran. */
  function renderRecent(warnings) {
    const host = $('templates');
    const old = host.querySelector('.is-recent');
    if (old) old.remove();
    const seen = {};
    const recent = (warnings || [])
      .slice()
      .sort((a, b) => String(b.start).localeCompare(String(a.start)))
      .filter((w) => {
        const key = `${w.level}|${w.kind}|${w.title}`;
        if (seen[key]) return false;
        seen[key] = true;
        return true;
      })
      .slice(0, 4);
    if (!recent.length) return;
    const again = recent.map((w) => {
      const hours = Math.max(1, Math.min(96, Math.round((new Date(w.end) - new Date(w.start)) / 3600000)));
      return { level: w.level, kind: w.kind, hours, title: w.title, text: w.text || '' };
    });
    host.append(section('Recent', again, 'is-recent'));
  }

  /** The fields open; Cancel folds them away again. */
  function openFields() {
    $('pane-write').classList.add('is-open');
    $('post-cancel').hidden = false;
    D.say($('post-done'), '');
  }

  /* ---------- how serious: the traffic light ---------- */

  function renderLights() {
    const host = $('lights');
    host.innerHTML = '';
    for (const name of LIGHTS) {
      const info = D.levelInfo(name);
      const lamp = el('button', `dk-lamp is-${name}${name === level ? ' on' : ''}`);
      lamp.type = 'button';
      lamp.style.setProperty('--c', info.color);
      lamp.setAttribute('role', 'radio');
      lamp.setAttribute('aria-checked', name === level ? 'true' : 'false');
      lamp.append(el('span', 'dk-bulb'), el('span', 'dk-lamp-words', info.label));
      lamp.addEventListener('click', () => {
        level = name;
        renderLights();
        suggestTitle();
        preview();
      });
      host.append(lamp);
    }
    $('light-hint').textContent = D.levelInfo(level).hint;
  }

  /* ---------- what about ---------- */

  function kindButton(id, label, withIcon) {
    const chip = el('button', `dk-kind${id === kind ? ' on' : ''}${withIcon ? ' is-tile' : ''}`);
    chip.type = 'button';
    chip.setAttribute('role', 'radio');
    chip.setAttribute('aria-checked', id === kind ? 'true' : 'false');
    if (withIcon) chip.append(icon(id));
    chip.append(el('span', null, label));
    chip.addEventListener('click', () => {
      kind = id;
      renderKinds();
      suggestTitle();
      preview();
    });
    return chip;
  }

  function renderKinds() {
    const host = $('kinds');
    host.innerHTML = '';
    // The common ones as icon tiles; one picked from the rest joins them.
    const tiles = el('div', 'dk-kind-tiles');
    const shown = COMMON.slice();
    if (shown.indexOf(kind) === -1) shown.splice(shown.length - 1, 0, kind);
    for (const id of shown) tiles.append(kindButton(id, D.kindLabel(id), true));
    host.append(tiles);
    const more = $('more-kinds');
    more.setAttribute('aria-expanded', kindsOpen ? 'true' : 'false');
    more.textContent = kindsOpen ? 'Fewer kinds' : 'More kinds';
    if (!kindsOpen) return;
    for (const group of D.state.session.kinds || []) {
      const box = el('div', 'dk-kind-group');
      box.append(el('p', 'dk-kind-title', group.group));
      const chips = el('div', 'dk-kind-chips');
      for (const k of group.kinds) chips.append(kindButton(k.id, k.label, false));
      box.append(chips);
      host.append(box);
    }
  }

  /* ---------- when ---------- */

  /** The venue's date, "2027-01-02". */
  const dayOf = (date) => D.local(date).slice(0, 10);

  let zone = ''; // the time zone the two fields are in

  /** Another event, another clock: the same moments in its time. */
  function changeZone() {
    const was = zone;
    zone = D.zone();
    if (zone === was) return;
    for (const field of [form.start, form.end]) {
      if (field.value) field.value = D.local(D.fromLocal(field.value, was));
    }
    timesChanged();
    suggestTitle();
  }

  function resetTimes() {
    setDuration(3, 0);
  }

  /** Starts `ahead` hours from now and lasts `hours`. */
  function setDuration(hours, ahead) {
    const from = new Date(Date.now() + (ahead || 0) * 3600000);
    from.setSeconds(0, 0);
    form.start.value = D.local(from);
    form.end.value = D.local(new Date(from.getTime() + hours * 3600000));
    timesChanged();
  }

  /** The line under the chips: how long and from when, or what is wrong. */
  function spanNote() {
    const note = $('span-note');
    note.className = '';
    if (!form.start.value || !form.end.value) {
      note.textContent = '';
      return;
    }
    const from = D.fromLocal(form.start.value);
    const until = D.fromLocal(form.end.value);
    const hours = (until - from) / 3600000;
    let problem = '';
    if (hours <= 0) problem = 'It ends before it starts.';
    else if (hours > 96) problem = 'Four days at most. Post a new one after that.';
    else if (until.getTime() <= Date.now()) problem = 'That time is already over.';
    else if (from.getTime() - Date.now() > 6 * 3600000) problem = 'An advance advisory is at most 6 hours ahead.';
    if (problem) {
      note.textContent = problem;
      note.className = 'is-bad';
      return;
    }
    const length = hours < 1 ? `${Math.round(hours * 60)} min` : `${Math.round(hours * 10) / 10} h`;
    const sameDay = dayOf(from) === dayOf(until);
    const pre = from.getTime() > Date.now() + 5 * 60000;
    note.textContent = `${pre ? 'Advance advisory, ' : ''}${length}: ${D.whenTime.format(from)} to ${sameDay ? D.clock.format(until) : D.whenTime.format(until)}${D.away(from) ? ', venue time' : ''}`;
  }

  /** Light the chips that match the times set, so the choice shows. */
  function markChips() {
    const from = form.start.value ? D.fromLocal(form.start.value) : null;
    const until = form.end.value ? D.fromLocal(form.end.value) : null;
    const light = (button, on) => {
      button.classList.toggle('on', Boolean(on));
      button.setAttribute('aria-pressed', on ? 'true' : 'false');
    };
    for (const b of $('starts').querySelectorAll('button')) {
      const target = Date.now() + Number(b.dataset.ahead) * 3600000;
      light(b, from && Math.abs(from.getTime() - target) < 5 * 60000);
    }
    for (const b of $('quick').querySelectorAll('button')) {
      let hit = false;
      if (from && until) {
        hit = b.dataset.midnight
          ? form.end.value.slice(11, 16) === '23:59'
          : Math.abs(until - from - Number(b.dataset.hours) * 3600000) < 60000;
      }
      light(b, hit);
    }
  }

  function timesChanged() {
    spanNote();
    markChips();
  }

  function startsChip(button) {
    const from = new Date(Date.now() + Number(button.dataset.ahead) * 3600000);
    from.setSeconds(0, 0);
    // Keep the length when the start moves.
    const length = form.start.value && form.end.value ? D.fromLocal(form.end.value) - D.fromLocal(form.start.value) : 3 * 3600000;
    form.start.value = D.local(from);
    form.end.value = D.local(new Date(from.getTime() + Math.max(length, 3600000)));
  }

  function lastsChip(button) {
    const from = form.start.value ? D.fromLocal(form.start.value) : new Date();
    let until;
    if (button.dataset.midnight) {
      until = D.fromLocal(`${dayOf(from)}T23:59`);
    } else {
      until = new Date(from.getTime() + Number(button.dataset.hours) * 3600000);
    }
    form.end.value = D.local(until);
  }

  /* ---------- words and the preview ---------- */

  function countTitle() {
    $('title-count').textContent = String(form.title.value.length);
  }

  /** A headline from the kind and the time, until the furcaster writes one. */
  function suggestTitle() {
    if (!titleAuto || !form.start.value) return;
    const from = D.fromLocal(form.start.value);
    const soon = from.getTime() <= Date.now() + 10 * 60000;
    const words = kind === 'other' && level === 'green' ? 'All clear' : D.kindLabel(kind);
    form.title.value = soon ? `${words} at the venue now` : `${words} at the venue from ${D.clock.format(from)}`;
    countTitle();
  }

  /** One line over the Post button: the light, the headline, the time. */
  function summary(start, end) {
    const line = $('post-sum');
    line.innerHTML = '';
    line.style.setProperty('--c', D.levelInfo(level).color);
    line.append(el('i', 'dk-sum-dot'), el('b', null, D.levelInfo(level).label));
    line.append(el('span', 'dk-sum-title', form.title.value.trim() || 'No headline yet'));
    if (start && end) {
      const sameDay = dayOf(start) === dayOf(end);
      line.append(el('span', 'dk-sum-time', `${D.clock.format(start)} to ${sameDay ? D.clock.format(end) : D.whenTime.format(end)}`));
    }
  }

  /** Whose name stands under it: a change of time leaves it theirs, new words
      are signed by who wrote them (app/desk/furcasters.py put_warning). */
  function signer() {
    const same = editing && was.event === (D.currentEvent() || {}).slug && was.kind === kind && was.level === level
      && was.title === form.title.value.trim() && (was.text || '') === form.text.value.trim();
    return same ? was.author : D.authorName();
  }

  function preview() {
    const host = $('preview');
    host.innerHTML = '';
    const start = form.start.value ? D.fromLocal(form.start.value) : null;
    host.append(D.card({
      level,
      kind,
      title: form.title.value.trim(),
      text: form.text.value.trim(),
      start: start ? start.toISOString() : '',
      end: form.end.value ? D.fromLocal(form.end.value).toISOString() : '',
      author: signer(),
      active: Boolean(start && start.getTime() <= Date.now()),
    }, { preview: true }));
    summary(start, form.end.value ? D.fromLocal(form.end.value) : null);
  }

  /* ---------- post, change, start again ---------- */

  function clearForm() {
    editing = null;
    form.title.value = '';
    form.text.value = '';
    countTitle();
    form.notify.checked = true;
    titleAuto = true;
    level = 'yellow';
    kind = 'thunderstorm';
    renderLights();
    renderKinds();
    resetTimes();
    suggestTitle();
    for (const b of document.querySelectorAll('.dk-tpl.on')) b.classList.remove('on');
    $('pane-write').classList.remove('is-open', 'is-editing');
    $('post-title').textContent = 'New advisory';
    $('post-button').textContent = 'Post advisory';
    $('post-cancel').hidden = true;
    preview();
  }

  async function post(event) {
    event.preventDefault();
    const message = $('post-message');
    const author = D.authorName();
    const chosen = D.currentEvent();
    if (!chosen) {
      D.say(message, 'There is no event to advise on: the admin adds them.', 'error');
      return;
    }
    if (!author) {
      D.say(message, 'Say who you are: pick or type your name at the top.', 'error');
      $('dk-author').focus();
      return;
    }
    if (!form.title.value.trim()) {
      D.say(message, 'Give it a headline.', 'error');
      openFields();
      form.title.focus();
      return;
    }
    D.rememberName(author);
    const body = {
      event: chosen.slug,
      kind,
      level,
      title: form.title.value.trim(),
      text: form.text.value.trim(),
      start: D.fromLocal(form.start.value).toISOString(),
      end: D.fromLocal(form.end.value).toISOString(),
      author,
      notify: Boolean(D.state.session.can_notify && form.notify.checked),
    };
    $('post-button').disabled = true;
    try {
      if (editing) await D.api(`/warnings/${encodeURIComponent(editing)}`, { method: 'PUT', body });
      else await D.api('/warnings', { method: 'POST', body });
      const sent = body.notify ? ' Apps and feed readers get it at their next look.' : '';
      const done = (editing ? 'Changed. The pages show the new version.' : 'Posted. It is on the pages now.') + sent;
      // The fields fold away with the Post bar: the word goes over the templates.
      D.say(message, '');
      clearForm();
      D.say($('post-done'), done, 'ok');
      D.emit('changed');
    } catch (problem) {
      D.say(message, `Not posted: ${problem.message}`, 'error');
    } finally {
      $('post-button').disabled = false;
    }
  }

  /** Fill the form with a posted warning to change it. */
  function edit(w) {
    editing = w.id;
    was = w;
    D.setEvent(w.event);
    kind = w.kind;
    level = w.level;
    renderLights();
    renderKinds();
    form.title.value = w.title;
    titleAuto = false;
    countTitle();
    form.text.value = w.text || '';
    form.notify.checked = Boolean(w.notify);
    form.start.value = D.local(new Date(w.start));
    form.end.value = D.local(new Date(w.end));
    $('post-title').textContent = 'Change advisory';
    $('post-button').textContent = 'Save change';
    $('post-cancel').hidden = false;
    $('pane-write').classList.add('is-open', 'is-editing');
    for (const b of document.querySelectorAll('.dk-tpl.on')) b.classList.remove('on');
    D.say($('post-message'), '');
    D.say($('post-done'), '');
    timesChanged();
    preview();
    if (D.show) D.show('write');
    $('pane-write').scrollTop = 0;
    $('pane-write').scrollIntoView({ block: 'start', behavior: 'smooth' });
  }

  /* ---------- wiring ---------- */

  function wire() {
    form.addEventListener('submit', post);
    // Ctrl/Cmd + Enter posts from anywhere in the form.
    form.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        if (form.requestSubmit) form.requestSubmit();
        else $('post-button').click();
      }
    });
    $('post-cancel').addEventListener('click', () => {
      clearForm();
      D.say($('post-message'), '');
    });
    $('write-own').addEventListener('click', () => {
      openFields();
      form.title.focus();
    });
    form.title.addEventListener('input', () => {
      titleAuto = !form.title.value.trim();
      countTitle();
      preview();
    });
    form.text.addEventListener('input', preview);
    for (const name of ['start', 'end']) {
      form[name].addEventListener('input', () => {
        timesChanged();
        preview();
      });
    }
    for (const button of $('starts').querySelectorAll('button')) {
      button.addEventListener('click', () => {
        startsChip(button);
        timesChanged();
        suggestTitle();
        preview();
      });
    }
    for (const button of $('quick').querySelectorAll('button')) {
      button.addEventListener('click', () => {
        lastsChip(button);
        timesChanged();
        preview();
      });
    }
    $('times-toggle').addEventListener('click', () => {
      const exact = $('times-exact');
      const open = exact.classList.toggle('is-folded') === false;
      $('times-toggle').setAttribute('aria-expanded', open ? 'true' : 'false');
      $('times-toggle').textContent = open ? 'Hide exact times' : 'Exact times';
    });
    $('more-kinds').addEventListener('click', () => {
      kindsOpen = !kindsOpen;
      renderKinds();
    });
    // "Now" stays true only for a few minutes: look again once a minute.
    setInterval(markChips, 60000);
  }

  D.on('start', (session) => {
    zone = D.zone();
    $('notify-step').hidden = !session.can_notify;
    renderTemplates();
    clearForm();
  });

  D.on('event', (chosen) => {
    changeZone();
    if (chosen) {
      const feed = '/api/v1/furcaster-warnings';
      $('notify-rss').href = `${feed}.rss?event=${encodeURIComponent(chosen.slug)}`;
      $('notify-api').href = `${feed}?event=${encodeURIComponent(chosen.slug)}`;
    }
    preview();
  });

  D.on('author', preview);
  D.on('warnings', renderRecent);
  D.on('deleted', (id) => {
    if (editing === id) clearForm();
  });

  wire();
  D.edit = edit;
})();
