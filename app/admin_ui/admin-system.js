/* System and Hub (clean round 2026-12-13; was the Health tab, the admin's
   own password under Furcasters, and the Hub tab of admin.js).

   System: Open-Meteo's free limits against what this instance sends, each
   model's health, the line to the Weatherfur hub (listed or not, last read),
   the rest (worker, long range, database, logins), your admin password.
   Read again every 30 seconds while the page is open (/admin/api/health).
   The server's log (2026-12-13, /admin/api/logs, app/logbuffer.py): the
   newest lines first, from a chosen level up, searched, by part; new lines
   come in every 4 seconds while "Follow live" is on.

   Hub: only on a hub (hub.enabled): the other cons' instances it reads,
   and their events waiting for a yes (/admin/api/hub, app/hub/federation.py).

   Fixed 2026-12-13: admin.js had two functions named ago(), and the second
   (the hub's, a date) won, so "last read 10 min ago" came out as a date in
   January 1970. They are agoWords() and readAt() now. ES2018. */
(function (A) {
  'use strict';

  const { $, el, has, api, say, twice, tag, when, whenTime, number, kb } = A;

  /* ------------------------------------------------------------ health */

  function meter(label, used, limit) {
    const box = el('div', 'meter');
    const share = limit ? used / limit : 0;
    if (share >= 0.9) box.classList.add('is-full');
    else if (share >= 0.6) box.classList.add('is-high');
    box.append(el('div', 'k', label));
    const value = el('div', 'v', number.format(used));
    value.append(el('small', null, ` of ${number.format(limit)}`));
    box.append(value);
    const bar = el('div', 'bar');
    const fill = el('i');
    fill.style.setProperty('--p', `${Math.min(100, share * 100).toFixed(1)}%`);
    bar.append(fill);
    box.append(bar);
    return box;
  }

  function spark(host, values, todayIndex) {
    host.innerHTML = '';
    const most = Math.max(1, ...values);
    values.forEach((v, i) => {
      const bar = el('i');
      bar.style.setProperty('--h', `${Math.max(v ? 3 : 0, (v / most) * 100).toFixed(1)}%`);
      bar.title = number.format(v);
      if (i === todayIndex) bar.classList.add('is-today');
      host.append(bar);
    });
  }

  /* ---------- the hub line (2026-11-28) ---------- */

  const HUB_TAG = {
    ok: ['Healthy', 'is-own'],
    waiting: ['Waiting for the first read', 'is-quiet'],
    quiet: ['No read for hours', 'is-sample'],
    problem: ['Not reachable', 'is-bad'],
    off: ['Off', 'is-quiet'],
  };

  /** "just now", "12 min ago", "3 h ago", "4 days ago". */
  function agoWords(seconds) {
    if (seconds === null || seconds === undefined) return '';
    if (seconds < 90) return 'just now';
    if (seconds < 5400) return `${Math.round(seconds / 60)} min ago`;
    if (seconds < 172800) return `${Math.round(seconds / 3600)} h ago`;
    return `${Math.round(seconds / 86400)} days ago`;
  }

  function showHubLink(data) {
    const tag = HUB_TAG[data.status] || [data.status, 'is-quiet'];
    $('hublink-tag').textContent = tag[0];
    $('hublink-tag').className = `tag ${tag[1]}`;
    $('hublink-listed').checked = data.listed;
    $('hublink-feedback').checked = Boolean(data.share_feedback);
    $('hublink-word').textContent = data.listed ? 'Listed in the hub' : 'Not in the hub';
    $('hublink-url').href = data.hub_url;
    $('hublink-url').textContent = data.hub_url.replace(/^https?:\/\//, '');
    const facts = $('hublink-facts');
    facts.innerHTML = '';
    const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
    const reach = data.reach || {};
    fact('The hub from here', reach.ok
      ? `answers (HTTP ${reach.status}, ${reach.ms} ms)`
      : `does not answer${reach.error ? ` (${reach.error})` : reach.status ? ` (HTTP ${reach.status})` : ''}: the hub or this server's internet may be down`);
    const read = data.last_read;
    fact('Last read by the hub', read
      ? `${whenTime.format(new Date(read.at))} (${agoWords(data.last_read_age_s)}), ${read.listed ? 'listed' : 'told "not listed"'}`
      : data.listed ? 'not yet: the hub reads within half an hour once its operator has added you' : 'never');
    fact('What the hub gets', data.listed
      ? `${data.venue ? 'your convention, ' : ''}the name, place, picture and upcoming events (no samples)${data.share_feedback ? ', the feedback totals' : ''}, at ${data.manifest_url}`
      : 'only "not listed": nothing else leaves this instance');
    if (data.share_feedback && data.share_feedback_since) fact('Feedback shared since', whenTime.format(new Date(data.share_feedback_since)));
    if (data.since) fact(data.listed ? 'Listed since' : 'Off since', whenTime.format(new Date(data.since)));
  }

  async function loadHubLink(check) {
    try {
      showHubLink(await api(`/hublink${check ? '?check=1' : ''}`));
      if (check) say($('hublink-message'), 'Checked just now.', 'ok');
    } catch (problem) {
      say($('hublink-message'), problem.message, 'error');
    }
  }

  $('hublink-check').addEventListener('click', () => loadHubLink(true));
  $('hublink-listed').addEventListener('change', async () => {
    const listed = $('hublink-listed').checked;
    try {
      showHubLink(await api('/hublink', { method: 'PUT', body: { listed } }));
      A.models.hubListed(listed); // the same tick on Forecast models
      say($('hublink-message'), listed
        ? 'Listed again: the hub picks it up at its next read.'
        : 'Off: the hub drops this instance at its next read, within half an hour.', listed ? 'ok' : 'warn');
    } catch (problem) {
      $('hublink-listed').checked = !listed;
      say($('hublink-message'), problem.message, 'error');
    }
  });

  // Sharing the feedback totals: the same setting as under Feedback.
  $('hublink-feedback').addEventListener('change', async () => {
    const on = $('hublink-feedback').checked;
    try {
      showHubLink(await api('/hublink', { method: 'PUT', body: { share_feedback: on } }));
      say($('hublink-message'), on
        ? 'Feedback shared: the hub gets the totals at its next read.'
        : 'Feedback not shared any more: the hub drops the totals at its next read.', on ? 'ok' : 'warn');
    } catch (problem) {
      $('hublink-feedback').checked = !on;
      say($('hublink-message'), problem.message, 'error');
    }
  });

  /* ---------- the WeatherFur API (2026-12-21, /admin/api/switches) ---------- */

  function showApi(data) {
    $('api-on').checked = Boolean(data.public_api_effective);
    $('api-on').disabled = !data.public_api_config;
    $('api-word').textContent = data.public_api_effective ? 'Open to other sites and apps' : 'Off';
    const facts = $('api-facts');
    facts.innerHTML = '';
    const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
    if (!data.public_api_config) fact('config.json', 'api.public_api_enabled is false there, which wins: the switch here cannot turn it on.');
    fact('Keeps working', 'this site\u2019s pages, the widget, the info kiosk, the hub listing, the furcasters\u2019 warning feeds for apps and RSS, your stations sending readings');
    if (data.public_api_since) fact(data.public_api ? 'On since' : 'Off since', whenTime.format(new Date(data.public_api_since)));
  }

  async function loadApi() {
    try {
      showApi(await api('/switches'));
    } catch (problem) {
      say($('api-message'), problem.message, 'error');
    }
  }

  $('api-on').addEventListener('change', async () => {
    const on = $('api-on').checked;
    try {
      showApi(await api('/switches', { method: 'PUT', body: { public_api: on } }));
      say($('api-message'), on
        ? 'On: other sites and apps can read the forecast again.'
        : 'Off: /api/v1 and the API pages answer "not found" now. Anyone using them sees that at their next request.', on ? 'ok' : 'warn');
    } catch (problem) {
      $('api-on').checked = !on;
      say($('api-message'), problem.message, 'error');
    }
  });

  async function loadHealth() {
    try {
      const data = await api('/health');
      const om = data.openmeteo || {};
      const meters = $('om-meters');
      meters.innerHTML = '';
      if (om.error) {
        meters.append(el('p', 'message is-error', om.error));
      } else {
        const limits = om.limits;
        meters.append(
          meter('Last minute', om.minute, limits.minute),
          meter('This hour', om.hour, limits.hour),
          meter('Today (UTC)', om.day, limits.day),
          meter('This month', om.month, limits.month),
        );
        spark($('om-days'), om.days.map((d) => d.calls), om.days.length - 1);
        const axis = $('om-days-axis');
        axis.innerHTML = '';
        axis.append(el('span', null, om.days[0].day.slice(5)), el('span', null, 'today'));
        spark($('om-hours'), om.hours_today.map((h) => h.calls), new Date().getUTCHours());
        $('om-note').textContent = om.own_server_or_key
          ? 'This instance uses its own Open-Meteo server or a paid key: the free limits above do not apply.'
          : 'Open-Meteo may count a request with many variables as more than one call, so its own count can be a little higher. "Last minute" starts again at a restart.';
      }

      api('/instance/health').then((h) => {
        const tag = $('health-models-status');
        tag.textContent = statusWord(h.status);
        tag.className = `tag ${STATUS_TAG[h.status] || ''}`;
        healthTable($('health-models'), h.models || []);
      }, () => {});

      const facts = $('health-facts');
      facts.innerHTML = '';
      const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
      const w = data.worker || {};
      fact('Native DWD models', w.error ? w.error : w.enabled && w.paused ? 'Paused in low spec mode (forecasts come through Open-Meteo)' : w.enabled ? `On: ${w.usage_today_mb} of ${w.budget_mb} MB fetched today${w.last_error ? `. Last error: ${w.last_error}` : ''}` : 'Off (forecasts come through Open-Meteo)');
      const lr = data.longrange || {};
      fact('Long-range outlook', lr.error ? lr.error : `${lr.running ? 'Running' : 'Stopped'}${lr.last_cycle ? `, last looked ${whenTime.format(new Date(lr.last_cycle))}` : ''}`);
      const db = data.database || {};
      if (db.error) {
        fact('Database', db.error);
      } else {
        const c = db.counts || {};
        fact('Database', `${db.path}, ${kb(db.bytes || 0)}: ${c.events} events (${c.event_history} earlier versions), ${c.images} pictures (${kb(db.image_bytes || 0)}), ${c.warnings} furcaster warnings, ${c.stations} own stations, ${c.readings} readings`);
      }
      const st = data.stations || {};
      fact('Stations of the world', `${st.noaa_stations ? `${number.format(st.noaa_stations)} NOAA` : 'NOAA list not fetched yet'}, ${st.poi_stations ? `${number.format(st.poi_stations)} DWD reporting` : 'DWD list not read yet'}`);
      const logins = data.logins || {};
      const login = (entry) => (entry && entry.set ? `set${entry.set_at ? ` on ${when.format(new Date(entry.set_at * 1000))}` : ''}` : 'not set');
      fact('Admin password', login(logins.admin));
      fact('Furcaster password', login(logins.furcaster));
      fact('Data directory', data.data_dir ? `${data.data_dir} (${data.data_dir_writable ? 'writable' : 'read only'})` : 'none: the bundled files are in use');
      fact('Events on the site', String(data.events));
    } catch (problem) {
      $('om-meters').textContent = problem.message;
    }
  }

  const STATUS_TAG = { ok: 'is-own', idle: 'is-quiet', unknown: 'is-quiet', late: 'is-sample', stale: 'is-bad', failing: 'is-bad' };
  /* The server's status words, in sentence case (the tags used to be in capitals). */
  const STATUS_WORD = { ok: 'OK', idle: 'Idle', unknown: 'Unknown', late: 'Late', stale: 'Stale', failing: 'Failing' };
  const statusWord = (status) => STATUS_WORD[status] || status;

  /* ---------- health and history ---------- */

  function healthTable(table, rows) {
    table.innerHTML = '';
    const head = el('tr');
    ['Model', 'Status', 'Latest run', 'Delay', 'Fetches', 'Last problem'].forEach((h) => head.append(el('th', null, h)));
    table.append(head);
    if (!rows.length) {
      const tr = el('tr');
      const td = el('td', 'note', 'No models set up yet.');
      td.colSpan = 6;
      tr.append(td);
      table.append(tr);
      return;
    }
    for (const r of rows) {
      const tr = el('tr');
      const name = el('td');
      name.append(el('b', null, r.name));
      if (r.in_chain) name.append(el('small', null, ' in the chain'));
      const status = el('td');
      const tag = el('span', `tag ${STATUS_TAG[r.status] || ''}`, statusWord(r.status));
      status.append(tag);
      if (r.why) status.append(el('small', null, ` ${r.why}`));
      tr.append(
        name,
        status,
        el('td', null, r.run ? `${whenTime.format(new Date(r.run))} (${r.run_age_h} h ago)` : 'n/a'),
        el('td', null, r.delay_h !== undefined && r.delay_h !== null ? `${r.delay_h} h` : ''),
        el('td', null, `${r.fetches_ok} ok${r.fetches_failed ? `, ${r.fetches_failed} failed` : ''}`),
        el('td', null, r.last_failure ? `${whenTime.format(new Date(r.last_failure))}: ${r.last_error}` : ''),
      );
      table.append(tr);
    }
  }

  /* ------------------------------------------------------------ hub (phase 3) */

  /** When the hub last read an instance (Unix seconds), or "never". */
  function readAt(seconds) {
    if (!seconds) return 'never';
    return whenTime.format(new Date(seconds * 1000));
  }

  function hubButton(label, className, run) {
    const button = el('button', `press is-small${className ? ` ${className}` : ''}`, label);
    button.type = 'button';
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        renderHub((await run()).hub);
      } catch (problem) {
        button.disabled = false;
        button.textContent = problem.message;
      }
    });
    return button;
  }

  function hubEvent(inst, ev) {
    const row = el('li');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    head.append(el('b', null, ev.name || ev.slug));
    const tags = { pending: ['Waiting for you', 'is-open'], approved: ['Shown', 'is-live'], rejected: ['Not shown', 'is-past'] };
    const [label, kind] = tags[ev.status] || [ev.status, 'is-quiet'];
    head.append(tag(label, kind));
    if (ev.note) head.append(tag(ev.note, 'is-bad'));
    what.append(head);
    what.append(el('p', null, `/e/${ev.slug}: ${(ev.start || '').slice(0, 10)} to ${(ev.end || '').slice(0, 10)}${ev.city ? `, ${ev.city}` : ''}`));
    const page = el('a', null, ev.page);
    page.href = ev.page;
    page.target = '_blank';
    page.rel = 'noopener noreferrer';
    const pageLine = el('p', 'note', 'Its page: ');
    pageLine.append(page);
    what.append(pageLine);
    const shown = ev.status === 'approved' ? ev.approved : { website: ev.website, logo_src: ev.logo_src };
    what.append(el('p', 'note', `Website: ${shown.website || 'none'}. Logo: ${shown.logo_src ? (ev.status === 'approved' ? (shown.logo ? 'copied here' : `left out (${shown.logo_error || 'none'})`) : 'offered') : 'none'}.`));
    const waiting = ev.waiting || {};
    if (Object.keys(waiting).length) {
      const changes = [];
      if (has(waiting, 'website')) changes.push(`website to ${waiting.website || 'none'}`);
      if (has(waiting, 'logo_src')) changes.push(waiting.logo_src ? 'a new logo' : 'no logo');
      what.append(el('p', 'message is-warn', `They changed ${changes.join(' and ')}. Until you accept it, the hub keeps what you approved.`));
    }
    const actions = el('div', 'do');
    const base = `/hub/events/${encodeURIComponent(inst.id)}/${encodeURIComponent(ev.slug)}`;
    if (ev.status !== 'approved') actions.append(hubButton('Show it', 'is-primary', () => api(`${base}/approve`, { method: 'POST' })));
    if (ev.status !== 'rejected') actions.append(hubButton(ev.status === 'approved' ? 'Hide it' : 'Not this one', '', () => api(`${base}/reject`, { method: 'POST' })));
    if (Object.keys(waiting).length) {
      actions.append(hubButton('Accept the change', 'is-primary', () => api(`${base}/accept-changes`, { method: 'POST' })));
      actions.append(hubButton('Keep the old', '', () => api(`${base}/decline-changes`, { method: 'POST' })));
    }
    row.append(what, actions);
    return row;
  }

  function renderHub(data) {
    $('hub-every').textContent = data.refresh_minutes;
    const testing = data.testing || {};
    const on = [testing.allow_private && 'hub.allow_private', testing.allow_http && 'hub.allow_http'].filter(Boolean);
    say($('hub-testing'), on.length ? `${on.join(' and ')} on: this hub may read machines on the home network and plain http. For testing only; switch it off before the hub is public.` : '', 'error');
    const host = $('hub-instances');
    host.innerHTML = '';
    if (!data.instances.length) host.append(el('p', 'note', 'No instances yet.'));
    for (const inst of data.instances) {
      const card = el('div', 'card');
      const head = el('div', 'fc-head');
      head.append(el('h2', null, inst.name || inst.base_url));
      if (inst.listed === false) head.append(tag('They do not want to be listed', 'is-past'));
      else if (inst.last_error) head.append(tag('Last read failed', 'is-bad'));
      else if (inst.stale) head.append(tag('Not read for a while', 'is-bad'));
      else if (inst.last_ok) head.append(tag('Read', 'is-live'));
      card.append(head);
      card.append(el('p', 'note', `${inst.base_url}: last read ${readAt(inst.last_ok)}, last tried ${readAt(inst.last_try)}${inst.failures ? `, ${inst.failures} failures in a row` : ''}.`));
      if (inst.last_error) card.append(el('p', 'message is-error', inst.last_error));
      if (inst.problems && inst.problems.length) {
        const list = el('ul', 'note');
        for (const problem of inst.problems) list.append(el('li', null, `Left out: ${problem}`));
        card.append(list);
      }
      const rows = el('ul', 'rows');
      for (const ev of inst.events) rows.append(hubEvent(inst, ev));
      if (!inst.events.length) rows.append(el('li', 'note', inst.listed === false ? 'Nothing: they took their consent back.' : 'No upcoming events offered.'));
      card.append(rows);
      const actions = el('div', 'actions');
      actions.append(hubButton('Read it now', '', () => api(`/hub/instances/${encodeURIComponent(inst.id)}/refresh`, { method: 'POST' })));
      const remove = el('button', 'press is-small is-danger', 'Take off the list');
      remove.type = 'button';
      twice(remove, 'Click again: its events go too', async () => {
        renderHub((await api(`/hub/instances/${encodeURIComponent(inst.id)}`, { method: 'DELETE' })).hub);
      });
      actions.append(remove);
      card.append(actions);
      host.append(card);
    }
  }

  async function loadHub() {
    try {
      renderHub(await api('/hub'));
    } catch (problem) {
      $('hub-instances').textContent = problem.message;
    }
  }

  $('hub-add-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const message = $('hub-add-message');
    say(message, 'Reading it ...');
    try {
      const data = await api('/hub/instances', { method: 'POST', body: { base_url: form.base_url.value.trim() } });
      const r = data.result || {};
      say(message, r.outcome === 'failed' ? `Added, but reading failed: ${r.error}` : r.outcome === 'not listed' ? 'Added. They have not agreed to be listed yet.' : `Added and read: ${r.new || 0} events wait for you.`, r.outcome === 'failed' ? 'error' : 'ok');
      form.reset();
      renderHub(data.hub);
    } catch (problem) {
      say(message, problem.message, 'error');
    }
  });

  /* ------------------------------------------------------------ the sections */

  A.passwordForm('admin-password-form', 'admin-password-message', 'admin', () => {
    setTimeout(() => A.showLogin({ password_set: true }), 1500);
  });

  /* ------------------------------------------------------------ logs (2026-12-13) */

  /* Python's standard levels, lowest first. The filter is a minimum: Info
     shows Info, Warning, Error and Critical. Colours in admin.css (.lv-*). */
  const LEVELS = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'];
  const LEVEL_WORD = { DEBUG: 'Debug', INFO: 'Info', WARNING: 'Warning', ERROR: 'Error', CRITICAL: 'Critical' };
  const SHOWN = 500; // lines on screen at most
  const FOLLOW_EVERY = 4000;
  const logs = { last: 0, timer: 0, typing: 0 };
  const clock = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  const dayClock = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });

  /** The address for the lines the filters ask for; only newer than `after`. */
  function logQuery(after) {
    const query = new URLSearchParams({
      level: $('logs-level').value,
      q: $('logs-q').value.trim(),
      logger: $('logs-logger').value,
      limit: String(SHOWN),
    });
    if (after) query.set('after', String(after));
    return `/logs?${query}`;
  }

  /** One line: time, level, the part of the server, the words; a traceback folded. */
  function logLine(entry) {
    const line = el('li', `log-line lv-${String(entry.level).toLowerCase()}`);
    const at = new Date(entry.time * 1000);
    const today = at.toDateString() === new Date().toDateString();
    const time = el('time', null, (today ? clock : dayClock).format(at));
    time.dateTime = at.toISOString();
    const part = el('span', 'lg', entry.logger);
    part.title = entry.logger; // cut short when long
    line.append(time, el('span', 'lv', LEVEL_WORD[entry.level] || entry.level), part, el('span', 'msg', entry.message));
    if (entry.exc) {
      const more = el('details', 'exc');
      more.append(el('summary', null, 'Traceback'), el('pre', null, entry.exc));
      line.append(more);
    }
    return line;
  }

  /** Lines per level in the last 24 hours; a click shows that level and up. */
  function showCounts(counts) {
    const host = $('log-counts');
    host.innerHTML = '';
    const floor = $('logs-level').value;
    for (const level of LEVELS) {
      const on = level === floor;
      const button = el('button', `log-count lv-${level.toLowerCase()}${on ? ' is-on' : ''}`);
      button.type = 'button';
      button.append(el('b', null, number.format(counts[level] || 0)), el('span', null, LEVEL_WORD[level]));
      button.title = `Show ${LEVEL_WORD[level]} and up`;
      button.setAttribute('aria-pressed', String(on));
      button.addEventListener('click', () => {
        $('logs-level').value = level;
        loadLogs();
      });
      host.append(button);
    }
  }

  /** The parts of the server that wrote something, with their parents
      ("app.dwd" for "app.dwd.client"): choosing one shows it and below. */
  function showLoggers(names) {
    const all = new Set();
    for (const name of names) {
      const parts = name.split('.');
      for (let n = 1; n <= parts.length; n++) all.add(parts.slice(0, n).join('.'));
    }
    const sorted = Array.from(all).sort();
    const select = $('logs-logger');
    const have = Array.from(select.options).slice(1).map((option) => option.value);
    if (have.join('|') === sorted.join('|')) return;
    const chosen = select.value;
    select.innerHTML = '';
    select.append(new Option('Every part', ''));
    for (const name of sorted) select.append(new Option(name, name));
    select.value = all.has(chosen) ? chosen : '';
  }

  function afterLogs(data) {
    logs.last = data.last;
    showCounts(data.counts || {});
    showLoggers(data.loggers || []);
    const list = $('log-lines');
    const empty = list.querySelector('li.note');
    if (list.children.length > 1 && empty) empty.remove();
    if (!list.children.length) list.append(el('li', 'note', 'No lines like that yet.'));
    $('logs-note').textContent = `The newest ${number.format(data.size)} lines since ${whenTime.format(new Date(data.started * 1000))}, kept in memory (a restart empties them); the counts are for the last 24 hours. Passwords, tokens and cookies are hidden.`;
  }

  /** A fresh list: the page opened or a filter changed. */
  async function loadLogs() {
    try {
      const data = await api(logQuery(0));
      say($('logs-message'), '');
      const list = $('log-lines');
      list.innerHTML = '';
      for (const entry of data.entries) list.append(logLine(entry));
      list.scrollTop = 0;
      afterLogs(data);
    } catch (problem) {
      say($('logs-message'), problem.message, 'error');
    }
  }

  /** Following live: only the lines since the last look go on top. Someone
      reading further down keeps their place. */
  async function followLogs() {
    if (!$('logs-follow').checked || document.hidden) return;
    try {
      const data = await api(logQuery(logs.last));
      const list = $('log-lines');
      if (data.entries.length) {
        const fresh = document.createDocumentFragment();
        for (const entry of data.entries) fresh.append(logLine(entry));
        const before = list.scrollHeight;
        list.prepend(fresh);
        if (list.scrollTop > 0) list.scrollTop += list.scrollHeight - before;
        while (list.children.length > SHOWN) list.lastElementChild.remove();
      }
      say($('logs-message'), '');
      afterLogs(data);
    } catch (problem) {
      say($('logs-message'), problem.message, 'error');
    }
  }

  $('logs-level').addEventListener('change', loadLogs);
  $('logs-logger').addEventListener('change', loadLogs);
  $('logs-q').addEventListener('input', () => {
    clearTimeout(logs.typing);
    logs.typing = setTimeout(loadLogs, 350);
  });
  $('logs-follow').addEventListener('change', followLogs);

  let healthTimer = 0;
  A.section('health', {
    show() {
      loadHealth();
      loadHubLink(false);
      loadApi();
      loadLogs();
      clearInterval(healthTimer);
      clearInterval(logs.timer);
      healthTimer = setInterval(loadHealth, 30000);
      logs.timer = setInterval(followLogs, FOLLOW_EVERY);
    },
    hide() {
      clearInterval(healthTimer);
      clearInterval(logs.timer);
    },
  });

  A.section('hub', { show: loadHub });
})(window.FW_ADMIN);
