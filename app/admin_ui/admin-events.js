/* Events (clean round 2026-12-13; was part of admin.js): the main tool.

   Left, the list of events (ev-rows), always there; right, either every
   event as a card or the one being edited. The editor reads and writes one
   entry of /admin/api/events: name and link, dates, place, stations,
   pictures, colours, front page, info kiosk. Its side column has the live
   preview card, the save with its state, and jump links to each part.

   Unsaved changes: "Not saved yet" beside Save, the leave dialog when
   switching to another event or section (admin-core.js askLeave), and the
   browser's own question when the page closes. Each event's forecast chain
   is set under Forecast models (admin-models.js), not here. ES2018. */
(function (A) {
  'use strict';

  const { $, el, clone, has, api, say, twice, tag, number, whenTime, dayParts, dayRange, daysBetween, slugify, publicBase, baseLayers, germanBasemap, pinIcon, askLeave } = A;

  /* ------------------------------------------------------------ events: the list */

  const state = {
    events: [],
    checked: {},
    storage: null,
    editing: null,
    isNew: false,
    near: null,
    nearFor: '',
    baseline: '',
  };

  const PHASES = {
    live: ['On now', 'is-live'],
    open: ['Forecast open', 'is-open'],
    locked: ['Coming', 'is-quiet'],
    past: ['Over', 'is-past'],
  };

  /* How far off, in words: "in 270 days", "tomorrow", "ended 3 days ago". */
  function distance(check) {
    if (!check || !check.ok) return '';
    const now = Date.now();
    const start = Date.parse(check.start);
    const end = Date.parse(check.end);
    if (start <= now && end > now) {
      const left = Math.ceil((end - now) / 86400000);
      return left <= 1 ? 'ends today' : `${left} days to go`;
    }
    if (end <= now) {
      const ago = Math.floor((now - end) / 86400000);
      return ago < 1 ? 'ended today' : ago === 1 ? 'ended yesterday' : `ended ${ago} days ago`;
    }
    const today = new Date(now).toDateString();
    if (new Date(start).toDateString() === today) return 'today';
    if (new Date(start - 86400000).toDateString() === today) return 'tomorrow';
    return `in ${number.format(Math.ceil((start - now) / 86400000))} days`;
  }

  function timesOf(check) {
    if (!check || check.all_day || !check.start_local) return '';
    return `${check.start_local.slice(11, 16)} to ${check.end_local.slice(11, 16)}`;
  }

  /* One event as a card: its cover, logo, name, link, dates and place. The
     same card is the editor's preview, fed from the form. */
  function eventCard(raw, check, options) {
    const opts = options || {};
    const card = el('article', 'ev-card');
    if (check && check.phase === 'past') card.classList.add('is-past');
    const cover = el('div', 'ev-cover');
    const coverInfo = raw.cover && typeof raw.cover === 'object' ? raw.cover : { image: raw.cover || '' };
    if (coverInfo.image) {
      const img = el('img');
      img.src = coverInfo.image;
      img.alt = '';
      img.loading = 'lazy';
      img.style.objectPosition = `50% ${coverInfo.focus !== undefined ? coverInfo.focus : 50}%`;
      cover.append(img);
    } else {
      cover.classList.add('is-empty');
      cover.append(el('span', 'ev-initials', (raw.short_name || raw.name || raw.slug || '?').slice(0, 14)));
    }
    const logo = (raw.partner && raw.partner.logo) || '';
    const logoBox = el('span', 'ev-logo');
    if (logo) {
      const img = el('img');
      img.src = logo;
      img.alt = '';
      logoBox.append(img);
    } else {
      logoBox.classList.add('is-empty');
    }
    cover.append(logoBox);
    const tags = el('div', 'ev-tags');
    if (check && !check.ok) tags.append(tag('Error', 'is-bad'));
    else if (check && PHASES[check.phase]) tags.append(tag(PHASES[check.phase][0], PHASES[check.phase][1]));
    if (raw.sample) tags.append(tag('Sample', 'is-sample'));
    if (raw.tbc) tags.append(tag('Dates not confirmed', 'is-sample'));
    cover.append(tags);
    card.append(cover);

    const body = el('div', 'ev-body');
    body.append(el('h3', 'ev-name', raw.name || 'A new event'));
    const link = el('div', 'ev-link');
    const address = `${publicBase().replace(/^https?:\/\//, '')}/e/${raw.slug || '...'}`;
    link.append(el('span', 'ev-link-text', address));
    if (raw.slug && !opts.preview) {
      const copy = el('button', 'ev-copy', 'Copy');
      copy.type = 'button';
      copy.title = 'Copy the link';
      copy.addEventListener('click', async (event) => {
        event.stopPropagation();
        try {
          await navigator.clipboard.writeText(`${publicBase()}/e/${raw.slug}`);
          copy.textContent = 'Copied';
        } catch (error) {
          copy.textContent = 'Select it';
        }
        setTimeout(() => {
          copy.textContent = 'Copy';
        }, 1600);
      });
      link.append(copy);
    }
    body.append(link);

    const dates = el('div', 'ev-dates');
    if (check && check.ok) {
      dates.append(el('b', null, dayRange(check.first_day, check.last_day)));
      const bits = [];
      const span = daysBetween(check.first_day, check.last_day);
      if (check.all_day) bits.push(span > 1 ? `${dayParts(check.first_day).weekday} to ${dayParts(check.last_day).weekday}, ${span} days` : 'all day');
      else bits.push(timesOf(check));
      const far = distance(check);
      if (far) bits.push(far);
      dates.append(el('span', null, bits.filter(Boolean).join(', ')));
    } else if (check && check.error) {
      dates.append(el('b', 'is-bad', check.error));
    } else if (/^\+\d/.test(String(raw.start || ''))) {
      dates.append(el('b', null, `Days ${raw.start} to ${raw.end || raw.start} from today`));
      dates.append(el('span', null, 'a test entry: its dates move with the calendar'));
    } else {
      dates.append(el('span', null, 'No dates yet'));
    }
    body.append(dates);

    const loc = raw.location || {};
    const place = [loc.name, loc.city, loc.country].filter(Boolean).join(', ');
    body.append(el('p', 'ev-place', place || 'No place yet'));

    const notes = [];
    if (check && check.own_sources) notes.push('own forecast models');
    if (raw.observed && raw.observed.source) notes.push(`"now" from ${raw.observed.source.toUpperCase()} ${raw.observed.id}`);
    if (check && check.ok && check.error) notes.push(`Problem: ${check.error}`);
    if (notes.length) body.append(el('p', 'ev-notes', notes.join(', ')));
    card.append(body);

    if (!opts.preview) {
      const actions = el('div', 'ev-actions');
      const edit = el('button', 'press is-small is-primary', state.storage && !state.storage.writable ? 'Look' : 'Edit');
      edit.type = 'button';
      edit.addEventListener('click', () => openEditor(raw));
      const page = el('a', 'press is-small', 'Open its page');
      page.href = `/e/${encodeURIComponent(raw.slug)}`;
      page.target = '_blank';
      page.rel = 'noopener';
      actions.append(edit, page);
      card.append(actions);
    }
    return card;
  }

  async function loadEvents() {
    try {
      const data = await api('/events');
      state.events = data.events;
      state.checked = data.checked;
      A.basemap = data.basemap;
      state.storage = data.storage;
      A.applySite(data.site);
      $('access-days').textContent = String(data.access_days);
      renderCards();
      renderStorage();
    } catch (problem) {
      $('event-cards').textContent = problem.message;
    }
  }

  function order(raw) {
    const check = state.checked[raw.slug] || {};
    const rank = { live: 0, open: 1, locked: 2, past: 3 }[check.phase];
    return [rank === undefined ? 4 : rank, check.start || String(raw.start || '')];
  }

  /** On now first, then forecast open, coming, over; by start within each. */
  function sortedEvents() {
    return state.events.slice().sort((a, b) => {
      const oa = order(a);
      const ob = order(b);
      return oa[0] - ob[0] || String(oa[1]).localeCompare(String(ob[1]));
    });
  }

  function renderCards() {
    const host = $('event-cards');
    host.innerHTML = '';
    const sorted = sortedEvents();
    $('event-count').textContent = String(sorted.length);
    A.count('events', sorted.length);
    if (!sorted.length) host.append(el('p', 'note', 'No events yet. Add the first one.'));
    for (const raw of sorted) host.append(eventCard(raw, state.checked[raw.slug]));
    $('add-event').disabled = Boolean(state.storage && !state.storage.writable);
    renderRows();
  }

  /* The list on the left (2026-12-13): one row per event, the one in the
     editor lit. A click opens it, asking first if the open one has changes. */
  function renderRows() {
    const host = $('event-rows');
    host.innerHTML = '';
    const open = editorOpen() && state.editing ? state.editing.slug : null;
    if (editorOpen() && state.isNew) {
      const row = el('li', 'ev-row is-on is-new');
      row.append(el('span', 'evr-logo is-empty', '+'), el('span', 'evr-text', 'New event'));
      host.append(row);
    }
    for (const raw of sortedEvents()) {
      const check = state.checked[raw.slug];
      const item = el('li');
      const row = el('button', `ev-row${!state.isNew && raw.slug === open ? ' is-on' : ''}${check && check.phase === 'past' ? ' is-past' : ''}`);
      row.type = 'button';
      const logo = el('span', 'evr-logo');
      const src = raw.partner && raw.partner.logo;
      if (src) {
        const img = el('img');
        img.src = src;
        img.alt = '';
        img.loading = 'lazy';
        logo.append(img);
      } else {
        logo.classList.add('is-empty');
        logo.textContent = (raw.short_name || raw.name || '?').slice(0, 2);
      }
      const text = el('span', 'evr-text');
      text.append(el('b', null, raw.name || raw.slug));
      const when = check && check.ok ? dayRange(check.first_day, check.last_day) : RELATIVE.test(String(raw.start || '')) ? 'Test dates, from today' : 'No dates yet';
      // The dates, and beside them how it stands: the name keeps the whole width.
      const sub = el('span', 'evr-sub');
      sub.append(el('small', null, when));
      if (check && !check.ok) sub.append(tag('Error', 'is-bad'));
      else if (check && (check.phase === 'live' || check.phase === 'open')) sub.append(tag(PHASES[check.phase][0], PHASES[check.phase][1]));
      text.append(sub);
      row.append(logo, text);
      row.addEventListener('click', () => switchTo(raw));
      item.append(row);
      host.append(item);
    }
  }

  /** Open another event (or a new one: null), asking first about changes. */
  async function switchTo(raw) {
    if (raw && editorOpen() && !state.isNew && state.editing && state.editing.slug === raw.slug) return;
    if (isDirty() && !(await askLeave('This event has changes that are not saved yet.'))) return;
    openEditor(raw);
  }

  function renderStorage() {
    const s = state.storage || {};
    const facts = $('storage-facts');
    facts.innerHTML = '';
    const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
    if (s.in_database) {
      fact('Kept in', s.database);
      fact('Since', s.imported_at ? `${whenTime.format(new Date(s.imported_at * 1000))}, read in from ${s.imported_from}` : 'now');
      fact('A copy in', `${s.copy}, written after every save (the one before goes to backups/)`);
    } else {
      fact('Read from', s.reading || '');
      fact('From the first save', `in ${s.database}, with a copy in ${s.copy}`);
    }
    if (!s.writable) fact('Writing', 'not possible: the data directory is read only');
    const changed = $('copy-changed');
    changed.hidden = !s.copy_changed;
    if (s.copy_changed) {
      changed.textContent = `${s.copy} was changed after the last save here. The site does not read it: take it over under "Where the events are kept" below, or save here to write over it.`;
    }
  }

  async function importFrom(source) {
    try {
      const result = await api('/events/import', { method: 'POST', body: { source } });
      say($('storage-message'), `Took over ${result.imported} events from ${result.from}.${result.skipped.length ? ` Not readable: ${result.skipped.join('; ')}` : ''}`, result.skipped.length ? 'warn' : 'ok');
      loadEvents();
    } catch (problem) {
      say($('storage-message'), problem.message, 'error');
    }
  }
  twice($('import-copy'), 'Click again: this replaces the events here', () => importFrom('copy'));
  twice($('import-bundled'), 'Click again: this replaces the events here', () => importFrom('bundled'));

  $('add-event').addEventListener('click', () => switchTo(null));

  /* ------------------------------------------------------------ events: the editor */

  const form = $('editor');
  const RELATIVE = /^\+\d/;
  let slugTouched = false;
  let endTouched = false; // until then the end of a new event follows its start
  const pics = { logo: '', cover: '' };
  let observed = null; // {source, id}, or null: automatic
  let mosmixStation = null; // {id, name}, or null: the nearest

  function editorOpen() {
    return !form.hidden;
  }

  function template() {
    const start = new Date(Date.now() + 60 * 86400000);
    const day = start.toISOString().slice(0, 10);
    return {
      slug: '',
      name: '',
      tier: 'convention',
      kind: 'convention',
      start: day,
      end: day,
      timezone: 'Europe/Berlin',
      // No coordinates: the place is chosen on the map before it can be saved.
      location: { name: '', city: '', country: '' },
      // A new event is only shown under "Trusted by" once someone ticks it.
      partner: { showcase: false },
    };
  }

  function fillTimezones(current) {
    const select = $('tz-select');
    if (select.options.length) {
      if (current && !Array.prototype.some.call(select.options, (o) => o.value === current)) select.append(new Option(current, current));
      select.value = current;
      return;
    }
    const common = ['Europe/Berlin', 'Europe/Vienna', 'Europe/Zurich', 'Europe/Amsterdam', 'Europe/Brussels', 'Europe/Paris', 'Europe/London',
      'Europe/Dublin', 'Europe/Madrid', 'Europe/Lisbon', 'Europe/Rome', 'Europe/Prague', 'Europe/Warsaw', 'Europe/Copenhagen',
      'Europe/Stockholm', 'Europe/Oslo', 'Europe/Helsinki', 'Europe/Budapest'];
    let all = [];
    try {
      if (Intl.supportedValuesOf) all = Intl.supportedValuesOf('timeZone');
    } catch (error) {
      all = [];
    }
    const top = el('optgroup');
    top.label = 'Europe, the usual';
    for (const zone of common) top.append(new Option(zone.replace(/_/g, ' '), zone));
    select.append(top);
    if (all.length) {
      const rest = el('optgroup');
      rest.label = 'Everywhere';
      for (const zone of all) if (common.indexOf(zone) === -1) rest.append(new Option(zone.replace(/_/g, ' '), zone));
      select.append(rest);
    }
    fillTimezones(current);
  }

  function setWhenInputs(allDay, relative) {
    for (const name of ['start', 'end']) {
      form[name].type = relative ? 'text' : allDay ? 'date' : 'datetime-local';
    }
  }

  function setSlugMode() {
    form.slug.readOnly = !state.isNew;
    form.slug.closest('.link-input').classList.toggle('is-locked', !state.isNew);
    $('link-help').textContent = state.isNew
      ? 'Lower-case letters, digits and dashes. Filled in from the name until you change it.'
      : 'The link stays as it is: it is in QR codes, bookmarks and widgets. For a new link, add a new event.';
    updateLink();
  }

  function updateLink() {
    const slug = form.slug.value.trim();
    const prefix = $('link-prefix');
    const label = el('bdi', null, `${publicBase().replace(/^https?:\/\//, '')}/e/`);
    label.dir = 'ltr';
    prefix.innerHTML = '';
    prefix.append(label);
    const a = $('link-full');
    a.textContent = slug && !state.isNew ? 'Open it here' : '';
    a.href = slug ? `/e/${encodeURIComponent(slug)}` : '#';
    a.hidden = !slug || state.isNew;
  }

  function openEditor(raw) {
    state.isNew = !raw;
    state.editing = raw ? clone(raw) : template();
    const e = state.editing;
    $('events-list-view').hidden = true;
    form.hidden = false;
    $('ev-split').classList.add('is-editing');
    $('editor-title').textContent = state.isNew ? 'New event' : e.name || e.slug;
    say($('editor-message'), '');
    $('editor-raw').hidden = true;
    $('editor-delete').hidden = state.isNew;
    $('editor-view').hidden = state.isNew;
    $('editor-view').href = `/e/${encodeURIComponent(e.slug)}`;

    form.slug.value = e.slug || '';
    slugTouched = !state.isNew;
    endTouched = !state.isNew;
    form.kind.value = e.kind || (e.tier === 'convention' ? 'convention' : 'other');
    form.name.value = e.name || '';
    form.short_name.value = e.short_name || '';
    form.attendance.value = e.attendance || '';
    setSlugMode();

    const start = String(e.start || '');
    const end = String(e.end || e.start || '');
    const relative = RELATIVE.test(start) || RELATIVE.test(end);
    const allDay = !relative && start.length === 10 && end.length === 10;
    form.all_day.checked = allDay;
    form.all_day.disabled = relative;
    $('all-day-help').textContent = relative
      ? 'A test entry: its dates count from today ("+0" is today), so it always has a forecast.'
      : "A convention: from the first day's morning to the last day's night.";
    setWhenInputs(allDay, relative);
    form.start.value = relative ? start : start.slice(0, allDay ? 10 : 16);
    form.end.value = relative ? end : end.slice(0, allDay ? 10 : 16);
    fillTimezones(e.timezone || 'Europe/Berlin');
    form.travel_days.value = String(has(e, 'travel_days') ? e.travel_days : e.tier === 'convention' || e.kind === 'convention' ? 1 : 0);
    form.tbc.checked = Boolean(e.tbc);

    const kiosk = e.kiosk || {};
    form.kiosk_units.value = String(kiosk.units || '').toUpperCase();
    form.kiosk_wind.value = String(kiosk.wind || '').toLowerCase();
    form.kiosk_clock.value = String(kiosk.clock || '');
    A.kiosk.open(kiosk, state.isNew ? '' : e.slug, touched);
    // A value the buttons do not know (a hand edit) shows as unset.
    for (const name of ['kiosk_units', 'kiosk_wind', 'kiosk_clock']) {
      if (!Array.prototype.some.call(form[name], (radio) => radio.checked)) form[name].value = '';
    }
    showUnitQuick();
    $('kiosk-link').hidden = state.isNew;
    $('kiosk-link').href = `/e/${encodeURIComponent(e.slug)}/display`;

    form.website.value = e.website || '';
    const partner = e.partner || {};
    form.partner_name.value = partner.name || '';
    form.partner_tagline.value = partner.tagline || '';
    form.partner_blurb.value = partner.blurb || '';
    form.showcase.checked = partner.showcase !== false;
    $('showcase-fields').hidden = !form.showcase.checked;
    form.sample.checked = Boolean(e.sample);
    form.preview.checked = has(e, 'preview') ? Boolean(e.preview) : Boolean(e.sample);

    pics.logo = partner.logo || '';
    const cover = e.cover && typeof e.cover === 'object' ? e.cover : e.cover ? { image: e.cover } : {};
    pics.cover = cover.image || '';
    form.cover_focus.value = cover.focus !== undefined ? cover.focus : 50;
    form.cover_credit.value = cover.credit || '';
    for (const kind of ['logo', 'cover']) showPic(kind, null);
    openLook(e.look || {});

    const loc = e.location || {};
    form.latitude.value = loc.latitude !== undefined ? loc.latitude : '';
    form.longitude.value = loc.longitude !== undefined ? loc.longitude : '';
    form.location_name.value = loc.name || '';
    form.city.value = loc.city || '';
    form.country.value = loc.country || '';
    const dwd = e.dwd || {};
    form.warncells.value = (dwd.warncells || []).join(', ');
    form.warn_codes.value = ((e.warnings || {}).codes || []).join(', ');
    mosmixStation = dwd.station_id ? { id: dwd.station_id, name: dwd.station_name || '' } : null;
    observed = e.observed && e.observed.source ? { source: e.observed.source, id: e.observed.id } : null;
    state.near = null;
    state.nearFor = '';
    state.place = null;
    state.placeFor = '';
    filled.city = '';
    filled.country = '';
    filled.warncells = '';
    // A new event's zone is the template's guess: the pin may replace it.
    filled.timezone = state.isNew ? form.timezone.value : '';
    $('place-auto').hidden = true;

    dateSummary();
    loadVersions();
    window.scrollTo(0, 0);
    showMap();
    placeChanged();
    state.baseline = JSON.stringify(collect());
    touched();
    renderRows();
  }

  function closeEditor() {
    form.hidden = true;
    $('events-list-view').hidden = false;
    $('ev-split').classList.remove('is-editing');
    A.kiosk.close();
    state.editing = null;
    state.baseline = '';
    showDirty(false);
    loadEvents();
  }


  // Back to the list: straight away with nothing to lose, else asked.
  $('editor-back').addEventListener('click', async () => {
    if (isDirty() && !(await askLeave('This event has changes that are not saved yet.'))) return;
    closeEditor();
  });

  function showDirty(dirty) {
    const word = $('ed-dirty');
    word.textContent = dirty ? 'Not saved yet' : 'All saved';
    $('ed-save').classList.toggle('is-dirty', dirty);
  }

  function isDirty() {
    return editorOpen() && Boolean(state.baseline) && JSON.stringify(collect()) !== state.baseline;
  }

  let touchTimer = 0;
  function touched() {
    clearTimeout(touchTimer);
    touchTimer = setTimeout(() => {
      if (!editorOpen()) return;
      showDirty(isDirty());
      renderPreview();
    }, 120);
  }
  form.addEventListener('input', touched);
  form.addEventListener('change', touched);

  $('ed-models-go').addEventListener('click', async (event) => {
    event.preventDefault();
    if (isDirty() && !(await askLeave('This event has changes that are not saved yet.'))) return;
    const slug = state.isNew ? '' : state.editing.slug;
    closeEditor();
    A.models.want(slug); // Forecast models opens with this event's chain
    A.show('models');
  });

  /* The kiosk's units (2026-11-29): buttons and three quick choices. */
  const UNIT_FIELDS = ['kiosk_units', 'kiosk_wind', 'kiosk_clock'];
  function showUnitQuick() {
    const now = UNIT_FIELDS.map((name) => form[name].value).join(',');
    let quick = false;
    for (const button of document.querySelectorAll('.unit-quick button')) {
      button.classList.toggle('is-on', button.dataset.units === now);
      if (button.dataset.units === now) quick = true;
    }
    // A mix none of the quick choices has: show each unit on its own.
    if (!quick) $('units-fold').open = true;
  }
  for (const button of document.querySelectorAll('.unit-quick button')) {
    button.addEventListener('click', () => {
      const values = button.dataset.units.split(',');
      UNIT_FIELDS.forEach((name, i) => { form[name].value = values[i]; });
      showUnitQuick();
      touched();
    });
  }
  for (const name of UNIT_FIELDS) {
    for (const radio of form[name]) radio.addEventListener('change', showUnitQuick);
  }

  form.showcase.addEventListener('change', () => {
    $('showcase-fields').hidden = !form.showcase.checked;
  });

  /* The link follows the name until it is typed in by hand. */
  for (const name of ['name', 'short_name']) {
    form[name].addEventListener('input', () => {
      if (state.isNew && !slugTouched) form.slug.value = slugify(form.short_name.value || form.name.value);
      updateLink();
      if (name === 'name') $('editor-title').textContent = form.name.value || 'New event';
    });
  }
  form.slug.addEventListener('input', () => {
    slugTouched = true;
    const typed = form.slug.value;
    const clean = slugify(typed);
    if (clean !== typed && !/-$/.test(typed)) form.slug.value = clean;
    updateLink();
  });

  form.all_day.addEventListener('change', () => {
    const allDay = form.all_day.checked;
    const start = form.start.value;
    const end = form.end.value;
    setWhenInputs(allDay, false);
    form.start.value = allDay ? start.slice(0, 10) : `${start.slice(0, 10)}T10:00`;
    form.end.value = allDay ? end.slice(0, 10) : `${end.slice(0, 10)}T22:00`;
    dateSummary();
  });
  for (const name of ['start', 'end']) form[name].addEventListener('input', dateSummary);
  form.end.addEventListener('input', () => { endTouched = true; });
  form.start.addEventListener('change', () => {
    if (!endTouched && form.start.value) form.end.value = form.start.value.slice(0, 10) + form.end.value.slice(10);
    // An end before the start is never meant: it moves along.
    if (form.end.value && form.start.value && form.end.value < form.start.value) form.end.value = form.start.value;
    dateSummary();
  });
  form.kind.addEventListener('change', () => {
    // A convention runs whole days; the rest an evening or an afternoon.
    if (state.isNew && form.kind.value === 'convention' && !form.all_day.checked) {
      form.all_day.checked = true;
      form.all_day.dispatchEvent(new Event('change'));
    }
  });

  /* The form's dates in words, and a check that they make sense. */
  function formDays() {
    const start = form.start.value.trim();
    const end = (form.end.value || form.start.value).trim();
    if (RELATIVE.test(start)) return { relative: true, start, end };
    if (!/^\d{4}-\d{2}-\d{2}/.test(start) || !/^\d{4}-\d{2}-\d{2}/.test(end)) return null;
    return { start, end, first: start.slice(0, 10), last: end.slice(0, 10) };
  }

  function dateSummary() {
    const host = $('date-sum');
    const days = formDays();
    host.className = 'date-sum';
    if (!days) {
      host.textContent = 'Give it a start and an end.';
      return;
    }
    if (days.relative) {
      host.textContent = `Counted from today: ${days.start} to ${days.end} days.`;
      return;
    }
    if (days.end < days.start) {
      host.textContent = 'It ends before it starts.';
      host.classList.add('is-bad');
      return;
    }
    const span = daysBetween(days.first, days.last);
    if (form.all_day.checked) {
      host.textContent = span > 1
        ? `${dayParts(days.first).weekday} ${dayRange(days.first, days.last)}, ${span} days`
        : dayRange(days.first, days.last);
    } else {
      host.textContent = `${dayRange(days.first, days.first === days.last ? '' : days.last)}, ${days.start.slice(11, 16)} to ${days.end.slice(11, 16)}`;
    }
  }

  /* ---------- the preview card ---------- */

  function previewCheck(entry) {
    const days = formDays();
    if (!days || days.relative) return null;
    const allDay = form.all_day.checked;
    return {
      ok: true,
      phase: '',
      first_day: days.first,
      last_day: days.last,
      all_day: allDay,
      start_local: allDay ? '' : days.start,
      end_local: allDay ? '' : days.end,
      start: allDay ? `${days.first}T00:00:00` : days.start,
      end: allDay ? `${days.last}T23:59:59` : days.end,
      own_sources: Boolean(entry.sources),
    };
  }

  function renderPreview() {
    const host = $('ed-preview');
    host.innerHTML = '';
    const entry = collect();
    host.append(eventCard(entry, previewCheck(entry), { preview: true }));
  }

  /* ---------- pictures ---------- */

  function showPic(kind, info) {
    const box = $(`pic-${kind}`);
    const img = box.querySelector('img');
    const url = pics[kind];
    img.hidden = !url;
    if (url) img.src = url;
    else img.removeAttribute('src');
    box.querySelector('.pic-empty').hidden = Boolean(url);
    box.querySelector('.pic-remove').hidden = !url;
    box.classList.toggle('has-pic', Boolean(url));
    const line = box.querySelector('.pic-info');
    if (info) line.textContent = `${info.width} x ${info.height} pixels`;
    else line.textContent = '';
    if (kind === 'cover' && url) warnIfSmall(img, line);
    if (kind === 'cover') {
      $('cover-extra').hidden = !url;
      $('focus-side').hidden = !url;
      showFocus();
    }
  }

  /* Covers uploaded before 2026-12-13 had no minimum size (app/images.py
     MIN_SIZE now says 1600 x 400). The event page leaves such a cover out
     rather than show it blurred, so say why here, once the photo has loaded
     and its real size is known. */
  const COVER_MIN = { width: 1600, height: 400 };

  function warnIfSmall(img, line) {
    const check = () => {
      if (img.naturalWidth >= COVER_MIN.width && img.naturalHeight >= COVER_MIN.height) return;
      line.textContent = `Too small (${img.naturalWidth} x ${img.naturalHeight} pixels): `
        + `the page needs at least ${COVER_MIN.width} x ${COVER_MIN.height} and hides this one. Upload a bigger photo.`;
    };
    if (img.complete && img.naturalWidth) check();
    else img.addEventListener('load', check, { once: true });
  }

  async function upload(kind, file) {
    const box = $(`pic-${kind}`);
    const line = box.querySelector('.pic-info');
    if (!file) return;
    if (file.type && file.type.indexOf('image/') !== 0) {
      line.textContent = 'That is not a picture.';
      return;
    }
    box.classList.add('is-busy');
    line.textContent = `Uploading ${file.name || 'the picture'}...`;
    try {
      const result = await api(`/images?kind=${kind}&name=${encodeURIComponent(file.name.slice(0, 100))}`, {
        method: 'POST',
        raw: file,
        contentType: file.type || 'application/octet-stream',
      });
      pics[kind] = result.url;
      showPic(kind, result);
      if (kind === 'cover') lookSuggest();
      touched();
    } catch (problem) {
      line.textContent = `Not taken: ${problem.message}`;
    } finally {
      box.classList.remove('is-busy');
    }
  }

  for (const kind of ['logo', 'cover']) {
    const box = $(`pic-${kind}`);
    const drop = box.querySelector('.pic-box');
    const input = box.querySelector('input[type=file]');
    input.addEventListener('change', () => {
      upload(kind, input.files[0]);
      input.value = '';
    });
    drop.addEventListener('click', () => {
      if (drop.dataset.dragged) return;
      input.click();
    });
    drop.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        input.click();
      }
    });
    drop.addEventListener('dragover', (event) => {
      event.preventDefault();
      drop.classList.add('is-over');
    });
    drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
    drop.addEventListener('drop', (event) => {
      event.preventDefault();
      drop.classList.remove('is-over');
      upload(kind, event.dataTransfer && event.dataTransfer.files[0]);
    });
    box.querySelector('.pic-remove').addEventListener('click', () => {
      pics[kind] = '';
      showPic(kind, null);
      if (kind === 'cover') lookSuggest();
      touched();
    });
  }
  function focusWord(value) {
    const v = Number(value);
    return v <= 10 ? 'Top' : v <= 35 ? 'Upper part' : v < 65 ? 'Middle' : v < 90 ? 'Lower part' : 'Bottom';
  }
  function showFocus() {
    $('pic-cover').querySelector('img').style.objectPosition = `50% ${form.cover_focus.value}%`;
    form.cover_focus.title = `Kept in view: ${focusWord(form.cover_focus.value).toLowerCase()}`;
    form.cover_focus.setAttribute('aria-valuetext', focusWord(form.cover_focus.value));
    form.cover_focus.style.setProperty('--fill', `${form.cover_focus.value}%`);
  }
  form.cover_focus.addEventListener('input', showFocus);

  // Drag the cover photo itself up or down to choose what stays in view.
  (function dragCover() {
    const box = $('pic-cover').querySelector('.pic-box');
    let start = null;
    box.addEventListener('pointerdown', (event) => {
      if (!pics.cover || event.button !== 0) return;
      start = { y: event.clientY, focus: Number(form.cover_focus.value), moved: false };
      box.setPointerCapture(event.pointerId);
    });
    box.addEventListener('pointermove', (event) => {
      if (!start) return;
      const dy = event.clientY - start.y;
      if (Math.abs(dy) > 4) start.moved = true;
      if (!start.moved) return;
      // Dragging the photo down shows more of its top.
      const next = Math.max(0, Math.min(100, Math.round((start.focus - (dy / box.clientHeight) * 100) / 5) * 5));
      if (String(next) !== form.cover_focus.value) {
        form.cover_focus.value = next;
        showFocus();
        touched();
      }
    });
    const end = (event) => {
      if (start && start.moved) {
        box.dataset.dragged = '1'; // not a click: no file chooser
        setTimeout(() => delete box.dataset.dragged, 0);
      }
      start = null;
      if (event.pointerId !== undefined && box.hasPointerCapture(event.pointerId)) box.releasePointerCapture(event.pointerId);
    };
    box.addEventListener('pointerup', end);
    box.addEventListener('pointercancel', end);
  })();

  // Paste a picture: into the box the pointer is on, or the one last used.
  let pasteKind = '';
  for (const kind of ['logo', 'cover']) {
    const box = $(`pic-${kind}`);
    box.addEventListener('pointerenter', () => { pasteKind = kind; });
    box.addEventListener('focusin', () => { pasteKind = kind; });
  }
  document.addEventListener('paste', (event) => {
    if (!editorOpen()) return;
    const target = event.target;
    if (target && /^(INPUT|TEXTAREA)$/.test(target.tagName) && target.type !== 'file') return;
    const items = (event.clipboardData && event.clipboardData.items) || [];
    let file = null;
    for (const item of items) {
      if (item.kind === 'file' && item.type.indexOf('image/') === 0) file = item.getAsFile();
    }
    if (!file) return;
    event.preventDefault();
    const kind = pasteKind || (!pics.logo ? 'logo' : 'cover');
    const named = file.name && file.name !== 'image.png' ? file : new File([file], `pasted-${kind}.${(file.type.split('/')[1] || 'png')}`, { type: file.type });
    upload(kind, named);
    $(`pic-${kind}`).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });

  /* ---------- its own colours (2026-12-04) ----------
     A style and two colours, suggested from the cover photo. The preview is
     the event's real page in a frame, wearing what the server makes of the
     pick (app/cons/look.py); nothing is saved until Save. */

  const look = { picks: null, asked: 0, drawn: 0, chosen: false, frame: null, theme: 'dark', css: '' };
  const LOOK_NAMES = { average: 'Average', bright: 'Bright parts', dark: 'Dark parts' };

  function openLook(saved) {
    form.look_style.value = saved.style || '';
    if (!Array.prototype.some.call(form.look_style, (radio) => radio.checked)) form.look_style.value = '';
    look.chosen = Boolean(saved.accent);
    form.look_accent.value = saved.accent || '#6fa8ff';
    form.look_ground.value = saved.ground || saved.accent || '#5b7fbf';
    look.theme = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    look.frame = null;
    look.css = '';
    $('look-stage').replaceChildren();
    lookTheme(look.theme);
    lookSuggest();
    showLook();
  }

  async function lookSuggest() {
    const asked = ++look.asked;
    look.picks = null;
    let why = 'Add a cover photo under Pictures to get colours from it.';
    if (pics.cover) {
      try {
        const found = await api(`/look/suggest?image=${encodeURIComponent(pics.cover)}`);
        if (asked !== look.asked) return;
        look.picks = found;
        why = 'These colours come from the cover photo. How light or dark they end up is set so the text stays readable.';
      } catch (problem) {
        if (asked !== look.asked) return;
        why = problem.message;
      }
    }
    $('look-note').textContent = why;
    lookDefaults();
    lookPicks();
    showLook();
  }

  /** Until somebody picks, the colours follow the cover. */
  function lookDefaults() {
    if (look.chosen || !look.picks || !look.picks.accent) return;
    form.look_accent.value = look.picks.accent;
    form.look_ground.value = look.picks.ground;
  }

  function lookPicks() {
    const found = look.picks || {};
    const list = (found.strong || []).map((colour) => [colour, 'Strong colour']);
    for (const key of Object.keys(LOOK_NAMES)) if (found[key]) list.push([found[key], LOOK_NAMES[key]]);
    for (const host of document.querySelectorAll('.look-picks')) {
      host.replaceChildren(...list.map(([colour, name]) => {
        const swatch = el('button', 'look-pick');
        swatch.type = 'button';
        swatch.style.background = colour;
        swatch.dataset.colour = colour;
        swatch.title = `${name} ${colour}`;
        swatch.setAttribute('aria-label', `${name} ${colour}`);
        swatch.addEventListener('click', () => {
          form[host.dataset.for].value = colour;
          look.chosen = true;
          showLook();
          touched();
        });
        return swatch;
      }));
    }
  }

  async function showLook() {
    const style = form.look_style.value;
    $('look-fields').hidden = !style;
    $('look-ground-row').hidden = style === 'accent';
    for (const swatch of document.querySelectorAll('.look-pick')) {
      const on = form[swatch.parentNode.dataset.for].value === swatch.dataset.colour;
      swatch.setAttribute('aria-pressed', String(on));
    }
    $('look-preview').hidden = !style || state.isNew;
    if (!style || state.isNew) return;
    const drawn = ++look.drawn;
    const query = `style=${style}&accent=${encodeURIComponent(form.look_accent.value)}&ground=${encodeURIComponent(form.look_ground.value)}`;
    try {
      const made = await api(`/look/css?${query}`);
      if (drawn !== look.drawn) return;
      look.css = made.css;
    } catch (problem) {
      return; // the preview keeps the last one
    }
    if (!look.frame) {
      look.frame = el('iframe', 'look-frame');
      look.frame.title = 'Preview of the event page';
      look.frame.tabIndex = -1;
      look.frame.addEventListener('load', dressFrame);
      look.frame.src = `/e/${encodeURIComponent(state.editing.slug)}`;
      $('look-stage').append(look.frame);
    }
    dressFrame();
  }

  function dressFrame() {
    const page = look.frame && look.frame.contentDocument;
    if (!page || !page.head) return;
    let sheet = page.getElementById('event-look');
    if (!sheet) {
      sheet = page.createElement('style');
      sheet.id = 'event-look';
      page.head.append(sheet);
    }
    sheet.textContent = look.css;
    if (look.theme === 'light') page.documentElement.setAttribute('data-theme', 'light');
    else page.documentElement.removeAttribute('data-theme');
  }

  function lookTheme(theme) {
    look.theme = theme;
    for (const button of document.querySelectorAll('[data-look-theme]')) {
      const on = button.dataset.lookTheme === theme;
      button.classList.toggle('active', on);
      button.setAttribute('aria-pressed', String(on));
    }
    dressFrame();
  }
  for (const button of document.querySelectorAll('[data-look-theme]')) {
    button.addEventListener('click', () => lookTheme(button.dataset.lookTheme));
  }
  for (const radio of form.look_style) radio.addEventListener('change', showLook);
  for (const name of ['look_accent', 'look_ground']) {
    form[name].addEventListener('input', () => {
      look.chosen = true;
      showLook();
    });
  }


  let map = null;
  let pin = null;
  let stationLayer = null;

  function showMap() {
    const at = placeKey();
    const here = at ? [at.lat, at.lon] : [51.2, 10.4];
    if (!window.L) return;
    if (!map) {
      map = L.map('place-map', { worldCopyJump: true, zoomControl: true, attributionControl: true });
      FW_MAPFENCE.world(map);
      baseLayers(map);
      stationLayer = L.layerGroup().addTo(map);
      pin = L.marker(here, { draggable: true, keyboard: true, icon: pinIcon(), zIndexOffset: 1000 });
      pin.on('dragend', () => setPlace(pin.getLatLng()));
      map.on('click', (event) => setPlace(event.latlng));
    }
    if (stationLayer) stationLayer.clearLayers();
    pin.setLatLng(here);
    // No pin before a place is chosen: it would look like one.
    if (at) pin.addTo(map);
    else pin.remove();
    map.setView(here, state.isNew ? 5 : 10);
    setTimeout(() => map.invalidateSize(), 60);
  }

  function setPlace(latlng) {
    form.latitude.value = latlng.lat.toFixed(4);
    form.longitude.value = latlng.lng.toFixed(4);
    if (pin) pin.setLatLng(latlng).addTo(map);
    placeChanged();
    touched();
  }

  for (const name of ['latitude', 'longitude']) {
    form[name].addEventListener('change', () => {
      const at = placeKey();
      if (!at || !pin) return;
      pin.setLatLng([at.lat, at.lon]).addTo(map);
      map.panTo([at.lat, at.lon]);
      placeChanged();
    });
  }

  /* ---------- what is near the place: models, stations ---------- */

  let placeTimer = 0;
  function placeChanged() {
    clearTimeout(placeTimer);
    placeTimer = setTimeout(() => {
      loadNear();
      loadPlace();
    }, 250);
  }

  /* City, country and DWD warning area from the pin (app/cons/placeinfo.py).
     A field is only filled while it is empty or still holds what was filled
     in before: anything typed by hand stays. */
  const filled = { city: '', country: '', warncells: '', timezone: '', warn_codes: '' };
  function inGermany() {
    if (state.place && state.placeFor === (placeKey() || {}).key) return state.place.in_germany;
    return (form.country.value || '').trim().toUpperCase() === 'DE';
  }
  function fillIn(name, value) {
    const now = form[name].value.trim();
    if (now && now !== filled[name]) return false;
    form[name].value = value;
    filled[name] = value;
    return now !== value;
  }
  /* The time zone menu: the same rule, but a zone the menu lacks is added. */
  function fillZone(zone) {
    const now = form.timezone.value;
    if (now && now !== filled.timezone) return false;
    fillTimezones(zone);
    filled.timezone = zone;
    return now !== zone;
  }
  async function loadPlace() {
    const at = placeKey();
    if (!at) return;
    const note = $('place-auto');
    try {
      const wasClean = !isDirty();
      const info = await api(`/place?lat=${at.lat}&lon=${at.lon}`);
      if ((placeKey() || {}).key !== at.key) return; // the pin moved on
      state.place = info;
      state.placeFor = at.key;
      let changed = false;
      if (info.city) changed = fillIn('city', info.city) || changed;
      if (info.country) changed = fillIn('country', info.country) || changed;
      if (info.timezone) changed = fillZone(info.timezone) || changed;
      if (info.warncells_known && info.in_germany) {
        changed = fillIn('warncells', info.warncells.map((c) => c.id).join(', ')) || changed;
      } else if (info.warncells_known && form.warncells.value.trim()) {
        // DWD warns for Germany only: areas left from an earlier place go.
        form.warncells.value = '';
        filled.warncells = '';
        changed = true;
      }
      // Japan, Taiwan, Australia, China: the codes their warnings name areas
      // by (app/worldwarn/areas.py), same rule as above.
      if (info.warn_codes_known) {
        const codes = (info.warn_codes || []).join(', ');
        if (codes) changed = fillIn('warn_codes', codes) || changed;
        else if (form.warn_codes.value.trim() === filled.warn_codes && filled.warn_codes) {
          form.warn_codes.value = '';
          filled.warn_codes = '';
          changed = true;
        }
        const help = $('warn-codes-help');
        if (help && codes) help.textContent = `From the map (${info.warn_codes_source}): ${info.warn_codes_label || codes}. Several: comma separated.`;
      }
      const cells = info.warncells.map((c) => `${c.name} (${c.id})`).join(', ');
      $('warncell-help').textContent = cells
        ? `From the map: ${cells}. Several: comma separated.`
        : 'Filled in from the map. Several: comma separated.';
      note.hidden = !(info.city || info.country);
      const zoneWord = info.timezone && form.timezone.value === info.timezone ? `, time zone ${info.timezone.replace(/_/g, ' ')}` : '';
      note.textContent = info.source === 'nominatim'
        ? `City and country filled in from the map (OpenStreetMap)${zoneWord}. Change them if they are not right.`
        : `Country filled in from the map${zoneWord}; the city could not be looked up just now.`;
      // Typed by hand and the map says otherwise: offer, never overwrite.
      const differs = [['city', info.city], ['country', info.country], ['timezone', info.timezone]]
        .filter((pair) => pair[1] && form[pair[0]].value.trim() && form[pair[0]].value.trim() !== pair[1]);
      if (differs.length) {
        note.hidden = false;
        note.textContent = `The map says ${[info.city, info.country, info.timezone && info.timezone.replace(/_/g, ' ')].filter(Boolean).join(', ')}. `;
        const use = el('button', 'press is-small', 'Use these');
        use.type = 'button';
        use.addEventListener('click', () => {
          for (const pair of differs) {
            if (pair[0] === 'timezone') fillTimezones(pair[1]);
            else form[pair[0]].value = pair[1];
            filled[pair[0]] = pair[1];
          }
          note.hidden = true;
          touched();
        });
        note.append(use);
      }
      // Filled in by itself on an untouched event: kept, but not a change
      // anyone has to save or be asked about (2026-11-29).
      if (changed && wasClean) state.baseline = JSON.stringify(collect());
      if (changed) touched();
      loadNear(); // "Automatic" depends on the country
    } catch (problem) {
      note.hidden = true;
    }
  }

  function placeKey() {
    const lat = Number(form.latitude.value);
    const lon = Number(form.longitude.value);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || form.latitude.value === '' || form.longitude.value === '') return null;
    return { lat, lon, key: `${lat.toFixed(3)},${lon.toFixed(3)}` };
  }

  async function loadNear() {
    const at = placeKey();
    if (!at) return;
    const country = inGermany() ? 'DE' : (form.country.value || '').trim().toUpperCase();
    const key = `${at.key}|${country}`;
    if (state.nearFor === key && state.near) {
      renderStations();
      return;
    }
    $('obs-pick').textContent = 'Looking for stations...';
    try {
      state.near = await api(`/stations/near?lat=${at.lat}&lon=${at.lon}&country=${encodeURIComponent(country)}`);
      state.nearFor = key;
      renderStations();
    } catch (problem) {
      $('obs-pick').textContent = problem.message;
    }
  }

  const SOURCE_LABEL = { dwd: 'DWD', noaa: 'NOAA', own: 'Own' };
  const SOURCE_COLOR = { dwd: '#e5484d', noaa: '#3b82f6', own: '#2fa35a' };

  function stationRow(name, value, checked, parts) {
    const row = el('label', `st-row${checked ? ' is-on' : ''}`);
    const radio = el('input');
    radio.type = 'radio';
    radio.name = name;
    radio.value = value;
    radio.checked = checked;
    row.append(radio);
    for (const part of parts) row.append(part);
    return row;
  }

  function stationParts(station) {
    const parts = [tag(SOURCE_LABEL[station.source] || station.source, `is-${station.source}`)];
    const what = el('span', 'st-name');
    what.append(el('b', null, station.name || station.id));
    const extra = [station.id];
    if (station.wmo) extra.push(`WMO ${station.wmo}`);
    if (station.elev !== undefined && station.elev !== null) extra.push(`${Math.round(station.elev)} m`);
    if (station.sensor_id) extra.push(`sensor ${station.sensor_id}`);
    what.append(el('small', null, extra.join(', ')));
    parts.push(what);
    parts.push(el('span', 'st-km', station.km !== undefined && station.km !== null ? `${station.km} km` : ''));
    return parts;
  }

  function autoParts(title, line) {
    const what = el('span', 'st-name');
    what.append(el('b', null, title));
    what.append(el('small', null, line));
    return [tag('Auto', 'is-auto'), what, el('span', 'st-km', '')];
  }

  function renderStations() {
    const near = state.near;
    if (!near) return;

    // "Right now"
    const host = $('obs-pick');
    host.innerHTML = '';
    const auto = near.automatic;
    host.append(stationRow('observed_pick', '', !observed, autoParts('Automatic', auto
      ? `now: ${auto.name} (${SOURCE_LABEL[auto.source]} ${auto.id}${auto.km !== null && auto.km !== undefined ? `, ${auto.km} km` : ''})`
      : "nothing near: the forecast's hour stands in")));
    // Each country's own weather service (2026-11-29): DWD in Germany, NOAA's
    // airport reports everywhere else. Your own stations always.
    const german = inGermany();
    $('dwd-only').hidden = !german;
    germanBasemap(map, german);
    $('obs-who').textContent = german
      ? 'In Germany: DWD stations.'
      : "Outside Germany: NOAA's airport reports (METAR).";
    const lists = [
      ['dwd', german ? (near.dwd || []).slice(0, 5) : []],
      ['noaa', german ? [] : (near.noaa || []).slice(0, 5)],
      ['own', near.own || []],
    ];
    const shown = [];
    // Nearest first, whoever runs the station (2026-11-28): DWD and NOAA
    // mixed, own stations without a distance at the end.
    const far = (station) => (station.km === undefined || station.km === null ? Infinity : Number(station.km));
    const byKm = [].concat(lists[0][1], lists[1][1], lists[2][1]).sort((a, b) => far(a) - far(b));
    for (const station of byKm) {
      const value = `${station.source}:${station.id}`;
      shown.push(value);
      host.append(stationRow('observed_pick', value, Boolean(observed && `${observed.source}:${observed.id}` === value), stationParts(station)));
    }
    if (observed && shown.indexOf(`${observed.source}:${observed.id}`) === -1) {
      host.append(stationRow('observed_pick', `${observed.source}:${observed.id}`, true,
        stationParts({ source: observed.source, id: observed.id, name: `${observed.id} (chosen, not near the place)` })));
    }
    if (german && !near.dwd_known) host.append(el('p', 'note', "DWD's list of stations with readings could not be read just now: every DWD station is offered."));
    for (const radio of host.querySelectorAll('input[name=observed_pick]')) {
      radio.addEventListener('change', () => {
        const value = radio.value;
        observed = value ? { source: value.split(':')[0], id: value.split(':').slice(1).join(':') } : null;
        renderStations();
        touched();
      });
    }

    // MOSMIX
    const mos = $('mosmix-pick');
    mos.innerHTML = '';
    const nearest = (near.mosmix || [])[0];
    mos.append(stationRow('mosmix_pick', '', !mosmixStation, autoParts('The nearest', nearest
      ? `now: ${nearest.name} (${nearest.id}), ${nearest.km} km`
      : 'none within 60 km: MOSMIX cannot forecast here, choose models of your own')));
    const ids = [];
    for (const station of (near.mosmix || []).slice(0, 4)) {
      ids.push(station.id);
      mos.append(stationRow('mosmix_pick', station.id, Boolean(mosmixStation && mosmixStation.id === station.id),
        stationParts({ source: 'dwd', id: station.id, name: station.name, elev: station.elev, km: station.km })));
    }
    if (mosmixStation && ids.indexOf(mosmixStation.id) === -1) {
      mos.append(stationRow('mosmix_pick', mosmixStation.id, true,
        stationParts({ source: 'dwd', id: mosmixStation.id, name: `${mosmixStation.name || mosmixStation.id} (chosen)` })));
    }
    for (const radio of mos.querySelectorAll('input[name=mosmix_pick]')) {
      radio.addEventListener('change', () => {
        const found = (near.mosmix || []).find((s) => s.id === radio.value);
        mosmixStation = radio.value ? { id: radio.value, name: found ? found.name : (mosmixStation && mosmixStation.name) || '' } : null;
        renderStations();
        touched();
      });
    }

    // On the map: the stations as dots, the chosen one bigger. A click on
    // one chooses it for "Right now".
    if (stationLayer && window.L) {
      stationLayer.clearLayers();
      for (const pair of lists) {
        for (const station of pair[1]) {
          const chosen = Boolean(observed && observed.source === station.source && observed.id === station.id);
          const dot = L.circleMarker([station.lat, station.lon], {
            radius: chosen ? 9 : 6,
            weight: chosen ? 3 : 1.5,
            color: '#fff',
            fillColor: SOURCE_COLOR[station.source],
            fillOpacity: 0.95,
          });
          dot.bindTooltip(`${SOURCE_LABEL[station.source]} ${station.id}: ${station.name}, ${station.km} km`);
          dot.on('click', (event) => {
            L.DomEvent.stopPropagation(event);
            observed = { source: station.source, id: station.id };
            renderStations();
            touched();
          });
          stationLayer.addLayer(dot);
        }
      }
    }
  }

  /* ---------- earlier versions ---------- */

  async function loadVersions() {
    const host = $('versions');
    host.innerHTML = '';
    $('versions-count').textContent = '';
    if (state.isNew) {
      host.append(el('li', 'note', 'None yet: this event is new.'));
      return;
    }
    try {
      const data = await api(`/events/${encodeURIComponent(state.editing.slug)}/history`);
      if (!data.versions.length) host.append(el('li', 'note', 'None yet. Every save keeps the version before it here.'));
      else $('versions-count').textContent = String(Math.min(12, data.versions.length));
      for (const version of data.versions.slice(0, 12)) {
        const row = el('li');
        row.append(el('span', null, `${whenTime.format(new Date(version.saved * 1000))}: ${version.note}`));
        if (version.entry) {
          const load = el('button', 'press is-small', 'Put it in the form');
          load.type = 'button';
          load.addEventListener('click', () => {
            const baseline = state.baseline;
            openEditor(version.entry);
            state.baseline = baseline;
            touched();
            say($('editor-message'), `The version of ${whenTime.format(new Date(version.saved * 1000))} is in the form. Save to keep it.`, 'warn');
          });
          row.append(load);
        }
        host.append(row);
      }
    } catch (problem) {
      host.append(el('li', 'note', problem.message));
    }
  }

  /* ---------- reading the form back ---------- */

  function setOrDrop(object, key, value) {
    if (value === '' || value === null || value === undefined || value === false) delete object[key];
    else object[key] = value;
  }

  function collect() {
    const e = clone(state.editing || {});
    e.slug = form.slug.value.trim().toLowerCase();
    e.kind = form.kind.value;
    e.tier = e.kind === 'convention' ? 'convention' : 'event';
    e.name = form.name.value.trim();
    setOrDrop(e, 'short_name', form.short_name.value.trim());
    e.start = form.start.value.trim();
    e.end = form.end.value.trim();
    e.timezone = form.timezone.value.trim();
    // Written when it was written before, or when it is not the default.
    const travel = parseInt(form.travel_days.value, 10);
    const travelDefault = e.tier === 'convention' ? 1 : 0;
    if (has(state.editing || {}, 'travel_days') || travel !== travelDefault) e.travel_days = travel;
    else delete e.travel_days;
    setOrDrop(e, 'tbc', form.tbc.checked);

    const kiosk = {};
    setOrDrop(kiosk, 'units', form.kiosk_units.value);
    setOrDrop(kiosk, 'wind', form.kiosk_wind.value);
    setOrDrop(kiosk, 'clock', form.kiosk_clock.value);
    Object.assign(kiosk, A.kiosk.values());
    if (Object.keys(kiosk).length) e.kiosk = kiosk;
    else delete e.kiosk;

    setOrDrop(e, 'website', form.website.value.trim());
    const people = parseInt(form.attendance.value, 10);
    setOrDrop(e, 'attendance', people > 0 ? people : '');
    const partner = Object.assign({}, e.partner || {});
    setOrDrop(partner, 'name', form.partner_name.value.trim());
    setOrDrop(partner, 'logo', pics.logo);
    setOrDrop(partner, 'tagline', form.partner_tagline.value.trim());
    setOrDrop(partner, 'blurb', form.partner_blurb.value.trim());
    // Shown under "Trusted by" unless said otherwise: only "no" is written.
    if (form.showcase.checked) delete partner.showcase;
    else partner.showcase = false;
    if (Object.keys(partner).length) e.partner = partner;
    else delete e.partner;
    if (pics.cover) {
      const cover = { image: pics.cover };
      const focus = parseInt(form.cover_focus.value, 10);
      if (Number.isFinite(focus) && focus !== 50) cover.focus = focus;
      if (form.cover_credit.value.trim()) cover.credit = form.cover_credit.value.trim();
      e.cover = cover;
    } else {
      delete e.cover;
    }
    if (form.look_style.value) {
      e.look = { style: form.look_style.value, accent: form.look_accent.value, ground: form.look_ground.value };
    } else {
      delete e.look;
    }
    setOrDrop(e, 'sample', form.sample.checked);
    // A sample previews unless told not to; anything else only when asked.
    if (form.sample.checked) {
      if (form.preview.checked) delete e.preview;
      else e.preview = false;
    } else {
      setOrDrop(e, 'preview', form.preview.checked);
    }

    const loc = Object.assign({}, e.location || {});
    const at = placeKey();
    setOrDrop(loc, 'latitude', at ? at.lat : '');
    setOrDrop(loc, 'longitude', at ? at.lon : '');
    setOrDrop(loc, 'name', form.location_name.value.trim());
    setOrDrop(loc, 'city', form.city.value.trim());
    setOrDrop(loc, 'country', form.country.value.trim().toUpperCase());
    e.location = loc;

    const dwd = Object.assign({}, e.dwd || {});
    const cells = form.warncells.value.split(/[\s,;]+/).filter(Boolean);
    if (cells.length) dwd.warncells = cells;
    else delete dwd.warncells;
    const codes = form.warn_codes.value.split(/[\s,;]+/).filter(Boolean).slice(0, 20);
    if (codes.length) e.warnings = { codes };
    else delete e.warnings;
    if (mosmixStation) {
      dwd.station_id = mosmixStation.id;
      if (mosmixStation.name) dwd.station_name = mosmixStation.name;
      else delete dwd.station_name;
    } else {
      delete dwd.station_id;
      delete dwd.station_name;
    }
    if (Object.keys(dwd).length) e.dwd = dwd;
    else delete e.dwd;
    if (observed) e.observed = { source: observed.source, id: observed.id };
    else delete e.observed;

    // The chain is set under Area and models, Each event (2026-11-29): kept.
    return e;
  }

  $('editor-raw-toggle').addEventListener('click', () => {
    const raw = $('editor-raw');
    raw.hidden = !raw.hidden;
    if (!raw.hidden) raw.textContent = JSON.stringify(collect(), null, 2);
  });

  function problems(entry) {
    if (!entry.name) return ['name', 'Give it a name.'];
    if (!/^[a-z0-9][a-z0-9-]*$/.test(entry.slug)) return ['slug', 'The link: lower-case letters, digits and dashes.'];
    if (state.isNew && state.events.some((e) => e.slug === entry.slug)) return ['slug', `There is an event at /e/${entry.slug} already.`];
    if (!entry.start) return ['start', 'When does it start?'];
    if (!placeKey()) return [form.latitude.value === '' ? 'latitude' : 'longitude', 'Put it on the map.'];
    return null;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const entry = collect();
    const message = $('editor-message');
    const wrong = problems(entry);
    if (wrong) {
      say(message, wrong[1], 'error');
      const field = form[wrong[0]];
      // A field in a folded part (the coordinates): unfold it first.
      const fold = field && field.closest ? field.closest('details') : null;
      if (fold) fold.open = true;
      if (field && field.focus) field.focus();
      return;
    }
    $('editor-save').disabled = true;
    try {
      const result = await api(`/events/${encodeURIComponent(entry.slug)}`, { method: 'PUT', body: entry });
      state.editing = entry;
      state.isNew = false;
      // The list beside follows: the new name, dates and phase.
      state.events = state.events.filter((e) => e.slug !== entry.slug).concat([entry]);
      if (result.checked) state.checked[entry.slug] = result.checked;
      renderCards();
      setSlugMode();
      $('editor-delete').hidden = false;
      $('editor-view').hidden = false;
      $('editor-view').href = `/e/${encodeURIComponent(entry.slug)}`;
      $('kiosk-link').hidden = false;
      $('kiosk-link').href = `/e/${encodeURIComponent(entry.slug)}/display`;
      $('editor-title').textContent = entry.name || entry.slug;
      state.baseline = JSON.stringify(collect());
      touched();
      showLook(); // a new event has a page to preview now
      const check = result.checked || {};
      say(message, `Saved. ${check.error ? `Note: ${check.error}` : 'The site shows it from now on.'}`, check.error ? 'warn' : 'ok');
      if (!$('editor-raw').hidden) $('editor-raw').textContent = JSON.stringify(entry, null, 2);
      loadVersions();
    } catch (problem) {
      say(message, `Not saved: ${problem.message}`, 'error');
    } finally {
      $('editor-save').disabled = false;
    }
  });

  twice($('editor-delete'), 'Click again to delete it', async () => {
    try {
      await api(`/events/${encodeURIComponent(state.editing.slug)}`, { method: 'DELETE' });
      state.baseline = '';
      closeEditor();
    } catch (problem) {
      say($('editor-message'), problem.message, 'error');
    }
  });

  /* ------------------------------------------------------------ the section */

  A.section('events', {
    // An event left open keeps its form as it was; else the list is read again.
    show() {
      if (!editorOpen()) loadEvents();
    },
    unsaved: () => (isDirty() ? 'This event has changes that are not saved yet.' : ''),
    drop: closeEditor,
  });

  // For the other sections: Forecast models picks "your convention" from
  // the events and shows its card; its "Edit this event" opens the editor.
  A.events = {
    open: openEditor,
    card: eventCard,
    isDirty,
    /** slug -> name of every event, read first if the list is not here yet. */
    async names() {
      if (!state.events.length) await loadEvents();
      const out = {};
      for (const raw of state.events) out[raw.slug] = raw.name || raw.slug;
      return out;
    },
  };
})(window.FW_ADMIN);
