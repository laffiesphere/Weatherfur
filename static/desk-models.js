/* The furcaster desk: the forecast models (part of the desk, see
   desk-core.js; first built 2026-11-24, simpler 2026-11-28).

   What leads the forecast now in one line; when the admin lets furcasters
   switch, a row of models for the lead and one for the rain chance, and a
   confirm step with a reason. Model health and the recent changes fold
   away. A switch counts for every event without a chain of its own.
   ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;

  const STATUS_CLASS = { ok: 'is-ok', idle: 'is-idle', unknown: 'is-idle', late: 'is-late', stale: 'is-bad', failing: 'is-bad' };
  const STATUS_WORD = { ok: 'On time', idle: 'On stand-by', unknown: 'No run times', late: 'Run late', stale: 'Stopped', failing: 'Failing' };
  const TROUBLE = ['late', 'stale', 'failing'];

  let models = null;
  let pending = { lead: '', prob: '' }; // what the furcaster tapped, not sent yet

  const linkId = (item) => (typeof item === 'string' ? item : item.model);
  const firstOf = (list) => (list || []).map(linkId)[0] || '';
  const statusWord = (status) => (STATUS_WORD[status] || status || '').toLowerCase();

  function shortName(id) {
    const m = ((models && models.models) || []).find((x) => x.id === id);
    if (m && window.FW_MAPPICK) return FW_MAPPICK.shortName(m);
    return m ? m.name : id;
  }

  /** "Now: ICON-D2, then AROME. Rain chance from ICON-D2-EPS." */
  function chainWords(sources) {
    const lead = (sources.forecast || []).map((l) => `${shortName(linkId(l))}${l.until_h ? ` (to +${l.until_h} h)` : ''}`).join(', then ');
    const prob = (sources.probability || []).map((l) => shortName(linkId(l))).join(', then ');
    return lead ? `Now: ${lead}.${prob ? ` Rain chance from ${prob}.` : ''}` : 'No chain set.';
  }

  /** One pill per model: a dot for its health, short name, grid. */
  function switchPills(host, list, chosen, now, onPick) {
    host.innerHTML = '';
    for (const m of list) {
      const pill = el('button', 'dk-pill');
      pill.type = 'button';
      pill.title = `${m.name}: ${statusWord(m.status)}${m.coverage === 'part' ? ', part of the area' : ''}`;
      pill.append(el('span', `dk-dot ${STATUS_CLASS[m.status] || ''}`), el('span', null, FW_MAPPICK.shortName(m)));
      if (m.grid_km) pill.append(el('small', null, `${m.grid_km} km`));
      if (m.id === now) pill.append(el('small', 'dk-pill-now', 'now'));
      pill.classList.toggle('on', m.id === chosen);
      pill.setAttribute('aria-pressed', String(m.id === chosen));
      pill.addEventListener('click', () => onPick(m.id));
      host.append(pill);
    }
  }

  function renderSwitch() {
    const current = models.sources || {};
    const nowLead = firstOf(current.forecast);
    const nowProb = firstOf(current.probability);
    const usable = models.models.filter((m) => m.coverage !== 'none');
    const byGrid = (a, b) => (a.grid_km || 99) - (b.grid_km || 99);
    switchPills($('switch-lead'), usable.filter((m) => !m.ensemble).sort(byGrid), pending.lead, nowLead, (id) => {
      pending.lead = id;
      pending.automatic = false;
      renderSwitch();
    });
    // Automatic first: the best chain for each event's region.
    const auto = el('button', 'dk-pill', 'Automatic');
    auto.type = 'button';
    auto.title = 'Each event gets the best models for its region';
    if (models.automatic) auto.append(el('small', 'dk-pill-now', 'now'));
    auto.classList.toggle('on', pending.automatic);
    auto.setAttribute('aria-pressed', String(pending.automatic));
    auto.addEventListener('click', () => {
      pending = { automatic: true, lead: '', prob: '' };
      renderSwitch();
    });
    $('switch-lead').prepend(auto);
    const ens = usable.filter((m) => m.ensemble).sort(byGrid);
    $('switch-prob').closest('.dk-switch-row').hidden = !ens.length;
    switchPills($('switch-prob'), ens, pending.prob, nowProb, (id) => {
      pending.prob = id;
      pending.automatic = false;
      renderSwitch();
    });
    const changes = [];
    if (pending.automatic && !models.automatic) changes.push('Every event back to the best models for its region.');
    if (!pending.automatic && models.automatic) changes.push('The same models for every event without its own, instead of the best for each region.');
    if (pending.lead && pending.lead !== nowLead) changes.push(`Lead: ${shortName(pending.lead)} instead of ${shortName(nowLead)}.`);
    if (pending.prob && pending.prob !== nowProb) changes.push(`Rain chance: ${shortName(pending.prob)} instead of ${shortName(nowProb)}.`);
    $('switch-confirm').hidden = !changes.length;
    $('switch-what').textContent = changes.length
      ? `${changes.join(' ')} For every event without a chain of its own, at once; the admin can put it back.`
      : '';
  }

  function renderHealth() {
    const list = $('models-list');
    list.innerHTML = '';
    const trouble = models.models.filter((m) => TROUBLE.indexOf(m.status) >= 0);
    const sorted = trouble.concat(models.models.filter((m) => TROUBLE.indexOf(m.status) < 0));
    for (const m of sorted) {
      const li = el('li');
      li.append(el('span', `dk-dot ${STATUS_CLASS[m.status] || ''}`));
      const text = el('span');
      text.append(el('b', null, FW_MAPPICK.shortName(m)));
      const bits = [statusWord(m.status)];
      if (m.run) bits.push(`run ${new Date(m.run).toISOString().slice(11, 13)} UTC`);
      if (m.coverage !== 'full') bits.push(m.coverage === 'none' ? 'outside the area' : 'part of the area');
      if (m.status_why && TROUBLE.indexOf(m.status) >= 0) bits.push(m.status_why);
      text.append(el('small', null, bits.join(', ')));
      li.append(text);
      list.append(li);
    }
    const summary = $('models-health-sum');
    summary.textContent = trouble.length
      ? `Model health: ${trouble.length} of ${models.models.length} need a look (${trouble.map((m) => FW_MAPPICK.shortName(m)).join(', ')})`
      : `Model health: no problems (${models.models.length} models)`;
    const fold = $('models-health');
    fold.classList.toggle('is-trouble', trouble.length > 0);
    if (trouble.length) fold.open = true;
  }

  function renderHistory() {
    const hist = $('models-history');
    hist.innerHTML = '';
    for (const h of models.history || []) {
      const li = el('li');
      li.append(el('b', null, new Date(h.at).toLocaleString('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' })), ` ${h.by}: ${h.chain}`);
      if (h.note) li.append(el('small', null, ` (${h.note})`));
      hist.append(li);
    }
    if (!(models.history || []).length) hist.append(el('li', null, 'None yet.'));
  }

  async function load() {
    const box = $('desk-models');
    try {
      models = await D.api('/models');
    } catch (problem) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const tag = $('models-status');
    tag.textContent = STATUS_WORD[models.status] || models.status;
    tag.className = `dk-state ${STATUS_CLASS[models.status] || ''}`;
    if (!models.set_up) {
      $('models-chain').textContent = 'Your admin has not chosen the models for this instance yet.';
      $('models-list').innerHTML = '';
      $('models-switch').hidden = true;
      return;
    }
    $('models-chain').textContent = models.automatic
      ? `Automatic: each event has the best models for its region. ${chainWords(models.sources || {}).replace('Now:', 'Main event:')}`
      : chainWords(models.sources || {});
    renderHealth();
    renderHistory();
    $('models-switch').hidden = !models.may_switch;
    if (!models.may_switch) {
      $('models-chain').textContent += models.scoped
        ? ' Your role does not include switching them: they are shared by every con on this site.'
        : ' Your admin has not let furcasters switch models.';
      return;
    }
    pending = unchanged();
    renderSwitch();
  }

  /** What holds now, as a choice not yet changed. */
  function unchanged() {
    const now = models.sources || {};
    return models.automatic
      ? { automatic: true, lead: '', prob: '' }
      : { automatic: false, lead: firstOf(now.forecast), prob: firstOf(now.probability) };
  }

  /** Put `id` first in a chain, keeping the rest in order. */
  function moveFirst(list, id, asLink) {
    const rest = (list || []).filter((item) => linkId(item) !== id);
    const old = (list || []).filter((item) => linkId(item) === id)[0];
    return [old || (asLink ? { model: id } : id)].concat(rest);
  }

  async function switchModels() {
    const message = $('switch-message');
    if (!models) return;
    const current = JSON.parse(JSON.stringify(models.sources || {}));
    const leadId = pending.lead || firstOf(current.forecast);
    const next = pending.automatic ? {} : Object.assign({}, current, { forecast: moveFirst(current.forecast, leadId, true) });
    // A lead model's own "until" would hand over too early once it leads.
    if (next.forecast) next.forecast = next.forecast.map((l, i) => (i === 0 && typeof l !== 'string' ? { model: l.model } : l));
    if (pending.prob) next.probability = moveFirst(current.probability, pending.prob, true);
    const name = D.authorName();
    if (!name) {
      D.say(message, 'Choose your name at the top first.', 'error');
      return;
    }
    try {
      await D.api('/models', { method: 'PUT', body: { sources: next, author: name, note: $('switch-note').value.trim() } });
      $('switch-note').value = '';
      D.say(message, 'Switched. The event pages show it with their next load.', 'ok');
      load();
    } catch (problem) {
      D.say(message, problem.message, 'error');
    }
  }

  $('switch-undo').addEventListener('click', () => {
    if (!models) return;
    pending = unchanged();
    $('switch-note').value = '';
    renderSwitch();
  });
  $('switch-go').addEventListener('click', switchModels);

  D.on('start', load);
})();
