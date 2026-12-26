/* Weatherfur -- an event's forecast page (/e/<slug>, /radar, /maps).
   Author: laffiesphere. */

const REFRESH_MS = 5 * 60 * 1000;

/* Which event this page is for. The server only serves this document under
   /e/<slug>, so the slug is always there; the old single-venue addresses
   redirect (see app/main.py). */
const EVENT_MATCH = location.pathname.match(/^\/e\/([a-z0-9][a-z0-9-]*)(?:\/(radar|maps|crystal))?\/?$/);
const EVENT_SLUG = EVENT_MATCH ? EVENT_MATCH[1] : null;
const EVENT_BASE = EVENT_SLUG ? `/e/${EVENT_SLUG}` : '';
/* What the event page puts in front of every API call that is about it. */
const eventQuery = () => (EVENT_SLUG ? `&event=${EVENT_SLUG}` : '');
/** The reader's allergies, scored by the server (app/allergy.py, 2026-12-13). */
const allergyQuery = () => {
  const list = EFW_I18N.getAllergies ? EFW_I18N.getAllergies() : [];
  return list.length ? `&allergy=${list.join(',')}` : '';
};
const DWD_WMS = 'https://maps.dwd.de/geoserver/dwd/wms';

const $ = (id) => document.getElementById(id);
const T = (key, vars) => EFW_I18N.T(key, vars);

const fmt = (value, digits = 0, unit = '') =>
  value === null || value === undefined ? '–' : `${Number(value).toFixed(digits)}${unit}`;

/** obj.a.b without optional chaining (ES2018: see test_frontend_syntax.py).
    A step may be a key or a function of the value so far. */
function dig(value, ...path) {
  for (const step of path) {
    if (value === null || value === undefined) return undefined;
    value = typeof step === 'function' ? step(value) : value[step];
  }
  return value;
}

/** value ?? fallback, for the same reason. */
function orElse(value, fallback) {
  return value === null || value === undefined ? fallback : value;
}

function text(el, value) {
  if (!el) {
    console.warn('Weatherfur: missing element for text update', value);
    return;
  }
  el.textContent = value;
}

let latest = null;
const PAST_CONTEXT_HOURS = 6;
/* Before the event the hourly card shows its first hours, from its start;
   once it has started, the next 24 hours (2026-11-30, the user). */
const FIRST_HOURS = 24;
const STALE_AFTER_MS = 15 * 60 * 1000;

/* When the service worker stored the payload we are showing, or null when it
   came off the network just now. Set from the stamp sw.js puts on its copies. */
let offlineCopyAt = null;
let lastLoadAt = 0;

/* ---------------------------------------------------------------- warnings */

/* Warnings, redrawn: a severity badge -- the level's colour, an icon, the word
   -- instead of the thick coloured edge down the left of every card. Fog keeps
   its calm lilac and says it is no danger; an advance notice keeps its hatch. */

const SVG_WARN =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 2.8 19.5h18.4Z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/><path d="M12 10v4.2" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="17" r="1.25" fill="currentColor"/></svg>';
const SVG_FOG =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h12M6 13h14M4 17h11" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';

/** The badge: colour, icon and severity word, readable on its own colour. */
function warningBadge(warning, compact) {
  const hazard = EFW.isHazard(warning);
  const color = warning.advance ? '#e53935' : hazard ? warning.color || '#fb8c00' : null;
  const badge = document.createElement('span');
  badge.className = `wbadge${hazard ? '' : ' is-info'}${warning.advance ? ' is-advance' : ''}`;
  if (color) {
    badge.style.setProperty('--level', color);
    badge.style.setProperty('--level-ink', EFW.contrastText(color));
  }
  const icon = document.createElement('span');
  icon.className = 'wbadge-icon';
  icon.innerHTML = hazard ? SVG_WARN : SVG_FOG;
  badge.append(icon);
  if (!compact) {
    const word = document.createElement('span');
    word.className = 'wbadge-word';
    word.textContent = warning.advance
      ? T('warnings.advanceShort')
      : hazard
        ? T(`sev.${warning.severity || 'minor'}`)
        : T('warnings.noDanger');
    badge.append(word);
  }
  return badge;
}

function renderWarnings(warnings, data) {
  const host = $('warnings');
  host.innerHTML = '';
  // Outside Germany, when this site could not look (no area codes, a feed
  // down, a country it does not read): not "no warnings", but where the
  // issuer's own are (2026-12-22).
  const issuer = data && data.warnings_issuer;
  if (!warnings.length && issuer && !data.warnings_scope && /^https:\/\//.test(issuer.url || '')) {
    const box = document.createElement('p');
    box.className = 'warnings-elsewhere';
    box.append(document.createTextNode(`${T('warnings.elsewhere', { issuer: issuer.name })} `));
    const link = document.createElement('a');
    link.href = issuer.url;
    link.rel = 'noopener';
    link.target = '_blank';
    link.textContent = T('warnings.elsewhereLink');
    box.append(link);
    host.append(box);
    return;
  }
  if (!warnings.length) return;
  const worst = warnings[0];

  // Fog and its like are official but harmless in a suit: when nothing else is
  // in force, the strip says so with a calmer mark and colour (see isHazard).
  const anyHazard = warnings.some(EFW.isHazard);

  const details = document.createElement('details');
  details.className = 'warnings-summary';

  const summary = document.createElement('summary');
  summary.append(FW_WARN.card({
    kind: worst.kind,
    color: worst.advance ? '#e53935' : anyHazard ? worst.color : '#8f76f4',
    title: worst.event_en || worst.event,
    start: worst.start,
    end: worst.end,
    author: worst.issuer || 'DWD',
  }, { tag: 'span', official: true, danger: EFW.isHazard(worst), keep: true }));

  if (warnings.length > 1) {
    const more = document.createElement('span');
    more.className = 'more';
    more.textContent = T('warnings.more', { n: warnings.length - 1 });
    summary.append(more);
  }

  details.append(summary);

  const detail = document.createElement('div');
  detail.className = 'detail';
  for (const warning of warnings) detail.append(warningCard(warning));
  // Who passed them on to us, with the words that asks for (MeteoAlarm).
  const via = issuer && issuer.via;
  if (via && /^https:\/\//.test(via.url || '')) {
    const credit = document.createElement('p');
    credit.className = 'warnings-via';
    const link = document.createElement('a');
    link.href = via.url;
    link.rel = 'noopener';
    link.target = '_blank';
    link.textContent = via.name;
    const note = document.createElement('span');
    note.lang = 'en';
    note.textContent = ` ${via.note || ''}`;
    credit.append(link, note);
    detail.append(credit);
  }
  details.append(detail);

  host.append(details);
}

/**
 * Warnings from the furcasters, the con's weather volunteers on site
 * (app/furcasters.py): beside DWD's, never among them, with their name and
 * picture (static/warncard.js).
 */
function renderFurcasterWarnings(list) {
  const host = $('furcaster-warnings');
  if (!host) return;
  host.innerHTML = '';
  host.hidden = !list.length;
  for (const item of list) host.append(FW_WARN.card(item));
}

/** Forecasts a person signed (app/forecasts.py), unfolded ones kept open
    when the page draws itself again. */
const openForecasts = new Set();
function renderForecasts(list, contacts) {
  // Who signed a forecast is asked there: nobody is named twice.
  const named = new Set([].concat(...list.map((item) => (item.authors || []).map((a) => a.name))));
  FW_ASK.contacts($('furcaster-contacts'), contacts.filter((c) => !named.has(c.name)));
  const host = $('furcaster-forecasts');
  if (!host) return;
  host.hidden = !list.length;
  host.replaceChildren(...FW_FORECAST.cards(list, {
    contacts,
    isOpen: (item) => openForecasts.has(item.id),
    onToggle: (item, open) => {
      openForecasts[open ? 'add' : 'delete'](item.id);
      queueFit();
    },
  }));
  queueFit(); // it moves where the one-screen layout starts
}

function warningCard(warning) {
  const article = document.createElement('article');
  article.className = `warning${warning.advance ? ' is-advance' : ''}${EFW.isHazard(warning) ? '' : ' is-info'}`;

  const head = document.createElement('div');
  head.className = 'warning-head';
  head.append(warningBadge(warning, false));
  const title = document.createElement('h3');
  title.textContent = warning.event_en || warning.event;
  head.append(title);
  article.append(head);

  // When and where as two pieces laid out side by side, not one string with a
  // separator: a wrapped line must never start with a stray dot.
  const when = document.createElement('p');
  when.className = 'when';
  for (const part of [formatRange(warning.start, warning.end), warning.region]) {
    if (!part) continue;
    const span = document.createElement('span');
    span.textContent = part;
    when.append(span);
  }
  article.append(when);

  if (!EFW.isHazard(warning)) {
    const calm = document.createElement('p');
    calm.className = 'info-note';
    calm.textContent = T('warnings.noHazard');
    article.append(calm);
  }

  if (warning.advance) {
    const note = document.createElement('p');
    note.className = 'advance-note';
    note.textContent = T('warnings.advanceNote');
    article.append(note);
  }

  for (const [value, className] of [
    [warning.headline, 'official'],
    [warning.description, ''],
    [warning.instruction, 'instruction'],
  ]) {
    if (!value) continue;
    const paragraph = document.createElement('p');
    if (className) paragraph.className = className;
    paragraph.lang = warning.language || 'de';
    paragraph.textContent = value;
    article.append(paragraph);
  }
  // Outside Germany (2026-12-22): the issuer, when it was issued and its own
  // page, as every service asks of anyone passing a warning on.
  if (warning.issuer) {
    const credit = document.createElement('p');
    credit.className = 'warning-credit';
    const sent = warning.sent ? EFW_I18N.dateTime(warning.sent, { weekday: 'short' }) : '';
    credit.append(document.createTextNode(sent
      ? T('warnings.issuedBy', { issuer: warning.issuer, when: sent })
      : T('warnings.issuedByNoTime', { issuer: warning.issuer })));
    if (warning.web && /^https?:\/\//.test(warning.web)) {
      credit.append(document.createTextNode(' '));
      const link = document.createElement('a');
      link.href = warning.web;
      link.rel = 'noopener';
      link.target = '_blank';
      link.textContent = T('warnings.original');
      credit.append(link);
    }
    article.append(credit);
  }
  return article;
}

function formatRange(start, end) {
  const options = { weekday: 'short' };
  const from = start ? EFW_I18N.dateTime(start, options) : '';
  const to = end ? EFW_I18N.dateTime(end, options) : '';
  if (from && to) return `${from} – ${to}`;
  return from || to || '';
}

/* -------------------------------------------------------------------- FSI */

function renderFSI(data) {
  const fsi = data.fsi;
  nowFsi = fsi || null; // what the panel shows when no forecast hour is picked
  nowMeta = {
    time: data.current ? data.current.time_local : null,
    // The headline is scored from the station report -- the same reading
    // "Right now" shows. The report does go missing, and then this number comes
    // from the forecast, so the badge follows the source rather than assuming.
    measured: Boolean(data.current && ['poi', 'metar', 'own'].indexOf(data.current.source) !== -1),
  };
  if (!fsi) {
    text($('fsi-label'), T('band.bad'));
    return;
  }
  renderIndexPanel();
  renderWeights(fsi.subscores);
}

/**
 * The index panel, for exactly one hour.
 *
 * That hour is "now" -- the station's measurement -- unless a bar on the
 * forecast strip has been picked, and then everything in the panel moves to
 * that hour together: the number, the colour, the words, the mascot and the
 * breakdown. The badge in its corner says which of the two it is, in a
 * different shape for each, and "Back to now" returns it.
 *
 * It used to keep the measured score at the top while the breakdown underneath
 * followed the picked forecast hour, so the panel gave two answers at once and
 * nothing said which was which.
 */
function renderIndexPanel() {
  const card = $('fsi-card');
  if (!card) return;

  const entry = shownHour();
  const hour = entry && typeof entry.score === 'number' ? entry : null;
  const source = hour || nowFsi;
  if (!source) return;

  const band = EFW.band(source.score);
  const color = source.color || band.color;

  /* The tint and the ink chosen to read against it are one decision, so they go
     on together, ink first: the worst case is then an untinted panel that is
     still perfectly readable, never a tinted one with the wrong ink. */
  card.style.setProperty('--ink', EFW.contrastText(color));
  card.style.setProperty('--fsi', color);
  card.classList.toggle('is-forecast', Boolean(hour));

  text(dig($('fsi-score'), (el) => el.querySelector('.value')), source.score.toFixed(1));
  renderCardWords(source, hour, band);

  const badge = $('fsi-source');
  if (badge) {
    const measured = !hour && nowMeta.measured;
    const at = hour ? hour.time : nowMeta.time;
    badge.className = `source ${measured ? 'is-measured' : 'is-forecast'}`;
    badge.textContent = at
      ? T(measured ? 'fsi.measuredAt' : 'fsi.forecastFor', {
          time: hour ? EFW_I18N.dateTime(at, { weekday: 'short' }) : EFW_I18N.time(at),
        })
      : '';
    // Only a tag, except for an hour picked on a chart: then the way back.
    const far = Boolean(pickedHour());
    badge.classList.toggle('is-picked', far);
    badge.disabled = !far;
    badge.title = far ? T('fsi.backToNow') : '';
  }
  syncNowSwitch();

  const subscores = hour && hour.subscores ? hour.subscores : nowFsi ? nowFsi.subscores : {};
  const list = $('subscores');
  if (list) renderSubscores(list, subscores);
  renderCosts($('fsi-costs'), subscores, source.score);

  if (mascot) {
    // A warning in force for the hour on show outranks the score: the mascot
    // should not be grinning through a thunderstorm that scores Excellent.
    const from = hour ? EFW.hourStart(hour.time) : Date.now();
    const danger = EFW.hazardDuring(latest && latest.warnings, from, from + 3600 * 1000);
    const mood = danger ? 'danger' : band.key;
    mascot.show(mascotImage(mood), mood);
  }
}

/**
 * The card's words: a headline and one line.
 *
 * Since round 4 (2026-12-13) the server writes them to fit the weather of
 * the hour (`verdict`, app/verdict.py: "Bright and mild", "A great day for
 * the fursuit parade."), for "now" and for every forecast hour, so an
 * excellent hour in fog no longer reads like one in sunshine. The band's
 * name ("Excellent") then stays on the number as its tooltip: the colour
 * says it already. A payload without a verdict gets the band's name and its
 * fixed advice, as before.
 */
function renderCardWords(source, hour, band) {
  const verdict = source.verdict && source.verdict.headline ? source.verdict : null;
  const bandName = source.label || band.label;
  // A forecast hour carries no advice of its own: its band's comes with the
  // scale the API publishes.
  const advice = hour ? band.advice || '' : source.advice;
  text($('fsi-label'), verdict ? verdict.headline : bandName);
  text($('fsi-advice'), verdict ? verdict.line || '' : advice);
  const score = $('fsi-score');
  if (score) score.title = verdict ? bandName : '';
  // Heat, storm or thunder: the line is advice to follow, so it reads stronger.
  const words = document.querySelector('#fsi-card .fsi-text');
  if (words) words.classList.toggle('is-safety', Boolean(verdict && verdict.safety));
}

/**
 * Which parts took points off the hour on show, and how many: the
 * temperature, the rain, the wind, the humidity.
 *
 * The score is the weighted mean of the parts, unless heat or rain is lower
 * on its own: either of those decides an hour by itself (app/fsi.py). So a
 * mean splits its lost points by weight, while a part that decides takes all
 * of them, and says so.
 */
function pointsLost(subscores, score) {
  const keys = Object.keys(subscores || {});
  if (!keys.length || !isNum(score)) return null;
  const weights = (nowFsi && nowFsi.subscores) || {};
  const valueOf = (key) => (subscores[key] && isNum(subscores[key].score) ? subscores[key].score : 10);
  let mean = 0;
  for (const key of keys) mean += ((weights[key] && weights[key].weight) || 0) * valueOf(key);

  let costs;
  // Heat, rain and (with an allergy) pollen hold an hour down on their own.
  const alone = ['thermal_humidity', 'precipitation', 'pollen'].filter((key) => keys.indexOf(key) !== -1 && valueOf(key) < mean - 0.05);
  if (alone.length) {
    const key = alone.sort((a, b) => valueOf(a) - valueOf(b))[0];
    costs = [{ key, lost: 10 - valueOf(key), alone: true }];
  } else {
    costs = keys.map((key) => ({ key, lost: ((weights[key] && weights[key].weight) || 0) * (10 - valueOf(key)) }));
  }
  return costs.filter((cost) => cost.lost >= 0.05).sort((a, b) => b.lost - a.lost);
}

/** A part's name, from the labels the payload publishes once. */
function partName(key) {
  const weights = (nowFsi && nowFsi.subscores) || {};
  return subLabels[key] || (weights[key] && weights[key].label) || key;
}

/* How many causes the list beside the number names; the rest fold into
   "+n more", with their points in its tooltip. */
const COSTS_SHOWN = 3;

/** One cause as the list says it: "Rain −1.6". An allergy names its pollen
    ("birch high −8.0"), as that is what to act on. */
function costWords(cost, subscores) {
  const pollen = subscores && subscores.pollen;
  const name = cost.key === 'pollen' && pollen && pollen.species ? pollenWords(pollen) : partName(cost.key);
  return { name, points: `−${cost.lost.toFixed(1)}` };
}

/**
 * The points the hour on show lost, beside the big number (round 5,
 * 2026-12-13, the owner: "the points lost can go directly next to the
 * index"), in both views: one short line per cause, the largest first, at
 * most three, the rest as "+n more". Nothing at all when none were lost.
 * It follows a picked hour like the number does (renderIndexPanel).
 */
function renderCosts(host, subscores, score) {
  if (!host) return;
  host.innerHTML = '';
  const costs = pointsLost(subscores, score) || [];
  host.hidden = !costs.length;
  if (host.hidden) return;

  for (const cost of costs.slice(0, COSTS_SHOWN)) {
    const words = costWords(cost, subscores);
    const line = make('li', 'cost');
    line.append(make('span', 'cost-name', words.name), make('b', 'cost-points', words.points));
    // A part that decides the hour on its own says so on hover.
    if (cost.alone) line.title = T('fsi.decidesAlone');
    host.append(line);
  }
  const rest = costs.slice(COSTS_SHOWN);
  if (rest.length) {
    host.append(make('li', 'cost cost-more', T('fsi.costsMore', { n: rest.length })));
  }
  host.setAttribute('aria-label', T('fsi.costs'));
  // Every cause on hover, the folded ones too.
  host.title = costs.map((cost) => { const words = costWords(cost, subscores); return `${words.name} ${words.points}`; }).join(', ');
  placeCosts();
}

/**
 * Beside the number, or under it. Beside when the list ends before the
 * mascot's drawing; else under the number, as one line that keeps left of
 * the drawing. Measured rather than guessed: the number's width follows the
 * card's height in the one-screen view, and the mascot's drawing can have
 * any shape. Run again whenever the card's size can have changed.
 */
function placeCosts() {
  const list = $('fsi-costs');
  if (!list || list.hidden) return;
  list.classList.remove('is-under');
  list.style.paddingRight = '';
  const edge = mascotLeftEdge();
  if (edge === null) return;
  if (list.getBoundingClientRect().right + 8 <= edge) return;
  // Under: a line of its own across the row, its end kept clear of the
  // mascot by padding (a narrower list would still fit beside the number).
  list.classList.add('is-under');
  list.style.paddingRight = `${Math.max(0, list.getBoundingClientRect().right - edge + 8)}px`;
}

/** Where the mascot's drawing begins on the left, on screen, or null when
    there is none. Its box is wider than tall and the picture sits at its
    right end (style.css .mascot), as wide as its own shape makes it. */
function mascotLeftEdge() {
  const img = document.querySelector('#fsi-card .mascot img');
  if (!img || !img.offsetParent) return null;
  const box = img.getBoundingClientRect();
  const shape = img.naturalWidth && img.naturalHeight ? img.naturalWidth / img.naturalHeight : 1;
  return box.right - Math.min(box.width, box.height * shape);
}

/**
 * Under the hourly bars: what made each hour's score (2026-11-21). One row
 * per part, heaviest first, its hours in the same columns as the bars above
 * (same flex sizing, style.css .parts-cells), each cell in the colour of that
 * part's own score. The part that cost an hour the most points is ringed,
 * and each row counts the hours it did so.
 */
let partsOpen = false;

function renderParts(host, series, strip) {
  if (!host) return;
  host.innerHTML = '';
  const weights = (nowFsi && nowFsi.subscores) || {};
  const keys = Object.keys(weights).sort((a, b) => (weights[b].weight || 0) - (weights[a].weight || 0));
  host.hidden = !keys.length || !series || !series.length;
  if (host.hidden) return;

  const columns = strip ? strip.querySelectorAll('.hour') : [];
  const worst = series.map((entry) => {
    const costs = entry && isNum(entry.score) ? pointsLost(entry.subscores, entry.score) : null;
    return costs && costs.length ? costs[0] : null;
  });
  // The count is of the hours still to come: the grey ones are context.
  const ahead = (index) => !(columns[index] && columns[index].classList.contains('is-past'));

  // Folded behind a button (2026-11-28, the user): the rows only on request.
  // Open or shut is kept across the five-minute refresh.
  const head = document.createElement('div');
  head.className = 'parts-head';
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'press is-small parts-toggle';
  toggle.setAttribute('aria-expanded', String(partsOpen));
  toggle.setAttribute('aria-controls', 'parts-body');
  toggle.append(document.createTextNode(T('parts.title')));
  const chevron = document.createElement('span');
  chevron.className = 'parts-chev';
  chevron.setAttribute('aria-hidden', 'true');
  toggle.append(chevron);
  const key = document.createElement('span');
  key.className = 'parts-key';
  key.textContent = T('parts.ringed');
  key.hidden = !partsOpen;
  head.append(toggle, key);
  host.append(head);
  const body = document.createElement('div');
  body.className = 'parts-body';
  body.id = 'parts-body';
  body.hidden = !partsOpen;
  host.append(body);
  toggle.addEventListener('click', () => {
    partsOpen = !partsOpen;
    toggle.setAttribute('aria-expanded', String(partsOpen));
    body.hidden = !partsOpen;
    key.hidden = !partsOpen;
  });

  for (const part of keys) {
    const row = document.createElement('div');
    row.className = 'parts-row';
    const label = document.createElement('p');
    label.className = 'parts-name';
    const name = document.createElement('span');
    name.textContent = partName(part);
    const share = document.createElement('small');
    // Pollen has no weight in the mean: it only caps (app/fsi.CAPPING).
    share.textContent = weights[part].weight ? ` ${Math.round(weights[part].weight * 100)} %` : '';
    name.append(share);
    const hours = worst.filter((cost, index) => cost && cost.key === part && ahead(index)).length;
    const count = document.createElement('span');
    count.className = 'parts-count';
    count.textContent = hours ? T('parts.costsMost', { n: hours }) : '';
    label.append(name, count);

    const cells = document.createElement('div');
    cells.className = 'parts-cells';
    series.forEach((entry, index) => {
      const cell = document.createElement('span');
      cell.className = 'cell';
      cell.dataset.time = entry.time;
      const column = columns[index];
      if (column && column.classList.contains('is-past')) cell.classList.add('is-past');
      const sub = entry.subscores && entry.subscores[part];
      if (!isNum(entry.score) || !sub || !isNum(sub.score)) {
        cell.classList.add('is-empty');
      } else {
        cell.style.setProperty('--c', EFW.scoreColor(sub.score));
        const cost = worst[index];
        if (cost && cost.key === part) {
          cell.classList.add('is-worst');
          if (cost.alone) cell.classList.add('is-alone');
        }
        const clock = EFW_I18N.time(entry.time);
        cell.title = `${clock}  ${partName(part)} ${sub.score.toFixed(1)}${sub.reason ? `: ${EFW_I18N.rainText(sub.reason)}` : ''}` +
          (cost && cost.key === part ? `  (−${cost.lost.toFixed(1)}${cost.alone ? `, ${T('fsi.decidesAlone')}` : ''})` : '');
        cell.addEventListener('click', () => pickHour('timeline', entry.time));
      }
      cells.append(cell);
    });
    row.append(label, cells);
    body.append(row);
  }
}

/** The mascot's picture for a band (or "danger"), from config.json via the
    payload. A payload from before "danger" existed falls back to the band. */
function mascotImage(mood) {
  const images = latest && latest.site && latest.site.mascot && latest.site.mascot.images;
  return (images && images[mood]) || '/mascot/placeholder.svg';
}

/**
 * The parts a score is made of, as a row of horizontal bars.
 *
 * The headline score and any hour picked off a chart are broken down the same
 * way, so one function draws both. An hour out of the series carries no names
 * with it -- they are the same four for all 120 of them, so the payload
 * publishes them once -- and `subLabels` puts them back.
 */
function renderSubscores(list, subscores) {
  list.innerHTML = '';
  for (const key of Object.keys(subscores || {})) {
    const entry = subscores[key];
    const item = document.createElement('li');
    if (entry.reason) item.title = EFW_I18N.rainText(entry.reason);

    const name = document.createElement('span');
    name.className = 'name';
    name.textContent = entry.label || subLabels[key] || key;

    const bar = document.createElement('span');
    bar.className = 'bar';
    const fill = document.createElement('span');
    fill.className = 'fill';
    fill.style.width = `${entry.score * 10}%`;
    bar.append(fill);

    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = entry.score.toFixed(1);

    item.append(name, bar, num);
    list.append(item);
  }
}

/** The names of the four parts, which the series no longer repeats per hour.
    An older payload out of the offline cache has them on the current score
    instead, so that is the fallback rather than four untranslated keys. */
function labelsFor(data) {
  if (data.subscore_labels) return data.subscore_labels;
  const subscores = (data.fsi && data.fsi.subscores) || {};
  const labels = {};
  for (const key of Object.keys(subscores)) labels[key] = subscores[key].label;
  return labels;
}

/* ------------------------------------------- how much each part of it counts */

/* Geometry of the ring, in the units of its own 100x100 viewBox. The gap is
   the card showing through between segments: a drawn divider would have to
   pick a colour, and the card's colour changes with the score. */
const PIE = { size: 100, radius: 34, width: 19, gap: 1.6 };
const SVG_NS = 'http://www.w3.org/2000/svg';


function renderWeights(subscores) {
  const figure = $('weights');
  const host = $('weights-pie');
  const legend = $('weights-legend');
  if (!figure || !host || !legend) return; // cached markup from before this existed

  const parts = Object.keys(subscores)
    .map(function (key) {
      return { label: subscores[key].label, weight: subscores[key].weight || 0 };
    })
    .filter(function (part) {
      return part.weight > 0;
    })
    .sort(function (a, b) {
      return b.weight - a.weight;
    });

  const total = parts.reduce(function (sum, part) {
    return sum + part.weight;
  }, 0);

  figure.hidden = parts.length < 2 || total <= 0;
  if (figure.hidden) return;

  const half = PIE.size / 2;
  const circumference = 2 * Math.PI * PIE.radius;

  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${PIE.size} ${PIE.size}`);
  svg.setAttribute('role', 'img');

  const ring = document.createElementNS(SVG_NS, 'g');
  ring.setAttribute('transform', `rotate(-90 ${half} ${half})`);
  svg.append(ring);

  let start = 0; // distance along the ring the next segment begins at
  const spoken = [];
  legend.innerHTML = '';

  for (let index = 0; index < parts.length; index += 1) {
    const share = parts[index].weight / total;
    const arc = share * circumference;
    const drawn = Math.max(arc - PIE.gap, 0.5);
    const step = `s${Math.min(index + 1, 4)}`;

    const segment = document.createElementNS(SVG_NS, 'circle');
    segment.setAttribute('class', `seg ${step}`);
    segment.setAttribute('cx', half);
    segment.setAttribute('cy', half);
    segment.setAttribute('r', PIE.radius);
    segment.setAttribute('stroke-width', PIE.width);
    segment.setAttribute('stroke-dasharray', `${drawn} ${circumference - drawn}`);
    segment.setAttribute('stroke-dashoffset', -(start + PIE.gap / 2));
    ring.append(segment);
    start += arc;

    const percent = `${Math.round(share * 100)} %`;
    spoken.push(`${parts[index].label} ${percent}`);

    const row = document.createElement('li');
    const swatch = document.createElement('span');
    swatch.className = `swatch ${step}`;
    const name = document.createElement('span');
    name.className = 'name';
    name.textContent = parts[index].label;
    const value = document.createElement('span');
    value.className = 'pct';
    value.textContent = percent;
    row.append(swatch, name, value);
    legend.append(row);
  }

  svg.setAttribute('aria-label', T('fsi.weightsAlt', { parts: spoken.join(', ') }));
  host.innerHTML = '';
  host.append(svg);
}

/* Purely cosmetic: one particular score earns a video. */
function renderEasterEgg(egg) {
  const panel = $('egg');
  if (!panel) return;
  const show = egg === 'ravi67';
  panel.hidden = !show;

  const video = $('egg-video');
  if (!video) return;
  if (show && video.paused) video.play().catch(() => {});
  if (!show) video.pause();
}

function renderLegend(host, withTemperature) {
  if (!host) return;
  host.innerHTML = '';
  for (const { color, label } of EFW.bands()) {
    // Chip and word in one box, so a wrapped row never parts the two.
    const item = document.createElement('span');
    item.className = 'item';
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.setProperty('--c', color);
    item.append(chip, document.createTextNode(label));
    host.append(item);
  }
  if (withTemperature) {
    // The line drawn over the bars (chart.js, tempLine).
    const item = document.createElement('span');
    item.className = 'item is-temp';
    const line = document.createElement('span');
    line.className = 'line';
    item.append(line, document.createTextNode(T('chart.temperature')));
    host.append(item);
  }
  // No line about the allergy here (cut 2026-12-13, the owner): the note
  // beside "Simple | Details" and the points lost say it.
  if (host.id === 'legend-strip') host.append(fsiInfo());
}

/* ---------- What the colours mean (2026-12-04) ----------
   An "i" beside the legend: what the index is, what each band says, and the
   way to the whole description. */
let infoOpen = false;

function fsiInfo() {
  const wrap = document.createElement('span');
  wrap.className = 'fsi-info';
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'fsi-info-btn';
  button.textContent = 'i';
  button.setAttribute('aria-label', T('info.button'));
  button.setAttribute('aria-expanded', String(infoOpen));
  button.setAttribute('aria-controls', 'fsi-info-card');
  const card = document.createElement('div');
  card.className = 'fsi-info-card';
  card.id = 'fsi-info-card';
  card.hidden = !infoOpen;
  const add = (tag, content, className) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = content;
    card.append(node);
    return node;
  };
  add('b', T('info.title'));
  add('p', T('info.what'));
  const list = add('ul', '');
  const scale = EFW.bands();
  scale.forEach((band, n) => {
    const row = document.createElement('li');
    const tile = document.createElement('span');
    tile.className = 'fsi-info-band';
    tile.style.setProperty('--c', band.color);
    tile.style.setProperty('--ink', EFW.contrastText(band.color));
    tile.textContent = `${band.min}–${n ? scale[n - 1].min : 10}`;
    const words = document.createElement('span');
    const name = document.createElement('b');
    name.textContent = band.label;
    words.append(name, document.createTextNode(band.advice ? ` ${band.advice}` : ''));
    row.append(tile, words);
    list.append(row);
  });
  add('p', T('info.worst'));
  const more = add('a', T('nav.guide'));
  more.href = '/guide';
  const show = (open) => {
    infoOpen = open;
    card.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
    // Under the legend when there is no room over it.
    card.classList.remove('is-below');
    const bar = document.querySelector('.topbar');
    if (open && card.getBoundingClientRect().top < (bar ? bar.getBoundingClientRect().bottom : 0) + 8) card.classList.add('is-below');
  };
  button.addEventListener('click', () => show(card.hidden));
  wrap.append(button, card);
  wrap.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || card.hidden) return;
    show(false);
    button.focus();
  });
  return wrap;
}

document.addEventListener('click', (event) => {
  if (!infoOpen || !event.target.closest || event.target.closest('.fsi-info')) return;
  infoOpen = false;
  const card = $('fsi-info-card');
  if (card) {
    card.hidden = true;
    card.previousSibling.setAttribute('aria-expanded', 'false');
  }
});

/* ------------------------------------------------------- current + daily */

/* Every explanation panel needs an id of its own for aria-controls, and the
   grids are rebuilt on every refresh, so the counter runs for the session. */
let noteSeq = 0;

function statGrid(host, items) {
  host.innerHTML = '';

  const note = document.createElement('p');
  note.className = 'stat-note';
  note.id = `stat-note-${(noteSeq += 1)}`;
  note.hidden = true;
  let open = null; // the button whose explanation is showing, if any

  for (const raw of items) {
    // [label, value, infoKey], or an object that can also carry a small
    // picture of the number: a meter (0..1), a wind arrow, a line beneath.
    const entry = Array.isArray(raw) ? { key: raw[0], value: raw[1], info: raw[2] } : raw;
    const item = document.createElement('div');
    item.className = entry.className ? `item ${entry.className}` : 'item';
    const k = document.createElement('div');
    k.className = 'k';
    k.textContent = entry.key;
    if (entry.info) k.append(document.createTextNode(' '), infoButton(entry.key, entry.info));
    const v = document.createElement('div');
    v.className = 'v';
    v.textContent = entry.value;
    if (entry.arrow !== undefined && entry.arrow !== null) v.prepend(windArrow(entry.arrow));
    item.append(k, v);
    if (entry.meter !== undefined && entry.meter !== null) {
      const meter = document.createElement('div');
      meter.className = 'meter';
      const fill = document.createElement('i');
      fill.style.width = `${Math.max(0, Math.min(1, entry.meter)) * 100}%`;
      meter.append(fill);
      item.append(meter);
    }
    if (entry.sub) {
      const sub = document.createElement('div');
      sub.className = 'sub';
      sub.textContent = entry.sub;
      item.append(sub);
    }
    host.append(item);
  }

  host.append(note);

  function infoButton(term, infoKey) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'info';
    button.textContent = 'i';
    button.setAttribute('aria-label', T('info.about', { term: term }));
    button.setAttribute('aria-expanded', 'false');
    button.setAttribute('aria-controls', note.id);
    button.addEventListener('click', function () {
      const show = open !== button; // the same (i) again closes it
      if (open) open.setAttribute('aria-expanded', 'false');
      open = show ? button : null;
      button.setAttribute('aria-expanded', show ? 'true' : 'false');
      note.textContent = show ? T(infoKey) : '';
      note.hidden = !show;
    });
    return button;
  }
}

/** A value with its unit beside it in smaller type: "6.2" and "°C". The
    formatters give one string; the number is split off its unit here. */
function quantity(value) {
  const out = document.createDocumentFragment();
  const match = /^([−\-–<]?[\d.,]+)\s*(.*)$/.exec(String(value || ''));
  const num = document.createElement('span');
  num.className = 'num';
  num.textContent = match ? match[1] : String(value || '–');
  out.append(num);
  if (match && match[2]) {
    const unit = document.createElement('span');
    unit.className = 'unit';
    unit.textContent = match[2];
    out.append(unit);
  }
  return out;
}

/* The weather of the hour the card is about, laid out like the info kiosk:
   the sky and the temperature large, then six readings as a label over a
   value. The same six for "now" and for a picked hour, so nothing moves when
   you pick one. When and where they are from is on the card's badge. */
function renderConditions() {
  const data = latest || {};
  const hour = shownHour();
  const current = data.current;
  // Your own sensors speak for now only.
  renderVenueReadings(hour ? null : data.measurements);

  const host = $('now');
  if (!host) return;
  host.innerHTML = '';
  text($('cond-icon'), '');
  text($('cond-text'), '');
  const rain = $('cond-rain');
  if (rain) rain.hidden = true;
  const temp = $('cond-temp');
  if (temp) temp.innerHTML = '';
  const source = hour || current;
  if (!source) return;

  const weather = source.weather || {};
  EFW.paintSky($('cond-icon'), weather.icon || source.icon || '', weather.text || '', EFW.isDark(source));
  text($('cond-text'), weather.text || '');
  if (temp) temp.append(quantity(EFW_I18N.temp(source.temperature)));

  // The chance of rain: the hour's own, or for "now" without a measurement the
  // forecast hour we are in. A measurement has none: it says what fell.
  const measured = !hour && nowMeta.measured;
  let chance = hour ? hour.precipitation_prob : null;
  if (!hour && !measured) {
    const nowHour = EFW.hourStart(Date.now());
    const next = (data.fsi_series || []).find((entry) => EFW.hourStart(entry.time) >= nowHour);
    chance = next ? next.precipitation_prob : null;
  }
  // The simple view's reading: the chance with a drop as its unit.
  if (rain && measured && isNum(source.precipitation)) {
    rain.hidden = false;
    rain.replaceChildren(EFW_I18N.rain(source.precipitation), EFW.drop());
    rain.title = T('now.fell', { mm: EFW_I18N.rain(source.precipitation) });
  } else if (rain && isNum(chance)) {
    rain.hidden = false;
    rain.replaceChildren(`${Math.round(chance)}%`, EFW.drop());
    rain.title = T('now.chance', { p: Math.round(chance) });
  }
  const wetbulb = hour ? hour.wetbulb : nowFsi ? nowFsi.wetbulb : null;
  const dewpoint = hour ? hour.dewpoint : nowFsi ? nowFsi.dewpoint : null;
  const items = [
    [T('now.humidity'), fmt(source.humidity, 0, ' %')],
    // Named for what they are: both read below the air temperature.
    [T('now.wetbulb'), EFW_I18N.temp(wetbulb)],
    [T('now.dewpoint'), EFW_I18N.temp(dewpoint)],
    [T('now.wind'), EFW_I18N.wind(source.wind_speed_kmh), source.wind_direction_name || ''],
    [T('now.gusts'), EFW_I18N.wind(source.wind_gust_kmh)],
    [T('now.rain1h'), EFW_I18N.rain(source.precipitation), '', isNum(chance) ? T('now.chance', { p: Math.round(chance) }) : ' '],
  ];
  for (const [label, value, note, below] of items) {
    const item = document.createElement('div');
    item.className = 'item';
    const term = document.createElement('dt');
    term.textContent = label;
    const detail = document.createElement('dd');
    detail.append(quantity(value));
    if (note) {
      const small = document.createElement('small');
      small.textContent = note;
      detail.append(small);
    }
    if (below) {
      const line = document.createElement('small');
      line.className = 'below';
      line.textContent = below;
      detail.append(line);
    }
    item.append(term, detail);
    host.append(item);
  }
}

const isNum = (value) => typeof value === 'number' && Number.isFinite(value);

/** An arrow the way the wind blows -- DWD gives where it comes from, so it is
    turned round. Drawn, not a glyph: an arrow character rotates off its axis. */
function windArrow(fromDegrees) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'wind-arrow');
  svg.setAttribute('aria-hidden', 'true');
  svg.style.transform = `rotate(${(fromDegrees + 180) % 360}deg)`;
  const path = document.createElementNS(SVG_NS, 'path');
  path.setAttribute('d', 'M12 3 L18 15 L12 12 L6 15 Z');
  svg.append(path);
  return svg;
}

/**
 * Readings from your own sensors at the venue, above the DWD station's.
 *
 * Only fresh ones arrive here (the server drops anything older than
 * measurements.max_age_seconds), and with none the block is not shown at all.
 * They sit beside the station's numbers rather than replacing them: the index
 * is still scored from the station, and the two are allowed to disagree.
 */
function renderVenueReadings(readings) {
  const host = $('venue');
  if (!host) return;
  host.innerHTML = '';
  host.hidden = !(readings && readings.length);
  if (host.hidden) return;

  for (const reading of readings) {
    const row = document.createElement('div');
    row.className = 'venue-reading';

    const where = document.createElement('p');
    where.className = 'venue-where';
    where.textContent = T('venue.measuredAt', {
      place: reading.label || reading.sensor_id,
      time: EFW_I18N.time(reading.time),
    });

    const grid = document.createElement('div');
    grid.className = 'now';
    const items = [[T('now.temperature'), EFW_I18N.temp(reading.temperature_c)]];
    if (reading.humidity_percent !== null && reading.humidity_percent !== undefined) {
      items.push([T('now.humidity'), fmt(reading.humidity_percent, 0, ' %')]);
    }
    if (reading.wind_speed_kmh !== null && reading.wind_speed_kmh !== undefined) {
      items.push([T('now.wind'), EFW_I18N.wind(reading.wind_speed_kmh)]);
    }
    if (reading.pressure_hpa !== null && reading.pressure_hpa !== undefined) {
      items.push([T('now.pressure'), fmt(reading.pressure_hpa, 0, ' hPa')]);
    }
    statGrid(grid, items);
    row.append(where, grid);
    host.append(row);
  }
}

/* ---- conditions behind single bar */


let picked = null; // ISO time of the selected hour
let pickedChart = null; // which chart it was picked in
let charts = []; // {key, strip, detail, series}, rebuilt on every render
let conditionsByTime = new Map(); // ISO time -> the enriched entry from fsi_series
let subLabels = {}; // sub-score key -> its name, published once per payload
let nowFsi = null; // the current score, which the panel shows with nothing picked
let nowMeta = { time: null, measured: false }; // when that score is from, and how
let mascot = null; // the one flying round the index panel, once attached

const hourEntry = (entry) => ({ ...entry, ...(conditionsByTime.get(entry.time) || {}) });

/** Whether the one "now" card is on the page: while the event is on, or a
    preview stands in for it. Without it (days ahead of an event), an open
    day's chart shows a picked hour itself, under its bars. */
function cardShown() {
  const card = $('fsi-card');
  return Boolean(card && !card.hidden);
}

/** The picked hour with everything known about it, from whichever chart. */
function pickedHour() {
  if (!picked) return null;
  const chart = charts.find((item) => item.key === pickedChart);
  const entry = chart && chart.series.find((item) => item.time === picked);
  return entry ? hourEntry(entry) : null;
}

/* ---------- "Right now": measured or forecast (2026-12-04, the user) ----------
   A station says what is and what fell; a forecast says what is likely. They
   were mixed (a "measured" hour with a chance of rain). */
let nowView = 'forecast'; // the simple view has only this; the detailed one can switch

/** The forecast hour the card is about, or null for what was measured: a hour
    picked on a chart, else this hour's forecast if that is what is asked for. */
function shownHour() {
  if (!cardShown()) return null;
  const hour = pickedHour();
  if (hour || (!easyView && nowView !== 'forecast')) return hour;
  const at = EFW.hourStart(Date.now());
  const entry = ((latest && latest.fsi_series) || []).find((item) => EFW.hourStart(item.time) === at && isNum(item.score));
  return entry ? hourEntry(entry) : null;
}

function initNowSwitch() {
  const badge = $('fsi-source');
  if (badge) {
    badge.addEventListener('click', clearPick);
  }
  for (const button of document.querySelectorAll('#now-switch [data-now]')) {
    button.addEventListener('click', () => {
      nowView = button.dataset.now;
      clearPick(); // an hour picked on a chart gives way to now
    });
  }
}

function syncNowSwitch() {
  const hour = pickedHour();
  const on = nowMeta.measured ? nowView : 'forecast';
  for (const button of document.querySelectorAll('#now-switch [data-now]')) {
    const active = !hour && button.dataset.now === on;
    button.classList.toggle('active', active);
    button.setAttribute('aria-checked', String(active));
    if (button.dataset.now === 'measured') {
      button.disabled = !nowMeta.measured;
      button.title = nowMeta.measured ? '' : T('now.noStation');
    }
  }
}

/** Two columns: the card's column stays in view while the days scroll by.
    If it is taller than the window it sticks by its foot instead, so the
    readings stay in view and only the top of the card slides under the bar.
    Measured again whenever the card changes height. */
function fitSideColumn() {
  const side = document.querySelector('.ev-col-side');
  if (!side) return;
  const bar = document.querySelector('.topbar');
  const below = (bar ? bar.offsetHeight : 0) + 16;
  side.style.top = `${Math.min(below, window.innerHeight - side.offsetHeight - 16)}px`;
}

/* One screen (clean round 2026-12-13, round 2): on a wide screen the simple
   view fills the window exactly (easy.css, "One screen"). Its cards take the
   height left under the name and the controls, and what is above them (a
   cover photo, a warning, a name on two lines) moves where they start, so
   that is measured here rather than guessed in CSS. */
function fitToScreen() {
  const cols = document.querySelector('.ev-cols');
  if (!cols || !cols.offsetParent) return; // not on show: nothing to fit
  const top = cols.getBoundingClientRect().top + window.scrollY;
  document.body.style.setProperty('--ev-fit-top', `${Math.round(top)}px`);
  placeCosts(); // the card's new size moves the number and the mascot
}

/** Once per frame at most: resizing a window fires many events. */
let fitQueued = false;
function queueFit() {
  if (fitQueued) return;
  fitQueued = true;
  requestAnimationFrame(() => {
    fitQueued = false;
    fitToScreen();
  });
}

/** On one column the card can be far above the chart a bar was picked in:
    bring it into view, unless a good part of it is there already. */
function revealCard() {
  const card = $('fsi-card');
  if (!card || card.hidden) return;
  const bar = document.querySelector('.topbar');
  const top = bar ? bar.getBoundingClientRect().bottom : 0;
  const rect = card.getBoundingClientRect();
  const visible = Math.min(rect.bottom, window.innerHeight) - Math.max(rect.top, top);
  if (visible > Math.min(220, rect.height * 0.5)) return;
  const still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  card.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' });
}

function registerChart(key, strip, detail, series) {
  charts.push({ key, strip, detail, series });
  return {
    markNow: true,
    selected: pickedChart === key ? picked : null,
    onSelect: (entry) => pickHour(key, entry.time),
  };
}

function pickHour(key, time) {
  const same = pickedChart === key && picked === time; // clicking it again closes it
  picked = same ? null : time;
  pickedChart = same ? null : key;
  applySelection();
  // The meteogram reads the hour out itself; the card is right under it.
  if (picked && key !== 'meteogram') revealCard();
}

function clearPick() {
  picked = null;
  pickedChart = null;
  applySelection();
}

function applySelection() {
  const stillThere = charts.some(
    (chart) => chart.key === pickedChart && chart.series.some((e) => e.time === picked)
  );
  if (!stillThere) clearPickState(); // the hour dropped off the chart under it

  // One place for a picked hour: the card, whenever it is on the page. Only
  // without it does an open day show the hour under its own bars.
  const inCard = cardShown();
  for (const { key, strip, detail, series } of charts) {
    if (!strip) continue; // degrade to one dead chart, never a dead page
    const time = key === pickedChart ? picked : null;
    for (const column of strip.querySelectorAll('.hour')) {
      column.classList.toggle('is-selected', Boolean(time) && column.dataset.time === time);
    }
    if (key === 'timeline') {
      for (const cell of document.querySelectorAll('#parts-grid .cell')) {
        cell.classList.toggle('is-selected', Boolean(time) && cell.dataset.time === time);
      }
    }
    if (!detail) continue;

    const entry = time && !inCard ? series.find((item) => item.time === time) : null;
    if (entry) {
      renderHourDetail(detail, hourEntry(entry), true);
    } else {
      detail.innerHTML = '';
      detail.hidden = true;
    }
  }

  renderIndexPanel();
  renderConditions();
  if (window.FW_LOOK) FW_LOOK.sync();
  fitSideColumn();
}

function clearPickState() {
  picked = null;
  pickedChart = null;
}

function renderHourDetail(host, entry, breakdown) {
  host.innerHTML = '';

  const color = entry.color || EFW.scoreColor(entry.score);
  host.style.setProperty('--c', color);
  host.style.setProperty('--c-ink', EFW.contrastText(color));

  const head = document.createElement('div');
  head.className = 'head';

  const when = document.createElement('span');
  when.className = 'when';
  when.textContent = EFW_I18N.dateTime(entry.time, { weekday: 'short' });
  head.append(when);

  if (entry.weather && entry.weather.icon) {
    const icon = document.createElement('span');
    icon.className = 'icon';
    icon.textContent = entry.weather.icon;
    head.append(icon);
  }

  const conditions = document.createElement('span');
  conditions.className = 'cond';
  conditions.textContent = (entry.weather && entry.weather.text) || '';
  head.append(conditions);

  // Number and band as two pieces in one pill rather than "7.8 · Good".
  const score = document.createElement('span');
  score.className = 'score';
  const value = document.createElement('b');
  value.textContent = entry.score.toFixed(1);
  score.append(value, document.createTextNode(entry.label || EFW.scoreLabel(entry.score)));
  head.append(score);

  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'close';
  close.textContent = '×';
  close.setAttribute('aria-label', T('hour.close'));
  close.addEventListener('click', clearPick);
  head.append(close);

  const grid = document.createElement('div');
  grid.className = 'now';
  statGrid(grid, [
    [T('now.temperature'), EFW_I18N.temp(entry.temperature)],
    [T('now.wetbulb'), EFW_I18N.temp(entry.wetbulb), 'info.wetbulb'],
    [T('now.dewpoint'), EFW_I18N.temp(entry.dewpoint), 'info.dewpoint'],
    [T('now.humidity'), fmt(entry.humidity, 0, ' %')],
    [
      T('now.wind'),
      `${EFW_I18N.wind(entry.wind_speed_kmh)}${entry.wind_direction_name ? ` ${entry.wind_direction_name}` : ''}`,
    ],
    [T('now.gusts'), EFW_I18N.wind(entry.wind_gust_kmh)],
    [T('hour.rain'), EFW_I18N.rain(entry.precipitation)],
    [T('hour.rainChance'), fmt(entry.precipitation_prob, 0, ' %')],
  ]);

  host.append(head, grid);

  // Where the hour's score came from, on the same bars the index card uses.
  // Only where the card's own set is out of sight -- in the card itself those
  // bars are a few lines below, and drawing a second copy here would ask the
  // reader which of two identical rows is the one they picked.
  const subscores = entry.subscores;
  if (breakdown && subscores && Object.keys(subscores).length) {
    const heading = document.createElement('p');
    heading.className = 'subscores-head';
    const word = document.createElement('span');
    word.textContent = T('fsi.scoreHeader');
    heading.append(word);

    const list = document.createElement('ul');
    list.className = 'subscores';
    renderSubscores(list, subscores);
    host.append(heading, list);
  }

  // Say so plainly, rather than letting a forecast for 09:00 read as advice.
  if (EFW.hourStart(entry.time) + 3600 * 1000 <= Date.now()) {
    const note = document.createElement('p');
    note.className = 'past-note';
    note.textContent = T('hour.past');
    host.append(note);
  }

  host.hidden = false;
}

/**
 * Every hour of one local day, in order, with the forecast dropped into place.
 *
 * The hours the forecast does not reach -- this morning, before the run that is
 * current began -- become empty slots rather than being left out. A day that
 * only half exists would otherwise draw half as many bars, twice as wide, and
 * the day cards could no longer be read against each other at a glance.
 *
 * Stepped by the hour in real time, so the 23- and 25-hour days either side of
 * a clock change come out the length they actually are.
 */
function fullDay(day) {
  const known = new Map(day.series.map((entry) => [EFW.hourStart(entry.time), entry]));
  // Midnight on the place's clock, not the reader's (EFW_I18N.setZone).
  const slots = [];

  for (let at = EFW_I18N.dayBegins(day.date); EFW_I18N.localDate(at) === day.date; at += 3600 * 1000) {
    const entry = known.get(at);
    slots.push(entry || { time: new Date(at).toISOString(), score: null });
  }
  return slots.concat(pastMidnight(day));
}

/**
 * An event that runs on past midnight (a dance night 20:00-02:00,
 * 2026-12-21): its day goes on to the event day's end, with the hours of the
 * next calendar day. The server sends that day as a day of its own marked
 * `continues` (conDaily leaves it out of the list); without one, the last
 * day goes on to the event's end from the hourly forecast. Every other day
 * stays its 24 hours.
 */
function pastMidnight(day) {
  if (!latest) return [];
  const role = eventDays(latest).get(day.date);
  const more = (latest.daily || []).find((other) => other.continues === day.date);
  const own = conDaily(latest);
  const last = own.length && own[own.length - 1].date === day.date;
  if (!more && !last) return [];
  const end = (role && role.to) || dig(latest, 'event', 'preview', 'end') || dig(latest, 'event', 'end');
  if (!end) return [];
  const until = new Date(end).getTime();
  const midnight = EFW_I18N.dayBegins(day.date) + 24 * 3600 * 1000;
  if (!(until > midnight && until <= midnight + 12 * 3600 * 1000)) return []; // ends that night, not days later
  const source = ((more && more.series) || []).concat(latest.fsi_series || []);
  const extra = [];
  for (let at = midnight; at < until; at += 3600 * 1000) {
    if (EFW_I18N.localDate(at) === day.date) continue; // the 25-hour day of a clock change
    const entry = source.find((item) => EFW.hourStart(item.time) === at);
    extra.push(entry || { time: new Date(at).toISOString(), score: null });
  }
  return extra;
}

/** The days to list: a day that only continues the one before past
    midnight (`continues`, the server's) is drawn as part of that one. */
function conDaily(data) {
  return ((data && data.daily) || []).filter((day) => !day.continues);
}

/** "07:00–13:00", on the reader's chosen clock. */
const span = (window) => `${EFW_I18N.time(window.start)}–${EFW_I18N.time(window.end)}`;

/** A list of stretches, "07:00–13:00, 17:00–19:00", each in bold. */
const spans = (windows) => windows.map((window) => `<strong>${span(window)}</strong>`).join(', ');

/**
 * The line under a day's chart: when the day is good for suiting and when to
 * avoid it, by the band the hours are in.
 *
 * It used to name the day's best and worst stretch, which were relative to the
 * day: a day that never got past Fair still had a "best" stretch, and a perfect
 * one still had a "worst". Fair hours are now neither, and a day without good
 * hours says so.
 */
function dayHilo(day) {
  if (day.hour_count < 3) return `<span>${T('days.partial', { n: day.hour_count })}</span>`;

  const parts = [];
  const good = day.fsi_good_windows;
  const avoid = day.fsi_avoid_windows || [];
  if (good) {
    if (day.fsi_good_all_day) parts.push(`<span class="good"><strong>${T('days.goodAllDay')}</strong></span>`);
    else if (good.length) parts.push(`<span class="good">${T('days.good')} ${spans(good)}</span>`);
    else parts.push(`<span class="none">${T('days.noGood')}</span>`);
  }
  if (avoid.length) parts.push(`<span class="avoid">${T('days.avoid')} ${spans(avoid)}</span>`);

  return parts.join('');
}

/* Which days have their hourly chart open. Kept across the five-minute refresh
   and a language switch, both of which redraw the list. */
const openDays = new Set();

/** The temperature span every row is drawn against, padded to whole degrees. */
function tempScale(days) {
  const values = [];
  for (const day of days) {
    if (isNum(day.temp_min)) values.push(day.temp_min);
    if (isNum(day.temp_max)) values.push(day.temp_max);
  }
  if (!values.length) return null;
  const lo = Math.floor(Math.min.apply(null, values));
  const hi = Math.ceil(Math.max.apply(null, values));
  return { lo, hi: hi > lo ? hi : lo + 1 };
}

/** Low and high as a bar on the shared scale, coloured by the temperatures. */
function tempRange(day, scale) {
  const wrap = document.createElement('span');
  wrap.className = 'temp-range';
  const low = document.createElement('span');
  low.className = 'lo';
  low.textContent = EFW_I18N.tempShort(day.temp_min);
  const high = document.createElement('span');
  high.className = 'hi';
  high.textContent = EFW_I18N.tempShort(day.temp_max);
  const track = document.createElement('span');
  track.className = 'track';
  if (scale && isNum(day.temp_min) && isNum(day.temp_max)) {
    const at = (value) => ((value - scale.lo) / (scale.hi - scale.lo)) * 100;
    const fill = document.createElement('i');
    fill.style.left = `${at(day.temp_min)}%`;
    fill.style.width = `${Math.max(4, at(day.temp_max) - at(day.temp_min))}%`;
    // Plain ink, no colour (2026-12-21): a green-to-teal bar read as the index.
    track.append(fill);
  }
  wrap.append(low, track, high);
  return wrap;
}

/** The day's name, long and short: "Wednesday" on a wide row, "Wed" on a phone. */
function dayName(day, locale) {
  const today = EFW_I18N.localDate(new Date());
  const tomorrow = EFW_I18N.localDate(new Date(Date.now() + 24 * 3600 * 1000));
  if (day.date === today) return { long: T('days.today'), short: T('days.today') };
  if (day.date === tomorrow) return { long: T('days.tomorrow'), short: T('days.tomorrow') };
  const date = EFW_I18N.dayStart(day.date);
  return {
    long: date.toLocaleDateString(locale, { weekday: 'long' }),
    short: date.toLocaleDateString(locale, { weekday: 'short' }),
  };
}

/* ---------- Which hours the hourly card shows (2026-11-30) ---------- */

/** Before the event: its first FIRST_HOURS hours, from the hour it starts,
    an empty slot for any hour the forecast does not reach. Null once it has
    started (or on a page without an event): then the next 24 hours. */
function firstHours(data) {
  const event = data.event || {};
  if (!event.slug || !event.start) return null;
  const start = EFW.hourStart(event.start);
  if (!Number.isFinite(start) || start <= Date.now()) return null;
  const known = new Map((data.fsi_series || []).map((entry) => [EFW.hourStart(entry.time), entry]));
  const slots = [];
  for (let i = 0; i < FIRST_HOURS; i += 1) {
    const at = start + i * 3600 * 1000;
    slots.push(known.get(at) || { time: new Date(at).toISOString(), score: null });
  }
  return slots;
}

/** The card's heading, its chart's name and the phone's jump button follow
    which hours are on show. */
function renderHoursHeading(data, first) {
  const event = data.event || {};
  const heading = easyView ? T('easy.hours') : first
    ? T('fsi.firstHoursHeading', { n: FIRST_HOURS, event: event.short_name || event.name || '' })
    : T('fsi.forecastHeading');
  text($('forecast-heading'), heading);
  for (const id of ['timeline', 'easy-hours']) {
    const host = $(id);
    if (host) host.setAttribute('aria-label', heading);
  }
  text($('jump-hours'), easyView ? T('easy.hours') : first ? T('ev.jumpFirst', { n: FIRST_HOURS }) : T('ev.jumpNext'));
}

/* ---------- The simple view (2026-11-30, the user) ---------- */

/* Only the index: the hours in one row to slide and a row per day, each with
   its score. What everybody sees first (2026-12-04); "Detailed" is remembered
   in this browser, under a new key so the old default does not count as a choice. */
const VIEW_KEY = 'efw.view2';
const EASY_RAIN_FROM = 10; // a chance of rain below this many percent is not worth a line
let easyView = true;
try { easyView = localStorage.getItem(VIEW_KEY) !== 'full'; } catch (e) { /* private mode */ }

function initViewSwitch() {
  const group = $('view-switch');
  if (!group) return;
  for (const button of group.querySelectorAll('[data-view]')) {
    button.addEventListener('click', () => {
      const easy = button.dataset.view === 'easy';
      if (easy === easyView) return;
      easyView = easy;
      try { localStorage.setItem(VIEW_KEY, easy ? 'easy' : 'full'); } catch (e) { /* private mode */ }
      syncViewSwitch();
      if (latest) render(latest);
    });
  }
  syncViewSwitch();
}

function syncViewSwitch() {
  const page = document.querySelector('.page[data-page="home"]');
  if (page) page.classList.toggle('is-easy', easyView);
  document.body.classList.toggle('view-easy', easyView);
  placeSourceBadge();
  for (const button of document.querySelectorAll('#view-switch [data-view]')) {
    const on = (button.dataset.view === 'easy') === easyView;
    button.classList.toggle('active', on);
    button.setAttribute('aria-checked', String(on));
  }
}

/** A score on its band's colour, with the ink chosen to read on it. */
function scoreTile(score, color) {
  const tile = document.createElement('b');
  tile.className = 'easy-score';
  if (isNum(score)) {
    const fill = color || EFW.band(score).color;
    tile.style.setProperty('--c', fill);
    tile.style.setProperty('--ink', EFW.contrastText(fill));
    tile.textContent = score.toFixed(1);
  } else {
    tile.classList.add('is-empty');
    tile.textContent = '–';
  }
  return tile;
}

/** The hours in one row to slide left and right, to the event's end
    (2026-12-04, the user): the time, the sky, the temperature, the chance of
    rain when there is one, the score. An hour clicked shows in the index
    card, like a bar does. */
function renderEasyHours(host, series, chart) {
  const before = host.querySelector('.hours-row');
  const keep = before ? before.scrollLeft : 0; // the five-minute refresh stays put
  host.innerHTML = '';
  if (!series.length) {
    const none = document.createElement('p');
    none.className = 'empty';
    none.textContent = T('days.noData');
    host.append(none);
    return;
  }
  const row = document.createElement('div');
  row.className = 'hours-row';
  let lastDate = null;
  for (const entry of series) {
    const has = isNum(entry.score);
    const tile = document.createElement(has ? 'button' : 'div');
    tile.className = `hour easy-hour${has ? '' : ' is-empty'}`;
    tile.dataset.time = entry.time;
    const part = (className, content) => {
      const span = document.createElement('span');
      span.className = className;
      span.textContent = content;
      tile.append(span);
      return span;
    };
    // Each day's name stands over its first hour.
    const date = EFW_I18N.localDate(new Date(entry.time));
    const fresh = date !== lastDate;
    if (fresh && lastDate !== null) tile.classList.add('is-new-day');
    lastDate = date;
    part('easy-newday', fresh ? EFW_I18N.dayStart(date).toLocaleDateString(EFW_I18N.locale(), { weekday: 'short' }) : '');
    part('easy-when', EFW_I18N.time(entry.time));
    EFW.paintSky(part('easy-sky', ''), EFW.daySky(entry), '', EFW.isDark(entry)).setAttribute('aria-hidden', 'true');
    part('easy-temp', isNum(entry.temperature) ? EFW_I18N.tempShort(entry.temperature) : '');
    const p = entry.precipitation_prob;
    rainChip(part('rain-chip', ''), isNum(p) && p >= EASY_RAIN_FROM ? p : null);
    tile.append(scoreTile(entry.score, entry.color));
    if (has) {
      const label = entry.label || EFW.band(entry.score).label;
      tile.type = 'button';
      tile.title = label;
      const spoken = [T('easy.scoreAria', {
        when: EFW_I18N.dateTime(entry.time, { weekday: 'short' }), label, score: entry.score.toFixed(1),
      })];
      if (isNum(entry.temperature)) spoken.push(EFW_I18N.temp(entry.temperature, 0));
      if (isNum(p)) spoken.push(`${T('hour.rainChance')} ${Math.round(p)}%`);
      tile.setAttribute('aria-label', spoken.join(', '));
      if (chart.selected === entry.time) tile.classList.add('is-selected');
      tile.addEventListener('click', () => chart.onSelect(entry));
    }
    row.append(tile);
  }

  host.append(row, slideBar(row));
  row.scrollLeft = keep;
}

/** A thin bar under a row that slides: how much of it shows, and where. It can
    be pulled, and with a mouse so can the row itself. */
function slideBar(row) {
  const bar = document.createElement('div');
  bar.className = 'slide-bar';
  bar.setAttribute('aria-hidden', 'true');
  const thumb = document.createElement('i');
  bar.append(thumb);
  const sync = () => {
    const all = row.scrollWidth;
    const shown = row.clientWidth;
    bar.classList.toggle('is-whole', all - shown < 4);
    if (!all) return;
    thumb.style.width = `${(shown / all) * 100}%`;
    thumb.style.left = `${(row.scrollLeft / all) * 100}%`;
  };
  row.addEventListener('scroll', sync, { passive: true });
  // Drawn while another tab was open it measured nothing: again once it shows.
  if (window.ResizeObserver) new ResizeObserver(sync).observe(row);
  requestAnimationFrame(sync);

  /* Pulling: by the bar, as far as the bar goes; by the row, along with it. */
  const pull = (node, factor, mouseOnly) => {
    node.addEventListener('pointerdown', (event) => {
      if (event.button !== 0 || (mouseOnly && event.pointerType !== 'mouse')) return;
      const from = event.clientX;
      const left = row.scrollLeft;
      let moved = false;
      const move = (e) => {
        if (!moved && Math.abs(e.clientX - from) < 5) return;
        moved = true;
        row.classList.add('is-pulled');
        row.scrollLeft = left + (e.clientX - from) * factor();
      };
      const up = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', up);
        // The click that ends a pull must not pick the hour under it.
        if (moved) setTimeout(() => row.classList.remove('is-pulled'), 0);
      };
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', up);
    });
  };
  pull(thumb, () => row.scrollWidth / Math.max(1, bar.clientWidth), false);
  pull(row, () => -1, true);
  row.addEventListener('click', (event) => {
    if (!row.classList.contains('is-pulled')) return;
    event.preventDefault();
    event.stopPropagation();
  }, true);
  bar.addEventListener('click', (event) => {
    if (event.target === thumb) return;
    const box = bar.getBoundingClientRect();
    row.scrollLeft = ((event.clientX - box.left) / box.width) * row.scrollWidth - row.clientWidth / 2;
  });
  return bar;
}

/** The day's name, its date and which day of the event it is. */
function dayWhen(day, roles, locale) {
  const when = document.createElement('span');
  when.className = 'when';
  const names = dayName(day, locale);
  const name = document.createElement('span');
  name.className = 'name';
  const longName = document.createElement('span');
  longName.className = 'long';
  longName.textContent = names.long;
  const shortName = document.createElement('span');
  shortName.className = 'short';
  shortName.setAttribute('aria-hidden', 'true');
  shortName.textContent = names.short;
  name.append(longName, shortName);
  const small = document.createElement('span');
  small.className = 'date';
  small.textContent = EFW_I18N.dayStart(day.date).toLocaleDateString(locale, { day: 'numeric', month: 'short' });
  const role = roles && roles.get(day.date);
  if (role) {
    const roleText = document.createElement('span');
    roleText.className = 'role';
    roleText.textContent = roleLabel(role);
    small.append(roleText);
  }
  when.append(name, small);
  return { when, names, role };
}

/** A chance of rain, the bluer the likelier. Keeps its room when there is none. */
function rainChip(host, p) {
  const known = isNum(p);
  host.textContent = known ? `${Math.round(p)}%` : '';
  if (known) {
    host.append(EFW.drop());
  }
  host.classList.toggle('is-none', !known);
  const tint = known ? EFW.rainColor(p) : '';
  if (tint) host.style.setProperty('--r', tint);
  host.classList.toggle('is-wet', known && p >= 45); // light enough a blue for dark ink
  if (known) host.title = T('now.chance', { p: Math.round(p) });
  return host;
}

/* Parts of a day, by the place's clock. */
const DAY_PARTS = [['morning', 6, 12], ['afternoon', 12, 18], ['evening', 18, 24]];
const WET_SKY = /[\u{1F326}\u{1F327}\u{1F328}\u{1F9CA}\u2744\u26C8]/u;

/** The sky that stands for some hours: what there is most of, except that rain
    or snow in a third of them is what people want to know. */
function skyFor(hours) {
  const icons = hours.map((entry) => entry.icon).filter(Boolean);
  const wet = icons.filter((icon) => WET_SKY.test(icon));
  const among = wet.length && wet.length >= icons.length / 3 ? wet : icons;
  const count = {};
  let best = '';
  for (const icon of among) {
    count[icon] = (count[icon] || 0) + 1;
    if (!best || count[icon] > count[best]) best = icon;
  }
  return best;
}

/** A new element with a class and, when given, its text. */
function make(tag, className, content) {
  const node = document.createElement(tag);
  node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

/**
 * A part of a day summed up: its index (the mean of its hours), the band's
 * colour, its warmest hour and its words.
 *
 * The server sends this as the day's `day_parts` (app/verdict.py), made from
 * the same hours as the score. A payload from before that field gets the
 * index and the temperature from the hours themselves, so the tile still
 * says them (just without words).
 */
function partSummary(day, key, hours) {
  const own = (day.day_parts || []).find((part) => part.key === key);
  if (own) return { score: own.score, color: own.color, temp: own.temp_max, verdict: own.verdict || null, dark: typeof own.dark === 'boolean' ? own.dark : null };
  const scored = hours.map(hourEntry).filter((entry) => isNum(entry.score));
  const temps = scored.map((entry) => entry.temperature).filter(isNum);
  const mean = scored.reduce((sum, entry) => sum + entry.score, 0) / scored.length;
  return {
    score: scored.length ? Math.round(mean * 10) / 10 : null,
    color: null, // scoreTile takes the band's colour
    temp: temps.length ? Math.max(...temps) : null,
    verdict: null,
  };
}

/**
 * One part of a day (round 4, the owner: "morning, afternoon, evening, each
 * with its temperature and its FSI"): the sky, and beside it the
 * temperature over the index on its band's colour; under them its name and
 * its highest chance of rain. The warmest hour stands for the part, as that
 * is the one to plan a suit for. Its words, when the server has them, are
 * the tooltip.
 */
function easyPart(day, key, hours) {
  const sky = skyFor(hours);
  const summary = partSummary(day, key, hours);
  const part = make('span', `easy-part${sky ? '' : ' is-empty'}`);

  const facts = make('span', 'easy-part-facts');
  facts.append(
    make('b', 'easy-part-temp', isNum(summary.temp) ? EFW_I18N.tempShort(summary.temp) : ''),
    scoreTile(summary.score, summary.color)
  );
  // The name and the rain share one line under them: a short tile has no
  // room for a line each.
  const foot = make('span', 'easy-part-foot');
  const rain = Math.max(...hours.map((entry) => hourEntry(entry).precipitation_prob).filter(isNum));
  foot.append(make('small', 'easy-part-name', T(`easy.${key}`)), rainChip(make('span', 'rain-chip'), rain));
  part.append(EFW.paintSky(make('span', 'easy-part-sky'), sky || '–', '', summary.dark === undefined ? null : summary.dark), facts, foot);

  const verdict = summary.verdict;
  if (verdict && verdict.headline) part.title = [verdict.headline, verdict.line].filter(Boolean).join('. ');
  const last = hours[hours.length - 1];
  part.classList.toggle('is-over', Boolean(last) && EFW.hourStart(last.time) + 3600 * 1000 <= Date.now());
  return part;
}

/** A row per day (2026-12-04): its morning, afternoon and evening (easyPart),
    the high and the low, and its hours as the index bar.
    Nothing to open. */
function renderEasyDays(days, roles) {
  const host = $('days');
  host.innerHTML = '';
  const locale = EFW_I18N.locale();
  for (const day of days) {
    const row = make('article', 'day easy-day');
    const { when, names, role } = dayWhen(day, roles, locale);
    if (role) row.classList.add(`role-${role.role}`);
    const slots = fullDay(day);

    const parts = make('span', 'easy-parts');
    for (const [key, from, to] of DAY_PARTS) {
      const hours = slots.filter((entry) => {
        const hour = EFW_I18N.hourOf(new Date(entry.time));
        return hour >= from && hour < to;
      });
      parts.append(easyPart(day, key, hours));
    }

    const temps = make('span', 'easy-temps');
    temps.append(make('b', 'hi', EFW_I18N.tempShort(day.temp_max)), make('span', 'lo', EFW_I18N.tempShort(day.temp_min)));

    const bar = make('span', 'day-pill');
    EFW.renderPill(bar, slots, { markNow: true, label: T('days.pillLabel', { day: names.long }) });

    row.append(when, parts, temps, bar);
    host.append(row);
  }
}

function renderDays(days, roles) {
  const host = $('days');
  host.innerHTML = '';
  const locale = EFW_I18N.locale();
  const scale = tempScale(days);
  const known = new Set(days.map((day) => day.date));
  for (const date of Array.from(openDays)) if (!known.has(date)) openDays.delete(date);

  days.forEach((day, index) => {
    const row = document.createElement('article');
    row.className = 'day';
    const date = EFW_I18N.dayStart(day.date);
    const panelId = `day-panel-${index}`;
    const open = openDays.has(day.date);
    row.classList.toggle('is-open', open);
    const slots = fullDay(day);

    // The whole row is the button that opens the day: a big target on a phone.
    const head = document.createElement('button');
    head.type = 'button';
    head.className = 'day-row';
    head.setAttribute('aria-expanded', String(open));
    head.setAttribute('aria-controls', panelId);

    const when = document.createElement('span');
    when.className = 'when';
    const names = dayName(day, locale);
    const name = document.createElement('span');
    name.className = 'name';
    const longName = document.createElement('span');
    longName.className = 'long';
    longName.textContent = names.long;
    const shortName = document.createElement('span');
    shortName.className = 'short';
    shortName.setAttribute('aria-hidden', 'true');
    shortName.textContent = names.short;
    name.append(longName, shortName);
    const small = document.createElement('span');
    small.className = 'date';
    small.textContent = date.toLocaleDateString(locale, { day: 'numeric', month: 'short' });
    // On an event page: which day of the event this is.
    const role = roles && roles.get(day.date);
    if (role) {
      const roleText = document.createElement('span');
      roleText.className = 'role';
      roleText.textContent = roleLabel(role);
      small.append(roleText);
      row.classList.add(`role-${role.role}`);
    }
    when.append(name, small);
    // With an allergy: the day's worst chosen pollen, when there is any.
    if (day.pollen && day.pollen.level && day.pollen.level !== 'none') {
      const mark = document.createElement('span');
      mark.className = `pollen-mark is-${day.pollen.level}`;
      mark.textContent = pollenWords(day.pollen);
      mark.title = T('allergy.day', { what: pollenWords(day.pollen) });
      when.append(mark);
    }

    const sky = document.createElement('span');
    sky.className = 'sky';
    EFW.paintSky(sky, day.weather && day.weather.icon, (day.weather && day.weather.text) || '');

    const pill = document.createElement('span');
    pill.className = 'day-pill';
    EFW.renderPill(pill, slots, {
      markNow: true,
      label: T('days.pillLabel', { day: names.long }),
    });

    const rain = document.createElement('span');
    rain.className = 'rain';
    rain.append(fmt(day.precipitation_prob, 0, '%'), EFW.drop());
    const rainTint = EFW.rainColor(day.precipitation_prob);
    if (rainTint) rain.style.setProperty('--r', rainTint);
    // Past about half strength the blue is light enough to need dark ink.
    if (isNum(day.precipitation_prob) && day.precipitation_prob >= 45) rain.classList.add('is-wet');

    // No average chip (2026-11-20): the bar already says the day hour by hour.
    const chevron = document.createElement('span');
    chevron.className = 'chevron';
    chevron.setAttribute('aria-hidden', 'true');

    head.append(when, sky, pill, rain, tempRange(day, scale), chevron);

    const panel = document.createElement('div');
    panel.className = 'day-panel';
    panel.id = panelId;
    panel.hidden = !open;

    head.addEventListener('click', () => {
      if (openDays.has(day.date)) openDays.delete(day.date);
      else openDays.add(day.date);
      redrawDays();
    });

    row.append(head, panel);
    host.append(row);
    if (open) renderDayPanel(panel, day, slots, date, locale);
  });
}

/** Only the day list, after one was opened or closed. Redrawn rather than
    toggled: the hourly chart measures itself as it draws, and a hidden one
    measures nothing. The rest of the page -- an open warning list, a picked
    hour on the strip above -- stays exactly as it was. */
function redrawDays() {
  if (!latest || easyView) return;
  charts = charts.filter((chart) => chart.key === 'timeline' || chart.key === 'meteogram');
  renderDays(conDaily(latest), eventDays(latest));
  applySelection();
}

/** An open day: what the sky does, its hours as the full bar chart (each one
    can be picked), and when it is good for suiting. */
function renderDayPanel(panel, day, slots, date, locale) {
  const direction = day.wind_direction_name ? ` ${day.wind_direction_name}` : '';
  const meta = document.createElement('p');
  meta.className = 'meta';
  for (const part of [
    (day.weather && day.weather.text) || '',
    // Native ICON output has no sunshine duration: no sun line rather than "–".
    day.sunshine_hours == null ? '' : `${T('days.sun')} ${fmt(day.sunshine_hours, 0, ' h')}`,
    // Mean to strongest gust; the mean alone when no gust is forecast.
    isNum(day.wind_gust_kmh)
      ? `${T('now.wind')} ${EFW_I18N.wind(day.wind_speed_kmh, { unit: false })}–${EFW_I18N.wind(day.wind_gust_kmh)}${direction}`
      : `${T('now.wind')} ${EFW_I18N.wind(day.wind_speed_kmh)}${direction}`,
    `${T('home.dayRain')} ${EFW_I18N.rain(day.precipitation)}`,
  ]) {
    if (!part) continue;
    const span = document.createElement('span');
    span.textContent = part;
    meta.append(span);
  }

  const strip = document.createElement('div');
  strip.className = 'timeline day-strip';
  strip.setAttribute('role', 'group');
  strip.setAttribute(
    'aria-label',
    `${T('days.heading')} — ${date.toLocaleDateString(locale, { weekday: 'long' })}`
  );

  // Before the event there is no card above: then a day shows a picked hour
  // itself, where it was clicked.
  const detail = document.createElement('div');
  detail.className = 'hour-detail';
  detail.hidden = true;

  const hilo = document.createElement('div');
  hilo.className = 'hilo';
  hilo.innerHTML = dayHilo(day);

  panel.append(meta, strip, detail, hilo);
  EFW.renderStrip(strip, slots, {
    labelEvery: 3,
    emptyLabel: T('days.noData'),
    icons: 'svg',
    tempLine: true,
    formatTemp: (t) => EFW_I18N.tempShort(t),
    ...registerChart(day.date, strip, detail, slots),
  });
}

/* ------------------------------------------------------------------ radar */

let map = null;
let radarLayer = null;
let warningLayer = null;
let baseLayer = null;
let radarMeter = null;

/* The map under the radar and the model fields, from config.json ("map").
   CARTO, which this used to be, now answers every request without a key with a
   tile reading "API key required", so the maps came up as a wall of those.
   The fallback is the server's own default, for a payload from before the
   setting existed. */
const DEFAULT_BASEMAP = {
  url: 'https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/de_basemapde_web_raster_grau/default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png',
  attribution: '© <a href="https://basemap.de">basemap.de</a> / BKG',
  max_zoom: 18,
  invert: true,
};

function basemapSettings() {
  return (latest && latest.site && latest.site.basemap) || DEFAULT_BASEMAP;
}

/* basemap.de draws Germany and nothing else, so away from Germany it is a
   grey patch at the edge of the map with a German credit under it (a UK con
   had it, 2026-11-29). Only an event in Germany gets it; elsewhere the land
   underneath is our own (europe.js, fieldlayer.js). A site that set other
   tiles in config.json keeps them everywhere. */
const GERMANY_BOX = { south: 47.2, north: 55.1, west: 5.8, east: 15.1 };

function inGermany(data) {
  const event = (data && data.event) || {};
  const country = String((event.location && event.location.country) || (data && data.location && data.location.country) || '').trim().toUpperCase();
  if (country) return country === 'DE' || country === 'DEU' || country === 'GERMANY';
  const where = (data && data.location) || {};
  const lat = Number(where.latitude);
  const lon = Number(where.longitude);
  return lat >= GERMANY_BOX.south && lat <= GERMANY_BOX.north && lon >= GERMANY_BOX.west && lon <= GERMANY_BOX.east;
}

/* Everywhere else the map still has to gain detail as it zooms in: streets,
   towns, rivers (MFF, CF27: 2026-11-29). OpenFreeMap's vector map of the
   whole world (OpenStreetMap data, no key, no limits) drawn by MapLibre GL
   inside Leaflet, so the radar, the model colours and the lines stay as they
   are. Positron is light grey like basemap.de and is greyed and darkened by
   the same filter. MapLibre is a megabyte: it loads only for a map that
   needs it, and an old browser without WebGL gets OSM's raster tiles. */
const VECTOR_BASEMAP = {
  vector: true,
  style: 'https://tiles.openfreemap.org/styles/positron',
  attribution:
    '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a>, data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  invert: true,
};
const RASTER_FALLBACK = {
  url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  max_zoom: 19,
  invert: true,
};

/** The tiles under both maps for this place, and whether they are our own
    config's (Germany, or a site that set other tiles) or the world map. */
function groundFor(data) {
  const settings = basemapSettings();
  if (!/basemap\.?de/i.test(settings.url || '') || inGermany(data)) return { tiles: settings, own: true };
  return { tiles: VECTOR_BASEMAP, own: false };
}

let maplibreLoading = null;

/** MapLibre GL and its Leaflet bridge (static/vendor/maplibre), once. */
function loadMapLibre() {
  if (window.L && L.maplibreGL) return Promise.resolve();
  if (maplibreLoading) return maplibreLoading;
  const script = (src) =>
    new Promise((resolve, reject) => {
      const el = document.createElement('script');
      el.src = src;
      el.onload = resolve;
      el.onerror = () => reject(new Error(`could not load ${src}`));
      document.head.append(el);
    });
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = '/vendor/maplibre/maplibre-gl.css';
  document.head.append(css);
  maplibreLoading = script('/vendor/maplibre/maplibre-gl.js').then(() => script('/vendor/maplibre/leaflet-maplibre-gl.js'));
  maplibreLoading.catch(() => {
    maplibreLoading = null; // a later map may try again
  });
  return maplibreLoading;
}

function hasWebGL() {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch (error) {
    return false;
  }
}

/** A group that stands in at once and gets the vector map when it arrives. */
function vectorLayer(settings) {
  const group = L.layerGroup([], { attribution: settings.attribution });
  const className = settings.invert ? 'basemap is-inverted' : 'basemap';
  const fallback = () => {
    group.clearLayers();
    group.addLayer(basemapLayer(RASTER_FALLBACK));
  };
  if (!hasWebGL()) {
    fallback();
    return group;
  }
  loadMapLibre().then(
    () => {
      try {
        group.addLayer(L.maplibreGL({ style: settings.style, className, attributionControl: false }));
      } catch (error) {
        console.warn('EFW: vector map failed, using raster tiles', error);
        fallback();
      }
    },
    (error) => {
      console.warn('EFW: MapLibre did not load, using raster tiles', error);
      fallback();
    }
  );
  return group;
}

function basemapLayer(own) {
  const settings = own || basemapSettings();
  if (settings.vector) return vectorLayer(settings);
  return L.tileLayer(settings.url, {
    maxZoom: settings.max_zoom || 18,
    attribution: settings.attribution || '',
    // The site is dark; a light basemap is inverted to match it, in CSS and on
    // this layer alone, so the radar and the fields keep their real colours.
    className: settings.invert ? 'basemap is-inverted' : 'basemap',
  });
}

/* A Leaflet map with dragging on claims every touch that lands on it --
   leaflet.css sets `touch-action: none` on it -- so on a phone the page cannot
   be scrolled past the map at all: the finger pans the map instead, and both
   maps sit mid-page. One-finger dragging is therefore off wherever the pointer
   is a finger; two fingers still pan and zoom, and a mouse is unaffected. */
const COARSE_POINTER =
  typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches;

function addMapHint(container) {
  if (!COARSE_POINTER) return;
  const hint = document.createElement('p');
  hint.className = 'map-hint';
  hint.dataset.i18n = 'map.twoFinger'; // so it follows a language switch
  hint.textContent = T('map.twoFinger');
  container.insertAdjacentElement('afterend', hint);
}

function initMap(data) {
  if (map) return;

  const { latitude, longitude } = data.location;
  map = L.map('map', { scrollWheelZoom: false, dragging: !COARSE_POINTER }).setView(
    [latitude, longitude],
    8
  );
  addMapHint($('map'));

  // A map fills in piece by piece and can sit half-drawn for seconds, which
  // reads as broken rather than busy. Count the tiles instead.
  radarMeter = EFW_LOADING.meter($('map'));

  // basemap.de (or the site's own tiles) in Germany, on Europe's outline;
  // elsewhere a map of that country that carries its own names and lines.
  radarSources = (data.radar && data.radar.sources) || [];
  const ground = groundFor(data);
  if (ground.own) {
    // Europe underneath: basemap.de is Germany only.
    if (window.FW_EUROPE) FW_EUROPE.addTo(map, { cities: true });
    if (window.FW_FIELD) FW_FIELD.watermark(map);
    baseLayer = basemapLayer(ground.tiles).addTo(map);
    map.attributionControl.addAttribution(window.FW_EUROPE ? FW_EUROPE.ATTRIBUTION : '');
  } else {
    baseLayer = basemapLayer(ground.tiles).addTo(map);
  }
  // The credits under the map, not in its corner (static/mapcredit.js).
  if (window.FW_MAPCREDIT) FW_MAPCREDIT.below(map, $('map'));

  warningLayer = L.tileLayer.wms(DWD_WMS, {
    layers: 'dwd:Warnungen_Gemeinden',
    format: 'image/png',
    transparent: true,
    version: '1.3.0',
    opacity: 0.45,
    attribution: 'Warnings © DWD',
  });

  // Which radar: the ones that cover this event, the best first (app/dwd/radar.py).
  if (radarMeter) {
    // The vector map draws itself, with no tiles to count.
    if (baseLayer && baseLayer.on && !ground.tiles.vector) radarMeter.follow(baseLayer);
    radarMeter.follow(warningLayer);
  }
  buildRadarSources();
  radarFence = FW_MAPFENCE.keep(map, { latitude, longitude, zoom: 8 });
  showRadarSource(pickedRadarSource(data.radar));

  L.circleMarker([latitude, longitude], {
    radius: 6,
    color: '#f13ca3',
    weight: 2,
    fillColor: '#fff',
    fillOpacity: 1,
  })
    .addTo(map)
    .bindPopup(data.location.name);

  $('toggle-warnings').addEventListener('change', (event) => {
    if (event.target.checked && radarSourceOf(radarSourceId) && radarSourceOf(radarSourceId).warnings) warningLayer.addTo(map);
    else map.removeLayer(warningLayer);
  });

  initLightning(data.radar && data.radar.lightning);
}

/* Lightning over whichever radar is shown (static/lightning.js). On unless
   the reader switched it off: with no storm about there is nothing to see. */
let lightning = null;

function initLightning(source) {
  if (!source || !window.FW_LIGHTNING) return;
  const box = $('toggle-lightning');
  const note = $('lightning-note');
  lightning = FW_LIGHTNING.layer(map, source, (state) => {
    text(note, state.failed
      ? T('radar.lightningFailed')
      : T('radar.lightningNote', { minutes: state.minutes, time: EFW_I18N.time(state.until) }));
    note.hidden = false;
  });
  let saved = null;
  try { saved = localStorage.getItem('efw.lightning'); } catch (e) { /* private mode */ }
  box.checked = saved !== 'off';
  $('lightning-switch').hidden = false;
  box.addEventListener('change', () => {
    try { localStorage.setItem('efw.lightning', box.checked ? 'on' : 'off'); } catch (e) { /* private mode */ }
    if (box.checked) {
      lightning.show();
    } else {
      lightning.hide();
      note.hidden = true;
    }
  });
  if (box.checked) lightning.show();
}

/* ----------------------------------------------------- radar sources

   DWD covers Germany and its rim, OPERA (EUMETNET, via MeteoGate) the rest of
   Europe, NOAA's MRMS the US (2026-11-28). The server lists the ones that
   cover the event; with more than one, a switch under the map picks, and the
   choice is remembered. A `wms` source is asked by the browser directly; an
   OPERA scan is drawn by our server, so its tile address carries the scan
   time, looked up at /api/radar/opera. */

let radarSources = [];
let radarSourceId = null;
let radarFence = null; // holds the map inside what the radar sees (mapfence.js)
let operaInfo = null;

function radarSourceOf(id) {
  return radarSources.find((source) => source.id === id) || null;
}

function pickedRadarSource(radar) {
  let saved = null;
  try { saved = localStorage.getItem('efw.radarSource'); } catch (e) { /* private mode */ }
  if (saved && radarSourceOf(saved)) return saved;
  return (radar && radar.default) || (radarSources[0] && radarSources[0].id) || null;
}

function buildRadarSources() {
  const host = $('radar-sources');
  host.innerHTML = '';
  host.setAttribute('aria-label', T('radar.source'));
  for (const source of radarSources) {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('role', 'radio');
    button.dataset.source = source.id;
    button.textContent = T(`radar.src.${source.id}`);
    button.title = source.attribution;
    button.addEventListener('click', () => {
      try { localStorage.setItem('efw.radarSource', source.id); } catch (e) { /* private mode */ }
      showRadarSource(source.id);
    });
    host.append(button);
  }
  host.hidden = radarSources.length < 2;
  $('radar-none').hidden = radarSources.length > 0;
  // Low spec mode (2026-12-21): the European radar is off here on purpose.
  if (!radarSources.length && latest && latest.radar && latest.radar.low_spec) {
    $('radar-none').dataset.i18n = 'radar.lowSpec';
    $('radar-none').textContent = T('radar.lowSpec');
  }
}

function showRadarSource(id) {
  if (radarLayer) {
    map.removeLayer(radarLayer);
    radarLayer = null;
  }
  radarSourceId = id;
  const source = radarSourceOf(id);
  for (const button of $('radar-sources').children) {
    button.setAttribute('aria-checked', button.dataset.source === id ? 'true' : 'false');
  }
  // DWD's warning areas only mean something where DWD warns.
  const warns = Boolean(source && source.warnings);
  $('warnings-switch').hidden = !warns;
  if (!warns && warningLayer && map.hasLayer(warningLayer)) map.removeLayer(warningLayer);
  if (warns && $('toggle-warnings').checked && warningLayer) warningLayer.addTo(map);
  $('radar-legend').hidden = !(source && source.kind === 'tiles');
  if (!source) return;
  const view = source.view || source.bounds;
  if (view) radarFence.set([[view[0], view[1]], [view[2], view[3]]]);
  if (source.kind === 'wms') {
    radarLayer = L.tileLayer
      .wms(source.url, {
        layers: source.layer,
        format: 'image/png',
        transparent: true,
        version: '1.3.0',
        opacity: 0.75,
        attribution: source.attribution,
        _t: radarStamp(source),
      })
      .addTo(map);
    if (radarMeter) radarMeter.follow(radarLayer);
    text($('radar-status'), T('radar.updated', { time: EFW_I18N.time(new Date()) }));
  } else {
    loadOpera(source);
  }
}

function operaLayer(source, info) {
  const b = source.bounds;
  return L.tileLayer(info.tiles, {
    minNativeZoom: source.min_zoom,
    maxNativeZoom: source.max_zoom,
    bounds: L.latLngBounds([b[0], b[1]], [b[2], b[3]]),
    opacity: 0.9,
    attribution: source.attribution,
  });
}

function operaStatus(info) {
  text($('radar-status'), T('radar.scan', { time: EFW_I18N.time(new Date(info.valid)) }));
}

function loadOpera(source) {
  fetch(source.info)
    .then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    })
    .then((info) => {
      if (radarSourceId !== source.id) return; // switched away meanwhile
      const changed = !operaInfo || operaInfo.stamp !== info.stamp;
      operaInfo = info;
      if (!radarLayer) {
        radarLayer = operaLayer(source, info).addTo(map);
        if (radarMeter) radarMeter.follow(radarLayer);
      } else if (changed) {
        radarLayer.setUrl(info.tiles);
      }
      operaStatus(info);
    })
    .catch(() => {
      if (radarSourceId === source.id) text($('radar-status'), T('radar.unavailable'));
    });
}

/* One cache-buster per radar cycle, shared by everyone, rather than one per tab
   per refresh: Date.now() made every visitor's tiles a unique URL to DWD, so no
   browser, proxy or tile cache between here and maps.dwd.de could serve any of
   them twice. The composite only changes every refresh_seconds anyway. */
function radarStamp(source) {
  const seconds = (source && source.refresh_seconds) || dig(latest, 'radar', 'refresh_seconds') || 240;
  return Math.floor(Date.now() / (seconds * 1000));
}

function refreshRadar() {
  // Offline the tiles cannot arrive at all, and stamping the current time on a
  // map that never reloaded is the one lie this line could tell.
  if (offlineCopyAt) {
    text($('radar-status'), T('radar.offline'));
    return;
  }
  if (!map) return; // the radar page has not been opened yet
  const source = radarSourceOf(radarSourceId);
  if (warningLayer) warningLayer.setParams({ _t: radarStamp(radarSourceOf('dwd')) });
  if (lightning) lightning.refresh();
  if (!source) return;
  if (source.kind === 'tiles') {
    loadOpera(source);
    return;
  }
  if (!radarLayer) return;
  radarLayer.setParams({ _t: radarStamp(source) });
  text($('radar-status'), T('radar.updated', { time: EFW_I18N.time(new Date()) }));
}

/* ------------------------------------------------------------ model card */

/* The maps (2026-11-25): any model the instance offers, from /api/maps --
   which models, their forecast hours from now, the kinds (tabs) and a key per
   kind. Pollen joins the tabs once the reader has named an allergy (see
   modelParams). The ICON-D2 card's own /api/model is no longer asked. */
/* How long a frame stays up once it has actually arrived. Each step is a
   separate file the server may still be fetching, so the timer starts on
   the image's load event rather than blindly -- otherwise the first run through
   would race ahead of the pictures and show nothing but the last frame. */
const MODEL_FRAME_MS = 750;
/* If an image neither loads nor errors -- a request lost somewhere upstream --
   the animation must not simply stop dead with the button still on "pause". */
const MODEL_FRAME_TIMEOUT_MS = 12000;
/* Playing has caught up with the hours loaded so far: look again this soon. */
const MODEL_WAIT_MS = 250;

let modelInfo = null; // /api/maps
let mapsOffer = null; // the same, fetched early for the tabs
let mapModel = ''; // which model the maps are from
let mapLines = true; // the contour lines on the colour maps
let modelParam = 'clouds';
let modelStep = 0;
let modelMap = null;
let modelFence = null; // holds the map inside the field's box (mapfence.js)
let modelOverlay = null;
let modelMeter = null;
let modelPlaying = false;
let modelTimer = null;
let modelFailedStep = null; // retried once, not in a loop
let modelBounds = null; // which rectangle the overlay is currently hung on
let modelField = null; // the field drawn by the page (fieldlayer.js, 2026-11-28)
let modelSteps = null; // the hours loading in the background (FW_FIELD.steps, 2026-12-13)
let modelSpeed = 1; // playing at 1× or 2×
let modelFrameAt = 0; // when playing last moved on (performance.now)

/** Drawn by the page (sharp at any zoom); the server's picture only for
    pollen and a browser without fieldlayer.js. Settled 2026-11-28 (round 2). */
const mapDraw = () => (window.FW_FIELD ? 'field' : 'image');
/** Coastlines and borders over the field (settled 2026-11-28). */
const mapGround = () => true;
const drawsField = () => mapDraw() === 'field' && !isPollen();

/** The model on show, from the payload. */
function mapModelInfo() {
  const models = (modelInfo && modelInfo.models) || [];
  return models.find((m) => m.id === mapModel) || models[0] || null;
}

/** The kinds the model on show has, in the admin's order. */
function mapKinds() {
  const model = mapModelInfo();
  if (!model || !modelInfo) return [];
  return (modelInfo.order || []).filter((k) => (model.kinds || []).includes(k));
}

/** The forecast hours of the model on show, as Dates. */
function mapTimes() {
  const model = mapModelInfo();
  return ((model && model.times) || []).map(
    (t) => new Date(Date.UTC(+t.slice(0, 4), +t.slice(5, 7) - 1, +t.slice(8, 10), +t.slice(11, 13), +t.slice(13, 15)))
  );
}

/* ------------------------------------------------- pollen (one tab of it) */

/** The chosen species, or '' when pollen is off or unavailable. Also ''
    when a model here has the same species hour by hour (CAMS, 2026-12-21):
    the picker listed "Birch pollen" and "Birch pollen, daily mean" side by
    side, so the daily layer only stands in where there is no hourly one. */
function pollenSpecies() {
  if (!modelInfo || !modelInfo.pollen) return '';
  const chosen = EFW_I18N.getAllergy();
  if (!(modelInfo.pollen.species && modelInfo.pollen.species[chosen])) return '';
  const fine = window.FW_MAPPICK ? FW_MAPPICK.usable : (m) => !m.error;
  return offeredMapModels().some((m) => fine(m) && (m.kinds || []).includes(chosen)) ? '' : chosen;
}

function pollenMeta() {
  const species = pollenSpecies();
  return species ? modelInfo.pollen.species[species] : null;
}

/** Tabs on the model card: every kind any offered model has (2026-11-28,
    FW_MAPPICK), plus pollen once one is chosen. */
function modelParams() {
  const kinds = window.FW_MAPPICK ? FW_MAPPICK.kindsOf(offeredMapModels(), modelInfo && modelInfo.order) : mapKinds();
  return pollenSpecies() ? [...kinds, 'pollen'] : kinds;
}

/** Models with any map at all. */
function offeredMapModels() {
  return ((modelInfo && modelInfo.models) || []).filter((m) => (m.kinds || []).length);
}

/** Kinds whose numbers are temperatures (the reader's unit applies). */
const TEMP_KINDS = ['temperature', 'feels', 'dewpoint', 't850'];
/** Of those, the ones whose LINES are temperatures too (t850's are isobars). */
const TEMP_LINES = ['temperature', 'feels', 'dewpoint'];

const isPollen = () => modelParam === 'pollen';

/**
 * What the current tab is drawn from.
 *
 * Pollen is a different model on a different grid in daily rather than hourly
 * steps, so every one of these has to be asked per tab instead of read off the
 * card once. Answering them in one place keeps that from leaking into every
 * caller.
 */
function modelMeta() {
  if (!isPollen()) {
    const kind = orElse(dig(modelInfo, 'kinds', modelParam), null);
    // Named blocks (the cloud layers): the names are the page's to translate.
    if (kind && kind.categories) {
      return { ...kind, bands: kind.bands.map((band) => ({ ...band, label: T(`maps.layer.${band.label}`) })) };
    }
    return kind;
  }
  const meta = pollenMeta();
  if (!meta) return null;
  // Shaped like a map kind so the legend renderer needs no special case.
  // The API names the levels in its own vocabulary ("very_high"); only the
  // frontend knows the reader's language, so they are translated here.
  return {
    unit: modelInfo.pollen.unit,
    bands: meta.bands.map((band) => ({
      ...band,
      label: T(`pollen.level.${band.label}`),
      // The top band is open-ended, and printing its invented upper edge in the
      // tooltip would claim a ceiling the data does not have.
      to: band.open ? null : band.to,
    })),
  };
}

const modelMaxStep = () =>
  isPollen() ? orElse(dig(modelInfo, 'pollen', 'max_step'), 24) : Math.max(0, mapTimes().length - 1);

const modelStepHours = () => (isPollen() ? orElse(dig(modelInfo, 'pollen', 'step_hours'), 24) : 1);

const modelRun = () => (isPollen() ? dig(modelInfo, 'pollen', 'run') : dig(mapModelInfo(), 'run')) || null;

// A weather chart (500 hPa, jet ...) has a wider box of its own (2026-11-28).
const modelViewBox = () =>
  orElse(isPollen() ? dig(modelInfo, 'pollen', 'bbox') : dig(modelInfo, 'kinds', modelParam, 'bbox') || dig(modelInfo, 'bbox'), null);

/** True when the chosen species has no season today, so there is nothing to draw. */
const pollenOffSeason = () => isPollen() && dig(pollenMeta(), 'in_season') === false;

function modelImageUrl(step) {
  if (isPollen()) return `/api/pollen.png?species=${pollenSpecies()}&step=${step}&width=720${eventQuery()}`;
  const model = mapModelInfo();
  const time = (model && model.times && model.times[step]) || '';
  // The temperature lines are labelled in the reader's unit.
  const unit = TEMP_LINES.includes(modelParam) && EFW_I18N.getUnit() === 'F' ? '&unit=F' : '';
  return `/api/map.png?model=${model ? model.id : ''}&kind=${modelParam}&time=${time}&width=720&lines=${mapLines ? 1 : 0}${unit}${eventQuery()}`;
}

/** The same map as numbers, for the page to paint (fieldlayer.js). */
function modelFieldUrl(step) {
  const model = mapModelInfo();
  const time = (model && model.times && model.times[step]) || '';
  return `/api/map.field?model=${model ? model.id : ''}&kind=${modelParam}&time=${time}${eventQuery()}`;
}

/** The value under the pointer, in the reader's unit. */
function fieldReadout(value) {
  const unit = dig(modelInfo, 'kinds', modelParam, 'unit') || '';
  if (TEMP_KINDS.includes(modelParam) && EFW_I18N.getUnit() === 'F') return `${Math.round((value * 9) / 5 + 32)} °F`;
  if (unit === 'mm/h') return `${EFW_I18N.rain(value)}/h`;
  const digits = Math.abs(value) >= 100 ? 0 : 1;
  const text = value.toFixed(digits);
  return `${EFW_I18N.getLang() === 'de' ? text.replace('.', ',') : text} ${unit}`.trim();
}

/** Hours between now and a step, rounded: the step buttons count from now. */
function hoursFromNow(step) {
  const when = mapTimes()[step];
  return when ? Math.round((when.getTime() - Date.now()) / 3600000) : step;
}

/* Which models the reader may switch between, and the lines on or off. Both
   sit beside the tabs; a single model needs no picker. */
function buildMapSwitches() {
  const host = $('map-switches');
  if (!host || !modelInfo) return;
  host.innerHTML = '';
  // The model is chosen in the picker above (FW_MAPPICK, 2026-11-28).
  const hasLines = modelParams().some((k) => dig(modelInfo, 'kinds', k, 'contours'));
  if (hasLines) {
    const label = document.createElement('label');
    label.className = 'map-lines';
    const box = document.createElement('input');
    box.type = 'checkbox';
    box.id = 'map-lines';
    box.checked = mapLines;
    box.addEventListener('change', () => {
      mapLines = box.checked;
      try { localStorage.setItem('efw.mapLines', mapLines ? '1' : '0'); } catch (e) { /* private mode */ }
      legendParam = null;
      if (modelField) modelField.lines(mapLines);
      updateModel();
    });
    label.append(box, document.createTextNode(` ${T('maps.lines')}`));
    host.append(label);
  }
  host.hidden = !host.children.length;
}

/* ------------------------------------------------ allergies (2026-12-13) */

/* The reader's pollen allergies, from the menu (the owner: "put it to the
   left side, with a selection of the types of allergy"). Several at once,
   kept by EFW_I18N.getAllergies. The server folds the worst of them into
   every score (app/allergy.py, ?allergy= beside ?suit=), so the card, the
   bars and the days agree; the page only says which are on: under the menu
   entry, in a note beside "Simple | Details", and in the details. */
let allergyAnchor = null; // the entry or the note the panel hangs from
let allergyReload = null;

const allergyName = (key) => T(`pollen.${key}`);

/** "Birch, grasses" (English writes the later ones small; German nouns stay capitalised). */
function allergyNames(list) {
  const small = EFW_I18N.getLang() === 'en';
  return list.map((key, index) => (index && small ? allergyName(key).toLowerCase() : allergyName(key))).join(', ');
}

/** "birch high", "Birke hoch": a pollen part's species and level. */
function pollenWords(load) {
  const species = load.species ? allergyName(load.species) : '';
  const level = T(`pollen.level.${load.level}`).toLowerCase();
  return `${EFW_I18N.getLang() === 'en' ? species.toLowerCase() : species} ${level}`.trim();
}

/** Whether the scores on show lack the allergy: no pollen forecast here, or
    none for the days on show. Only said once the scores are for this choice. */
function allergyMissing(info, chosen) {
  if (!info) return false;
  if (!info.source) return true;
  return (info.chosen || []).join() === chosen.join() && !info.applied;
}

/** The menu entry's line and the note beside "Simple | Details". */
function renderAllergyNote(info, chosen) {
  const entry = $('ev-menu-allergy');
  if (entry) {
    // The venue page, or a server from before allergies: no entry. Before
    // the first answer (undefined) it stays, so the menu does not jump.
    if (info !== undefined) entry.hidden = !info;
    entry.classList.toggle('has-allergy', chosen.length > 0);
  }
  text($('allergy-sub'), chosen.length ? allergyNames(chosen) : '');
  fitMenu();
  const note = $('allergy-note');
  if (!note) return;
  note.hidden = !info || !chosen.length;
  if (note.hidden) return;
  note.innerHTML = '';
  const names = document.createElement('span');
  names.textContent = allergyNames(chosen);
  note.append(names);
  if (allergyMissing(info, chosen)) {
    const quiet = document.createElement('span');
    quiet.className = 'is-quiet';
    quiet.textContent = T('allergy.noData');
    note.append(quiet);
  }
  note.setAttribute('aria-label', `${T('allergy.title')}: ${note.textContent.trim()}`);
}

/** The panel's ticks: the species this place has a pollen forecast for, and
    any chosen elsewhere it has none of, so they can still be unticked. */
function buildAllergyPanel(info, chosen) {
  const list = $('allergy-list');
  if (!list) return;
  const offered = (info && info.species) || [];
  const keys = EFW_I18N.ALL_ALLERGIES.filter((key) => offered.includes(key) || chosen.includes(key));
  const shape = `${EFW_I18N.getLang()}:${keys.join()}:${offered.join()}`;
  if (list.dataset.shape === shape) {
    // Only the ticks: rebuilding under the reader's finger would lose the focus.
    for (const box of list.querySelectorAll('input')) box.checked = chosen.includes(box.value);
  } else {
    list.dataset.shape = shape;
    list.innerHTML = '';
    for (const key of keys) {
      const label = document.createElement('label');
      label.className = 'allergy-item';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.value = key;
      box.checked = chosen.includes(key);
      box.addEventListener('change', onAllergyPick);
      const name = document.createElement('span');
      name.textContent = allergyName(key);
      label.append(box, name);
      if (!offered.includes(key)) {
        label.classList.add('is-missing');
        const why = document.createElement('small');
        why.textContent = T('allergy.noData');
        label.append(why);
      }
      list.append(label);
    }
  }
  const from = info && info.source;
  text($('allergy-source'), from ? T(`allergy.source.${from}`) : T('allergy.noDataLong'));
}

function renderAllergy(data) {
  const info = (data && data.allergy) || null;
  const chosen = EFW_I18N.getAllergies();
  renderAllergyNote(info, chosen);
  buildAllergyPanel(info, chosen);
  placeAllergyPanel();
}

/** A tick: kept at once, the note follows at once, the scores a moment
    later (one request for several quick ticks). */
function onAllergyPick() {
  const picked = Array.from(document.querySelectorAll('#allergy-list input:checked')).map((box) => box.value);
  EFW_I18N.setAllergies(picked);
  renderAllergyNote(latest && latest.allergy, EFW_I18N.getAllergies());
  clearTimeout(allergyReload);
  allergyReload = setTimeout(load, 500);
  // The pollen map shows the first chosen species it has, or goes.
  if (modelInfo && page === 'maps') {
    if (isPollen() && !pollenSpecies()) modelParam = modelParams()[0] || 'clouds';
    buildModelTabs();
    buildModelHours();
    updateModel();
  }
}

/** Beside the menu's column on a wide screen, else under whatever opened
    it, inside the window. */
function placeAllergyPanel() {
  const panel = $('allergy-panel');
  if (!panel || panel.hidden || !allergyAnchor) return;
  // In the menu's column on a wide screen (2026-12-21): hung beside the
  // entry it covered the map picker, so the ticks open under the entry,
  // in the column, and push Climate and the kiosk down.
  const inMenu = allergyAnchor.id === 'ev-menu-allergy' && window.matchMedia('(min-width: 1340px)').matches;
  panel.classList.toggle('is-in-menu', inMenu);
  if (inMenu) {
    if (panel.previousElementSibling !== allergyAnchor) allergyAnchor.after(panel);
    panel.style.left = '';
    panel.style.top = '';
    return;
  }
  if (panel.parentElement !== document.body) document.body.append(panel);
  const rect = menuStandIn(allergyAnchor).getBoundingClientRect();
  const room = document.documentElement.clientWidth;
  const width = panel.offsetWidth;
  let left = allergyAnchor.id === 'allergy-note' ? rect.right - width : rect.left;
  left = Math.max(8, Math.min(left, room - width - 8));
  const top = rect.bottom + 6;
  panel.style.left = `${Math.round(left + window.scrollX)}px`;
  panel.style.top = `${Math.round(top + window.scrollY)}px`;
}

function openAllergyPanel(anchor) {
  const panel = $('allergy-panel');
  if (!panel) return;
  if (!panel.hidden && allergyAnchor === anchor) {
    closeAllergyPanel(false);
    return;
  }
  allergyAnchor = anchor;
  panel.hidden = false;
  for (const el of [$('ev-menu-allergy'), $('allergy-note')]) if (el) el.setAttribute('aria-expanded', String(el === anchor));
  placeAllergyPanel();
  const first = panel.querySelector('input');
  if (first) first.focus({ preventScroll: true });
}

function closeAllergyPanel(refocus) {
  const panel = $('allergy-panel');
  if (!panel || panel.hidden) return;
  panel.hidden = true;
  for (const el of [$('ev-menu-allergy'), $('allergy-note')]) if (el) el.setAttribute('aria-expanded', 'false');
  if (refocus && allergyAnchor) menuStandIn(allergyAnchor).focus();
  allergyAnchor = null;
}

/** The entry and the note open the panel; a click elsewhere or Escape
    closes it, as the map picker's do (mappick.js). */
function initAllergy() {
  const panel = $('allergy-panel');
  if (!panel) return;
  document.body.append(panel); // hung by page coordinates, from the body
  const entry = $('ev-menu-allergy');
  if (entry) {
    entry.addEventListener('click', (event) => {
      event.preventDefault();
      openAllergyPanel(entry);
    });
  }
  const note = $('allergy-note');
  if (note) note.addEventListener('click', () => openAllergyPanel(note));
  document.addEventListener('click', (event) => {
    if (panel.hidden) return;
    const inside = (el) => el && el.contains(event.target);
    if (!inside(panel) && !inside(entry) && !inside(note)) closeAllergyPanel(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden) closeAllergyPanel(panel.contains(document.activeElement));
  });
  window.addEventListener('resize', placeAllergyPanel);
  // The phone's menu row slides: the panel follows its entry.
  const menu = $('ev-menu');
  if (menu) menu.addEventListener('scroll', placeAllergyPanel, { passive: true });
  renderAllergyNote(undefined, EFW_I18N.getAllergies());
}

/**
 * The play button and the row of forecast hours.
 *
 * Built here if the markup does not carry them: a browser holding a cached
 * copy of the page from before
 * these controls existed would otherwise take the whole model card down with
 * it -- reaching for an id that is not there threw, and the map never
 * initialised at all. The cache headers make that window small; they do not
 * close it, and one stale page should cost one feature, not the card.
 */
function ensureModelControls() {
  if ($('model-hours') && $('model-play')) return true;

  console.warn('EFW: model controls missing from the markup, building them (stale cached HTML?)');
  const legend = $('model-legend');
  const card = legend ? legend.closest('.card') : null;
  if (!card) return false;

  // Whatever the old markup used to drive the forecast hour goes: two of them
  // would fight over the same step.
  const step = card.querySelector('.model-step');
  if (step) step.remove();

  const row = document.createElement('div');
  row.className = 'model-step';
  row.innerHTML =
    '<button type="button" class="play" id="model-play" aria-pressed="false"></button>' +
    '<div class="hours" id="model-hours" role="group"></div>';
  legend.insertAdjacentElement('beforebegin', row);
  return true;
}

/** A field of colour means nothing without coastlines under it. */
function ensureModelMap() {
  if (modelMap || !modelInfo) return;

  // Leaflet cannot fit bounds inside a zero-size container: while <main> is
  // still hidden the map would silently settle on a whole-world view.
  const container = $('model-map');
  if (!container || !container.offsetWidth) return;

  const b = modelViewBox() || modelInfo.bbox;
  modelMap = L.map(container, {
    scrollWheelZoom: false,
    dragging: !COARSE_POINTER,
    // Integer zoom steps would round down past the exact fit and leave the
    // field floating in the middle of the frame; fractional zoom fills it.
    zoomSnap: 0,
  });
  addMapHint(container);
  modelMeter = EFW_LOADING.meter(container);
  // Credited under the map like the radar map: the basemap's licence asks for
  // it wherever the map is shown.
  // The world's land comes from the field layer (fieldlayer.js); Europe's
  // file only names the cities here.
  // The vector map outside Germany names its own towns, at every zoom: our
  // city names on top would only say each one twice.
  const ground = groundFor(latest);
  if (window.FW_EUROPE) FW_EUROPE.addTo(modelMap, { cities: ground.own, land: !window.FW_FIELD });
  if (window.FW_FIELD) FW_FIELD.watermark(modelMap);
  const con = modelInfo.place;
  if (con && window.FW_FIELD && FW_FIELD.place) FW_FIELD.place(modelMap, con.latitude, con.longitude);
  // The colours (350) and lines (360) sit above the tiles (200), so the map
  // under them gains streets and towns as it zooms in, wherever the event is.
  const tiles = basemapLayer(ground.tiles).addTo(modelMap);
  modelMap.attributionControl.addAttribution(window.FW_EUROPE ? FW_EUROPE.ATTRIBUTION : '');
  if (window.FW_MAPCREDIT) FW_MAPCREDIT.below(modelMap, container);
  if (modelMeter && !ground.tiles.vector) modelMeter.follow(tiles);
  if (window.FW_FIELD) {
    modelField = FW_FIELD.create(modelMap, {
      lines: mapLines,
      unitF: EFW_I18N.getUnit() === 'F',
      ground: mapGround(),
      format: fieldReadout,
      label: () => T(`model.${modelParam}`),
    });
  }
  if (window.FW_FIELD) {
    FW_FIELD.fullScreen(modelMap, container.closest('.map-card'), {
      enter: () => T('maps.fullscreen'),
      leave: () => T('maps.exitFullscreen'),
      home: () => modelFence.home(),
    });
  }
  const middle = { latitude: (b.min_lat + b.max_lat) / 2, longitude: (b.min_lon + b.max_lon) / 2 };
  modelFence = FW_MAPFENCE.keep(modelMap, con || middle);
  modelFence.box([
    [b.min_lat, b.min_lon],
    [b.max_lat, b.max_lon],
  ], true);
}

/** /api/maps, once: early for the tabs, and again for the card if the
    early one failed. */
function fetchMaps() {
  if (!fetchMaps.pending) {
    fetchMaps.pending = EFW_LOADING.track(fetch(`/api/maps?x=1${eventQuery()}`, { cache: 'no-store' }))
      .then((response) => {
        if (!response.ok) throw new Error(`server ${response.status}`);
        return response.json();
      })
      .then((info) => {
        mapsOffer = info;
        resyncTabs();
        if (latest) renderMiniMaps(latest, cardShown());
        return info;
      })
      .catch((error) => {
        fetchMaps.pending = null; // the next page view tries again
        throw error;
      });
  }
  return fetchMaps.pending;
}

/** Whether this instance offers any map page at all. */
function mapsOffered() {
  if (!mapsOffer) return true; // not known yet: do not grey it out on a guess
  const kinds = (mapsOffer.models || []).some((m) => (m.kinds || []).length);
  return kinds || Boolean(mapsOffer.pollen);
}

async function initModel() {
  if (modelInfo) return; // already set up on an earlier refresh
  try {
    modelInfo = await fetchMaps();
  } catch (error) {
    console.error('EFW: map info unavailable', error);
    text($('model-status'), T('model.unavailable'));
    return;
  }
  if (modelInfo.low_spec || modelInfo.restricted) {
    // The admin's low spec mode, or a country whose law keeps forecasts to
    // its own service: no maps on purpose, not a fault. The empty card of
    // showMapsEmpty, in words of its own.
    const card = $('model-map') ? $('model-map').closest('.map-card') : null;
    if (card) card.classList.add('is-empty');
    const empty = $('maps-empty');
    const why = modelInfo.restricted ? ['maps.restrictedTitle', 'maps.restrictedText'] : ['maps.lowSpecTitle', 'maps.lowSpecText'];
    if (empty) {
      const words = [[empty.querySelector('h3'), why[0]], [empty.querySelector('p'), why[1]]];
      for (const [node, key] of words) {
        if (!node) continue;
        node.dataset.i18n = key;
        node.textContent = T(key);
      }
      empty.hidden = false;
    }
    return;
  }
  // Not a model that misses the place (ICON-D2 over Chicago drew an empty map).
  // Japan (app/worldwarn/policy.py): the maps are raw model output, which
  // the law allows only when it says so.
  const mapCard = $('model-map') ? $('model-map').closest('.map-card') : null;
  const heading = mapCard ? mapCard.querySelector('h2') : null;
  if (modelInfo.raw_output && heading && !$('maps-raw-note')) {
    const note = document.createElement('p');
    note.id = 'maps-raw-note';
    note.className = 'maps-raw-note';
    note.dataset.i18n = 'maps.rawOutput';
    note.textContent = T('maps.rawOutput');
    heading.after(note);
  }
  const models = (modelInfo.models || []).filter((m) => (m.kinds || []).length && m.covers !== 'none');
  let remembered = '';
  try {
    remembered = localStorage.getItem('efw.mapModel') || '';
    const lines = localStorage.getItem('efw.mapLines');
    mapLines = lines === null ? modelInfo.contours !== false : lines === '1';
  } catch (e) {
    mapLines = modelInfo.contours !== false;
  }
  const asked = new URLSearchParams(location.search).get('mapmodel');
  const pick = [asked, remembered, modelInfo.default_model].find((id) => id && models.some((m) => m.id === id));
  mapModel = pick || (models[0] ? models[0].id : '');
  // The first hour is the one nearest now.
  modelStep = 0;
  if (!mapKinds().includes(modelParam)) modelParam = mapKinds()[0] || 'clouds';

  try {
    setUpModel();
  } catch (error) {
    // One broken card, never a broken page: the index, the day charts and the
    // radar have nothing to do with this and must still come up.
    console.error('EFW: model card failed to start', error);
    modelInfo = null;
    text($('model-status'), T('model.unavailable'));
  }
}

/** The step on another model or kind nearest the hour on show before. */
function realignStep(before) {
  if (isPollen()) {
    modelStep = Math.min(modelStep, modelMaxStep());
    return;
  }
  const times = mapTimes();
  const same = before ? times.findIndex((t) => t.getTime() === before.getTime()) : -1;
  modelStep = same >= 0 ? same : Math.min(modelStep, Math.max(0, times.length - 1));
}

function rememberedMapModel() {
  try {
    return localStorage.getItem('efw.mapModel') || '';
  } catch (e) {
    return '';
  }
}

/** Kind first: a model without it gives way to the reader's own choice if
    that has it, else to the sharpest that does. */
function pickMapKind(key) {
  stopModelPlay();
  const before = isPollen() ? null : mapTimes()[modelStep];
  modelParam = key;
  if (key !== 'pollen' && window.FW_MAPPICK) {
    const fits = FW_MAPPICK.modelsFor(offeredMapModels(), key);
    if (fits.length && !fits.some((m) => m.id === mapModel)) {
      const own = fits.find((m) => m.id === rememberedMapModel());
      mapModel = (own || fits[0]).id;
    }
  }
  realignStep(before);
  buildModelTabs();
  buildModelHours();
  updateModel();
}

function pickMapModel(id) {
  stopModelPlay();
  const before = isPollen() ? null : mapTimes()[modelStep];
  mapModel = id;
  // A model without the parameter on show (greyed in the column, 2026-12-04)
  // brings its own first one; pollen gives way to the weather.
  const chosen = offeredMapModels().find((m) => m.id === id);
  if (chosen && window.FW_MAPPICK) modelParam = FW_MAPPICK.kindFor(chosen, isPollen() ? '' : modelParam, modelInfo && modelInfo.order);
  try { localStorage.setItem('efw.mapModel', mapModel); } catch (e) { /* private mode */ }
  realignStep(before);
  legendParam = null;
  buildModelTabs();
  buildModelHours();
  updateModel();
}

function mapGroupWords() {
  const out = {};
  for (const g of ['overview', 'surface', 'precip', 'upper', 'convection', 'pollen']) out[g] = T(`maps.group.${g}`);
  return out;
}

/** "12Z 28 Nov": a run is named in UTC, as everyone who reads charts does. */
function runZ(run) {
  const day = new Intl.DateTimeFormat(EFW_I18N.getLang() === 'de' ? 'de-DE' : 'en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(run);
  return `${String(run.getUTCHours()).padStart(2, '0')}Z ${day}`;
}

function buildModelTabs() {
  const tabs = $('model-tabs');
  if (!tabs) return;
  const label = (key) => (key === 'pollen' ? T(`pollen.${pollenSpecies()}`) : T(`model.${key}`));
  if (window.FW_MAPPICK) {
    // Every parameter there is (2026-12-04, the side column): the ones no
    // model here has come greyed out.
    const keys = (modelInfo && modelInfo.all_kinds) || modelParams().filter((k) => k !== 'pollen');
    const kinds = keys.map((key) => ({
      key,
      label: label(key),
      group: dig(modelInfo, 'kinds', key, 'group') || dig(modelInfo, 'kind_groups', key) || 'surface',
      note: T(`maps.note.${key}`).indexOf('maps.') === 0 ? dig(modelInfo, 'kinds', key, 'note') : T(`maps.note.${key}`),
    }));
    // Pollen has a group of its own, after the weather, and needs no model.
    // Named like the hourly pollen maps above it ("Birch pollen"), with what
    // sets it apart, not the bare species of the allergy menu.
    if (pollenSpecies()) kinds.push({ key: 'pollen', label: `${T(`model.${pollenSpecies()}`)}, ${T('maps.pollenDaily')}`, group: 'pollen', note: '', free: true });
    // The lines switch sits at the foot of the column.
    const extra = $('map-switches');
    FW_MAPPICK.render(
      tabs,
      {
        kinds,
        kind: modelParam,
        offered: offeredMapModels(),
        catalogue: (modelInfo && modelInfo.catalogue) || [],
        model: mapModel,
      },
      { kind: pickMapKind, model: pickMapModel },
      {
        model: T('maps.model'),
        what: T('maps.what'),
        groups: mapGroupWords(),
        why: {
          not_offered: T('maps.why.not_offered'),
          unavailable: T('maps.why.unavailable'),
          lacks: T('maps.why.lacks'),
          needs: T('maps.why.needs'),
        },
      },
      extra && !extra.hidden ? extra : null
    );
    return;
  }
  tabs.innerHTML = '';
  for (const key of modelParams()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.param = key;
    // The pollen tab names the species, not the word "pollen": with a picker
    // above choosing between five of them, "Pollen" alone would not say which.
    button.textContent = label(key);
    const kindNote = !isPollen() && dig(modelInfo, 'kinds', key, 'note');
    if (key !== 'pollen' && kindNote) button.title = kindNote;
    button.setAttribute('role', 'tab');
    // Set here as well as in updateModel: the tabs are rebuilt on a language
    // switch, and the new buttons would otherwise come up with none marked.
    button.classList.toggle('active', key === modelParam);
    button.addEventListener('click', () => pickMapKind(key));
    tabs.append(button);
  }
}

function setUpModel() {
  buildMapSwitches();

  // Pinnable like the language and unit switches, so a link can open on the
  // field it is talking about.
  const asked = new URLSearchParams(location.search).get('model');
  if (modelParams().includes(asked)) modelParam = asked;

  buildModelTabs();
  // The picker's look is still an A/B question (round 11, 2026-11-28).

  if (ensureModelControls()) {
    buildModelHours();
    $('model-play').addEventListener('click', toggleModelPlay);
    addModelSpeed();
    // Nobody is watching a hidden tab, and every frame is a GRIB file the
    // server may have to fetch. Stop rather than animate into the void.
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) stopModelPlay();
    });
    syncModelPlay();
  }
  updateModel();
}

/* A step is an hour on the ICON tabs and a day on the pollen one, so both the
   label and the tooltip have to follow the tab rather than be fixed. */
function stepLabel(step) {
  if (isPollen()) return step === 0 ? T('model.today') : `+${step} d`;
  // "now" is the hour we are in, and the others count from it (2026-12-04):
  // counted from the clock, after half past the hour before and the hour
  // after both rounded to 0 and both said "now".
  const times = mapTimes();
  if (!times[step]) return T('model.now');
  let current = 0;
  times.forEach((t, i) => {
    if (t.getTime() <= Date.now()) current = i;
  });
  const hours = Math.round((times[step].getTime() - times[current].getTime()) / 3600000);
  if (hours === 0) return T('model.now');
  return hours < 0 ? `\u2212${-hours}` : `+${hours}`;
}

function stepTitle(step) {
  if (isPollen()) return T('model.daysAhead', { n: step });
  const when = mapTimes()[step];
  return when ? EFW_I18N.dateTime(when, { weekday: 'short' }) : '';
}

/** One button per forecast step: "now" and then +1, +2, +3 … */
function buildModelHours() {
  const host = $('model-hours');
  if (!host) return;
  host.innerHTML = '';
  host.setAttribute('aria-label', T(isPollen() ? 'model.stepDay' : 'model.step'));
  for (let step = 0; step <= modelMaxStep(); step++) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.step = String(step);
    button.textContent = stepLabel(step);
    button.title = stepTitle(step);
    button.addEventListener('click', () => {
      stopModelPlay(); // picking a step by hand means you want to stay on it
      modelStep = step;
      updateModel();
    });
    host.append(button);
  }
}

/** Mark the selected step. Every one is on screen, so nothing has to scroll. */
function syncModelHours() {
  const host = $('model-hours');
  if (!host) return;
  // The list is rebuilt when the tab changes, so a stale one here means the
  // steps belong to the other kind of tab and the labels would lie.
  if (host.children.length !== modelMaxStep() + 1) buildModelHours();
  for (const button of host.children) {
    const step = Number(button.dataset.step);
    const on = step === modelStep;
    const state = modelStepState(step);
    // Relabelled here rather than only at build time, so a language switch
    // reaches "now" without tearing the grid down and rebuilding it.
    button.textContent = stepLabel(step);
    button.title = state === 'failed' ? `${stepTitle(step)}: ${T('model.stepFailed')}` : stepTitle(step);
    button.classList.toggle('active', on);
    button.setAttribute('aria-pressed', String(on));
    // Grey, and not to be picked, until its field is in (2026-12-13); one
    // that did not load can be clicked to try again.
    const waiting = !on && (state === 'waiting' || state === 'loading');
    button.disabled = waiting;
    button.classList.toggle('is-waiting', waiting);
    button.classList.toggle('is-failed', state === 'failed');
  }
}

/** Where a step's field is: 'waiting', 'loading', 'ready' or 'failed'.
    Pollen pictures (and a page without fieldlayer.js) load as they are
    asked for, so every step counts as ready there. */
function modelStepState(step) {
  return drawsField() && modelSteps ? modelSteps.state(step) : 'ready';
}

/* The hours load in the background (2026-12-13), in this order:
     1. the hour on show (updateModel asks for it first and paints it);
     2. the others, nearest to it first, the later one first at the same
        distance (playing goes forward), two at a time (FW_FIELD.steps);
     3. each step's button un-greys as its field arrives.
   Picking or playing a step moves the centre; a new model, parameter or run
   (a different set of addresses) cancels the queue and starts a new one. */
function loadModelSteps(step) {
  const urls = [];
  for (let s = 0; s <= modelMaxStep(); s++) urls.push(modelFieldUrl(s));
  const key = urls.join(' ');
  if (modelSteps && modelSteps.key === key) {
    modelSteps.from(step);
    return;
  }
  if (modelSteps) modelSteps.cancel();
  modelSteps = FW_FIELD.steps(urls, { first: step, onChange: syncModelHours });
  modelSteps.key = key;
  syncModelHours();
}

function stopModelSteps() {
  if (modelSteps) modelSteps.cancel();
  modelSteps = null;
}

function toggleModelPlay() {
  if (modelPlaying) stopModelPlay();
  else startModelPlay();
}

function startModelPlay() {
  if (!modelInfo) return;
  modelPlaying = true;
  syncModelPlay();
  advanceModel();
}

function stopModelPlay() {
  modelPlaying = false;
  clearTimeout(modelTimer);
  modelTimer = null;
  syncModelPlay();
}

function advanceModel() {
  const next = nextModelStep(modelStep);
  if (next === null) {
    // Caught up with what has loaded: wait at the edge, then go on.
    clearTimeout(modelTimer);
    if (modelPlaying) modelTimer = setTimeout(advanceModel, MODEL_WAIT_MS);
    return;
  }
  modelStep = next;
  modelFrameAt = performance.now();
  updateModel();
}

/** The step after `from` that playing shows next: the next one loaded,
    passing over any that failed, round to the start after the last (it
    loops). null while the next one is still loading. */
function nextModelStep(from) {
  const count = modelMaxStep() + 1;
  for (let n = 1; n <= count; n++) {
    const step = (from + n) % count;
    const state = modelStepState(step);
    if (state === 'ready') return step;
    if (state !== 'failed') return null;
  }
  return null;
}

/** Called when a frame has arrived (or given up): queue the next one. */
function scheduleModelFrame() {
  if (!modelPlaying) return;
  clearTimeout(modelTimer);
  // Counted from when the step was asked for, so the painting is inside the
  // frame's time, not added to it: 2× is twice as quick, not a bit quicker.
  const left = MODEL_FRAME_MS / modelSpeed - (performance.now() - modelFrameAt);
  modelTimer = setTimeout(advanceModel, Math.max(0, left));
}

function onModelFrame() {
  if (modelMeter) modelMeter.settle();
  modelFailedStep = null;
  scheduleModelFrame();
}

function onModelFrameFailed() {
  if (modelMeter) modelMeter.settle();
  console.warn('EFW: model image failed for +%dh', modelStep);

  if (modelPlaying) {
    scheduleModelFrame(); // the animation moves on; one gap is not a failure
    return;
  }

  // Standing still on a broken frame used to look like nothing was happening
  // at all. Say so, and give it one more go -- these are usually a DWD hiccup.
  text($('model-status'), T('model.unavailable'));
  if (modelFailedStep === modelStep) return;
  modelFailedStep = modelStep;
  setTimeout(() => {
    if (!modelPlaying && modelFailedStep === modelStep) updateModel();
  }, 4000);
}

/* Play and pause as small drawings, the same on the maps and the desk
   (deskmaps.js, furcaster.html). */
function playIcon(playing) {
  return playing
    ? '<svg viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false" style="display:block;margin:auto"><rect x="3.4" y="2.6" width="3.3" height="10.8" rx="0.8" fill="currentColor"/><rect x="9.3" y="2.6" width="3.3" height="10.8" rx="0.8" fill="currentColor"/></svg>'
    : '<svg viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false" style="display:block;margin:auto"><path d="M4.5 2.6v10.8L13.2 8z" fill="currentColor"/></svg>';
}

function syncModelPlay() {
  const button = $('model-play');
  if (!button) return;
  // Drawn, not typed: iOS shows the pause character as a coloured emoji.
  button.innerHTML = playIcon(modelPlaying);
  button.classList.toggle('is-playing', modelPlaying);
  button.setAttribute('aria-pressed', String(modelPlaying));
  button.setAttribute('aria-label', T(modelPlaying ? 'model.pause' : 'model.play'));
  button.title = T(modelPlaying ? 'model.pause' : 'model.play');
  const speed = $('model-speed');
  if (speed) {
    speed.textContent = `${modelSpeed}\u00d7`;
    speed.setAttribute('aria-label', T('model.speed', { n: modelSpeed }));
    speed.title = T('model.speed', { n: modelSpeed });
  }
}

/** 1× / 2× beside the play button (2026-12-13): it changes the pace of
    playing, now or the next time. Built here, so the markup stays as it is. */
function addModelSpeed() {
  if ($('model-speed') || !$('model-play')) return;
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'speed';
  button.id = 'model-speed';
  button.addEventListener('click', () => {
    modelSpeed = modelSpeed === 1 ? 2 : 1;
    syncModelPlay();
  });
  $('model-play').after(button);
}

/* No maps switched on (2026-11-29): say so, and who to ask, instead of
   asking for a cloud map that is not there. */
function showMapsEmpty() {
  const empty = !modelParams().length;
  // The model card, not the radar's: both are .map-card.
  const card = $('model-map') ? $('model-map').closest('.map-card') : null;
  if (card) card.classList.toggle('is-empty', empty);
  if ($('maps-empty')) $('maps-empty').hidden = !empty;
  if ($('maps-empty-pollen')) $('maps-empty-pollen').hidden = !(empty && modelInfo && modelInfo.pollen);
  return empty;
}

function updateModel() {
  if (!modelInfo) return;
  if (showMapsEmpty()) {
    text($('model-status'), '');
    return;
  }
  if (!modelParams().includes(modelParam)) modelParam = modelParams()[0];
  // "Lines" only where the map on show has lines (2026-11-29).
  const linesSwitch = document.querySelector('#map-switches .map-lines');
  if (linesSwitch) linesSwitch.hidden = isPollen() || !dig(modelInfo, 'kinds', modelParam, 'contours');

  const step = modelStep;
  syncModelHours();

  for (const button of $('model-tabs').querySelectorAll('[data-param]')) {
    button.classList.toggle('active', button.dataset.param === modelParam);
  }

  ensureModelMap();

  // A species out of its season has no file behind it at all, so asking for one
  // would be a guaranteed 404. Say which months it does cover instead.
  if (pollenOffSeason()) {
    stopModelPlay();
    if (modelOverlay) {
      if (modelMap) modelMap.removeLayer(modelOverlay);
      modelOverlay = null;
      modelBounds = null;
    }
    const meta = pollenMeta();
    const asDate = (iso) => EFW_I18N.dateOnly(EFW_I18N.dayStart(iso), { month: 'long' });
    text(
      $('model-status'),
      T('pollen.notInSeason', {
        species: T(`pollen.${pollenSpecies()}`),
        start: asDate(meta.season.start),
        end: asDate(meta.season.end),
      })
    );
    renderModelLegend();
    return;
  }

  const url = modelImageUrl(step);
  const box = modelViewBox();
  const bounds = box && [
    [box.min_lat, box.min_lon],
    [box.max_lat, box.max_lon],
  ];

  if (modelField) {
    modelField.unitF(EFW_I18N.getUnit() === 'F');
    modelField.lines(mapLines);
    modelField.ground(mapGround());
  }
  if (drawsField() && modelField) {
    // The page paints the numbers itself; the picture steps aside.
    if (modelOverlay) {
      modelMap.removeLayer(modelOverlay);
      modelOverlay = null;
    }
    // A regional model ends inside the box (ICON-D2 west of Paris).
    const partly = dig(mapModelInfo(), 'covers') === 'part';
    if (bounds) modelFence.box(bounds, partly);
    modelBounds = bounds;
    if (modelMeter) modelMeter.expect();
    const wanted = modelFieldUrl(step);
    modelField.show(wanted).then((field) => {
      if (partly && drawsField() && wanted === modelFieldUrl(modelStep)) modelFence.field(field);
      onModelFrame();
    }, onModelFrameFailed);
    // Then the other hours behind it, nearest first (loadModelSteps).
    loadModelSteps(step);
  } else if (modelField) {
    stopModelSteps();
    modelField.clear();
  }

  if (drawsField() && modelField) {
    // drawn above
  } else if (modelOverlay) {
    if (modelMeter) modelMeter.expect();
    // The pollen grid covers Germany only, so it hangs on a different rectangle
    // from the ICON fields. Moving the image without moving its frame would
    // stretch one model's field across the other's ground.
    if (bounds && String(bounds) !== String(modelBounds)) {
      modelOverlay.setBounds(bounds);
      modelFence.box(bounds);
    }
    modelOverlay.setUrl(url);
  } else if (modelMap && bounds) {
    if (modelMeter) modelMeter.expect();
    modelFence.box(bounds);
    modelOverlay = L.imageOverlay(url, bounds, {
      opacity: 0.75,
      interactive: false,
      // Under the borders drawn on top (fieldlayer.js), when there are any.
      pane: modelField && mapGround() ? 'fwfield' : 'overlayPane',
    }).addTo(modelMap);
    modelOverlay.on('load', onModelFrame);
    // A step DWD has not published yet answers 502. Say so, and when playing
    // skip on to the next one rather than stalling the animation there.
    modelOverlay.on('error', onModelFrameFailed);
  }
  modelBounds = bounds;

  // Belt and braces: neither event is guaranteed to fire for every URL.
  if (modelPlaying) {
    clearTimeout(modelTimer);
    modelTimer = setTimeout(advanceModel, MODEL_FRAME_TIMEOUT_MS);
  }

  // The pollen run is a bare date, so it is read as local noon; a model run is
  // a full timestamp and keeps its hour. A map's hour is named by the API.
  const run = modelRun() ? (isPollen() ? EFW_I18N.dayStart(modelRun()) : new Date(modelRun())) : null;
  const valid = isPollen()
    ? run && new Date(run.getTime() + step * modelStepHours() * 3600 * 1000)
    : mapTimes()[step] || null;
  // A daily mean names a day and nothing finer; an hourly field names the hour.
  const stamp = isPollen() ? EFW_I18N.dateOnly : EFW_I18N.dateTime;
  text(
    $('model-status'),
    run && valid
      ? isPollen()
        ? T('model.validFor', {
            run: stamp(run, { day: 'numeric', month: 'short' }),
            valid: stamp(valid, { weekday: 'short' }),
          })
        : // "ICON-D2 12Z 28 Nov run, valid Sat 17:00 (T+5)": the lead time
          // counts from the run, as on any chart.
          T('maps.runValid', {
            model: window.FW_MAPPICK && mapModelInfo() ? FW_MAPPICK.shortName(mapModelInfo()) : dig(mapModelInfo(), 'name') || '',
            run: runZ(run),
            valid: stamp(valid, { weekday: 'short' }),
            lead: Math.round((valid.getTime() - run.getTime()) / 3600000),
          })
      : ''
  );

  // The key describes the field, not the step: rebuilding it on every frame of
  // the animation would be churn for nothing.
  if (legendParam !== modelParam + pollenSpecies() + mapModel) renderModelLegend();
}

let legendParam = null; // which field the key on screen describes

function renderModelLegend() {
  const host = $('model-legend');
  const meta = modelMeta();
  // Nothing to describe yet -- this runs once on the first payload, before
  // /api/model has answered. Leave the key alone rather than blanking it, and
  // leave legendParam unset so updateModel still builds it when the data lands.
  if (!host || !meta) return;

  legendParam = modelParam + pollenSpecies() + mapModel;
  host.innerHTML = '';

  if (isPollen()) {
    // Out of season there is no field and so no scale, but the caveat below
    // still belongs on screen -- it is about the product, not about today.
    if (meta && !pollenOffSeason()) {
      host.append(scaleRow(T(`pollen.${pollenSpecies()}`), meta, false));
    }
    const note = document.createElement('div');
    note.className = 'note';
    note.textContent = `${T('pollen.source')} ${T('pollen.caveat')}`;
    host.append(note);
    return;
  }

  host.append(scaleRow(T(`model.${modelParam}`), meta, TEMP_KINDS.includes(modelParam)));

  // Clouds carry rain on top, so that overlay needs its own scale.
  if (meta.overlay) {
    host.append(scaleRow(T('model.rain'), meta.overlay, false));
  }

  if (meta.arrows) {
    const note = document.createElement('div');
    note.className = 'note';
    note.innerHTML = `<span class="arrow">→</span> ${T('model.windNote')}`;
    host.append(note);
  }

  // What the map shows, and whose model it is.
  const model = mapModelInfo();
  const about = [T(`maps.note.${modelParam}`), mapLines && meta.contours ? T('maps.linesNote') : '']
    .filter((part) => part && part.indexOf('maps.') !== 0)
    .join(' ');
  const credit = model ? [model.attribution, model.note].filter(Boolean).join('. ') : '';
  if (about || credit) {
    const note = document.createElement('div');
    note.className = 'note';
    note.textContent = [about, credit].filter(Boolean).join(' ');
    host.append(note);
  }
}

/** How many values fit along a scale before they start colliding. */
function labelStride(count, width) {
  const perLabel = 30; // room for a number like "-10" and a gap
  return Math.max(1, Math.ceil(perLabel / Math.max(1, width / count)));
}

/**
 * One scale under the map.
 *
 * The field is drawn in steps, so the key is drawn in the same steps: a block
 * per band, and the numbers on the boundaries between them. A single smooth
 * ramp could only ever be honest about its two ends, which is what made the old
 * one unreadable -- there was no way to tell 12 °C from 18 °C on it.
 */
function scaleRow(name, meta, isTemperature) {
  const row = document.createElement('div');
  row.className = 'row';

  // The unit is named once, beside the field, rather than on every number
  // along the scale -- repeated, they were wide enough to collide at the end.
  const inches = meta.unit === 'mm/h' && EFW_I18N.getRain() === 'in';
  const unit = isTemperature ? `°${EFW_I18N.getUnit()}` : inches ? 'in/h' : meta.unit;
  const label = document.createElement('span');
  label.className = 'name';
  label.textContent = `${name} (${unit})`;

  const bar = document.createElement('div');
  bar.className = 'bar';

  const number = (v) => (isTemperature ? EFW_I18N.tempShort(v).replace('°', '') : inches ? inchMark(v) : String(v));
  const full = (v) => (isTemperature ? EFW_I18N.temp(v, 0) : inches ? `${inchMark(v)} in/h` : `${v} ${meta.unit}`);

  if (meta.bands && meta.bands.length) {
    const swatches = document.createElement('div');
    swatches.className = 'swatches';
    for (const band of meta.bands) {
      const cell = document.createElement('span');
      cell.style.background = band.color;
      // A band with no upper edge (the top pollen level) reads as "at or above",
      // rather than borrowing a ceiling the data does not have.
      const range =
        band.to === null || band.to === undefined
          ? `≥ ${full(band.from)}`
          : `${full(band.from)}–${full(band.to)}`;
      cell.title = band.label && (band.from === null || band.from === undefined) ? band.label : band.label ? `${band.label} — ${range}` : range;
      swatches.append(cell);
    }
    bar.append(
      swatches,
      meta.bands[0].label ? cellMarks(meta.bands) : edgeMarks(meta.bands, number)
    );
  } else {
    // Rain is the exception: its ramp is square-rooted, so it stays a gradient
    // with the ticks sitting where those rates actually fall on it.
    const stops = meta.ramp.map(([at, color]) => `${color} ${(at * 100).toFixed(0)}%`);
    const scale = document.createElement('span');
    scale.className = 'scale';
    scale.style.background = `linear-gradient(to right, ${stops.join(', ')})`;
    bar.append(scale, tickMarks((meta.ticks || []).map((tick) => (inches ? { at: tick.at, value: inchMark(tick.value) } : tick))));
  }

  row.append(label, bar);
  return row;
}

/** A rate on a scale in inches: as many decimals as it needs, no more. */
function inchMark(mm) {
  if (!isNum(mm)) return mm;
  const inches = mm / 25.4;
  return String(Number(inches.toFixed(inches < 0.1 ? 3 : 2)));
}

/** A name centred under each block -- "1/8" … "8/8" for the cloud eighths. */
function cellMarks(bands) {
  const marks = document.createElement('div');
  marks.className = 'marks cells';
  for (const band of bands) {
    const mark = document.createElement('span');
    mark.textContent = band.label;
    marks.append(mark);
  }
  return marks;
}

/** Numbers on the boundaries between blocks, thinned until they fit. */
function edgeMarks(bands, value) {
  const marks = document.createElement('div');
  marks.className = 'marks';

  const edges = [...bands.map((band) => band.from), bands[bands.length - 1].to];
  const last = edges.length - 1;
  // Measured against the card: the bar itself has no width until it is in the
  // document, and this only has to decide how many numbers to draw.
  const room = Math.max(140, (dig($('model-legend'), 'clientWidth') || 420) - 122); // less the name
  const stride = labelStride(bands.length, room);

  const wanted = new Set();
  for (let index = 0; index <= last; index += stride) wanted.add(index);
  // The end of the scale always gets its number, and whatever falls less than
  // a full stride short of it gives way -- otherwise the two run together.
  const previous = last - (last % stride || stride);
  if (last - previous < stride) wanted.delete(previous);
  wanted.add(last);
  // An open top band (CAPE, pollen) has no number at its end: "null" was
  // printed there (2026-11-29). Its lower edge says enough.
  if (edges[last] === null || edges[last] === undefined) {
    wanted.delete(last);
    wanted.add(last - 1);
  }

  for (const index of [...wanted].sort((a, b) => a - b)) {
    const mark = document.createElement('span');
    mark.className = index === 0 ? 'first' : index === last ? 'last' : '';
    mark.style.left = `${(index / last) * 100}%`;
    mark.textContent = value(edges[index]);
    marks.append(mark);
  }
  return marks;
}

/** Ticks at their own positions along a gradient. */
function tickMarks(ticks) {
  const marks = document.createElement('div');
  marks.className = 'marks';
  ticks.forEach((tick, index) => {
    const mark = document.createElement('span');
    mark.className = index === 0 ? 'first' : index === ticks.length - 1 ? 'last' : '';
    mark.style.left = `${tick.at * 100}%`;
    mark.textContent = String(tick.value);
    marks.append(mark);
  });
  return marks;
}

/* ------------------------------------------------- site load & the notices */

/* The server puts its load on every /api/ response, so knowing that the site is
   busy costs no request of its own. Held here so a language switch can redraw
   the notice without waiting for the next refresh. */
let siteLoad = 'normal';

function readSiteLoad(response) {
  const level = response.headers.get('X-Site-Load');
  // Absent when the operator turned counting off, or when a proxy strips it.
  siteLoad = level === 'busy' || level === 'crowded' ? level : 'normal';
  renderLoadNotice();
}

function renderLoadNotice() {
  const box = $('load-notice');
  if (!box) return;
  box.hidden = siteLoad === 'normal';
  box.classList.toggle('crowded', siteLoad === 'crowded');
  if (!box.hidden) text(box, T(`load.${siteLoad}`));
}

/* ------------------------------------------------------------------ event */

/* The event this page is for -- its partner card, its status, and which of
   the page's cards have anything to show. Everything here comes from the
   `event` block /api/summary adds for /e/<slug> (app/events.py). */

let suitPicker = null;

/** date -> {role, number} for the event's days, travel days included. */
function eventDays(data) {
  const map = new Map();
  for (const day of dig(data, 'event', 'days') || []) map.set(day.date, day);
  return map;
}

function roleLabel(day) {
  if (!day) return '';
  if (day.role === 'arrival') return T('role.arrival');
  if (day.role === 'departure') return T('role.departure');
  return T('role.day', { n: day.number });
}

function suitParts(data) {
  return dig(data, 'profile', 'parts') || FW_SUIT.get();
}

/** The event card, the status card and which blocks show. Returns what the
    rest of render() may draw: {forecast, live}. */
/* Forecast and Crystal ball are pages of their own (2026-11-24), entries in
   the event's menu since 2026-12-13. Whichever has nothing to show is grey;
   the first load opens the one that has, the crystal ball first for an event
   whose real dates are far. */
let tabPicked = false; // set once the page chose for the reader, or they did

let lastTabs = null; // the arguments of the last syncTabs, for resyncTabs

/** Again with what is known now (the map offer arrives after the forecast). */
function resyncTabs() {
  if (lastTabs) syncTabs(lastTabs[0], lastTabs[1], lastTabs[2]);
}

/** The event's menu (index.html, .ev-menu): grey out an entry that has
    nothing to show, with why on it. Its words follow the language. */
function syncTabs(event, forecastAvail, crystalAvail) {
  lastTabs = [event, forecastAvail, crystalAvail];
  const menu = $('ev-menu');
  if (menu) menu.setAttribute('aria-label', T('ev.menu'));
  const opens = event.opens_at
    ? new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ day: 'numeric', month: 'short' }))
    : '';
  const why = {
    home: forecastAvail ? '' : (event.status === 'past' ? T('ev.pastTitle') : event.status === 'restricted' ? T('ev.restrictedTab') : opens ? T('ev.tabOpens', { date: opens }) : T('ev.unavailableTitle')),
    crystal: crystalAvail ? '' : T('ev.tabNoCrystal'),
    // The admin chooses which maps the public sees (2026-11-25).
    radar: mapsOffer && mapsOffer.radar === false
      ? T('maps.notOffered')
      : (latest && latest.radar && Array.isArray(latest.radar.sources) && !latest.radar.sources.length ? T(latest.radar.low_spec ? 'radar.lowSpec' : 'radar.none') : ''),
    // Low spec mode (app/switches.py, 2026-12-21): off on purpose, said so.
    maps: mapsOffered() ? '' : T(mapsOffer && mapsOffer.restricted ? 'maps.restricted' : mapsOffer && mapsOffer.low_spec ? 'maps.lowSpec' : 'maps.notOffered'),
  };
  for (const link of document.querySelectorAll('.ev-menu [data-page-link]')) {
    const name = link.dataset.pageLink;
    const off = Boolean(why[name]);
    link.classList.toggle('is-off', off);
    if (off) {
      link.setAttribute('aria-disabled', 'true');
      link.title = why[name];
    } else {
      link.removeAttribute('aria-disabled');
      link.removeAttribute('title');
    }
    // More than 30 days ahead the crystal ball is the climate, in its
    // orange, and the menu's own climate entry steps aside for it.
    const climate = name === 'crystal' && !off && Boolean(window.FW_LONGRANGE && FW_LONGRANGE.isClimate(event));
    if (name === 'crystal') {
      link.classList.toggle('is-climate', climate);
      const other = $('ev-menu-climate');
      if (other) other.hidden = climate || !EVENT_SLUG;
    }
    link.querySelector('.tab-name').textContent = climate
      ? FW_LONGRANGE.L('lr.title.super_crystal_ball')
      : T(PAGE_NAMES[name]);
    // Under a grey entry, why it is grey (the wide menu shows it).
    const sub = link.querySelector('.tab-sub');
    sub.textContent = off ? why[name] : '';
    // The closed Forecast tab counts down to its opening (2026-11-28).
    const opensAt = name === 'home' && off && event.status !== 'past' && window.FW_LONGRANGE && FW_LONGRANGE.opensAt(event);
    if (opensAt) {
      FW_LONGRANGE.countTo(sub, opensAt, 'lr.opensShortIn', 'lr.opensShortSoon');
      link.title = sub.textContent;
      link.classList.add('is-opening');
    } else {
      delete sub.dataset.until;
      link.classList.remove('is-opening');
    }
  }
  fitMenu();
}

function renderEvent(data) {
  const event = data.event || {};
  const statusCard = $('event-status');
  const daysCard = $('days-card');

  const status = event.status || 'live';
  // A sample shown as a preview whose real dates are far away: its outlook
  // for those dates comes first, today's weather there only on request.
  const lrReady = Boolean(window.FW_LONGRANGE && FW_LONGRANGE.shows(event.long_range));
  const held = false; // the preview no longer hides the forecast: it is a tab
  const forecast = ['live', 'forecast', 'partial'].indexOf(status) !== -1 || !event.slug;
  const crystalAvail = Boolean(event.slug) && lrReady;
  syncTabs(event, forecast, crystalAvail);
  // The first load opens a tab that has something; for a far event shown
  // as a sample, the crystal ball for its real dates.
  if (!tabPicked && event.slug) {
    tabPicked = true;
    const crystalFirst = window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event);
    if (page === 'home' && crystalAvail && (!forecast || crystalFirst)) goPage('crystal', true);
    else if (page === 'crystal' && !crystalAvail && forecast) goPage('home', true);
  }
  const startsIn = event.start ? new Date(event.start).getTime() - Date.now() : 0;
  const live = !event.slug || status === 'live' || (forecast && startsIn < 24 * 3600 * 1000);

  // The index's own name follows the suit: a fursuiting index for anyone in
  // one, an outdoor index for everybody else.
  text($('fsi-heading'), FW_SUIT.indexName(suitParts(data)));

  // The event in the header: its logo, a mark if it is made up, its website.
  // Its own words and its other links wait, closed, at the foot of the page.
  const partner = event.partner || {};
  const logoLink = $('ev-logo-link');
  // No logo of its own: no dashed stand-in beside the name (2026-12-21).
  const ownLogo = partner.logo && !/(^|\/)placeholder\.svg$/.test(partner.logo);
  if (logoLink) logoLink.hidden = !event.slug || !ownLogo;
  if (event.slug && ownLogo) {
    $('ev-logo').src = partner.logo;
    // The logo leads to the forecast, from the radar and the maps too.
    logoLink.href = `/e/${event.slug}`;
  }
  // Its cover photo across the top, cropped to a strip at the point the
  // admin chose, with the photographer's credit.
  // Uploads under 1600 x 400 px are refused now (app/images.py MIN_SIZE), but
  // covers stored before that can be small and show blurred across the page.
  // Such a photo is left out and the header keeps its plain no-cover form; the
  // figure stays hidden until the photo has loaded and passed the check, so
  // nothing blurred flashes up first.
  const cover = $('ev-cover');
  if (cover) {
    const photo = event.cover && event.cover.image;
    const showCover = (yes) => {
      cover.hidden = !yes;
      document.body.classList.toggle('has-cover', yes);
      queueFit();
    };
    if (!photo) showCover(false);
    else {
      const img = $('ev-cover-img');
      const check = () => showCover(img.naturalWidth >= 1600 && img.naturalHeight >= 400);
      img.style.objectPosition = `50% ${event.cover.focus !== undefined ? event.cover.focus : 50}%`;
      const credit = $('ev-cover-credit');
      credit.hidden = !event.cover.credit;
      credit.textContent = event.cover.credit || '';
      if (img.getAttribute('src') !== photo) {
        showCover(false);
        img.onload = check;
        img.onerror = () => showCover(false);
        img.src = photo;
      } else if (img.complete) check();
    }
  }
  const badges = $('ev-badges');
  const opensOn = event.opens_at
    ? new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ day: 'numeric', month: 'long', year: 'numeric' }))
    : '';
  if (badges) {
    badges.innerHTML = '';
    badges.hidden = !event.sample;
    if (event.sample) {
      const badge = document.createElement('span');
      badge.className = 'ov-badge is-sample';
      badge.textContent = T('ov.sample');
      badges.append(badge);
    }
  }
  // The website as an icon beside the name (2026-12-07).
  const site = $('ev-site');
  if (site) {
    const ok = /^https?:\/\//.test(event.website || '');
    site.hidden = !ok;
    if (ok) {
      site.href = event.website;
      site.title = T('ov.website');
      site.setAttribute('aria-label', T('ov.website'));
    }
  }
  const suitBar = $('suit-bar');
  if (suitBar) suitBar.hidden = !event.slug;

  // Why there is nothing to forecast, when there is not.
  let title = '';
  let body = '';
  if (status === 'locked') {
    title = T('ev.lockedTitle');
    const opens = new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({
      weekday: 'short', day: 'numeric', month: 'long', year: 'numeric',
    }));
    body = T('ev.lockedBody', { event: event.short_name || event.name, days: event.access_days || 14, date: opens });
  } else if (status === 'past') {
    title = T('ev.pastTitle');
    body = T('ev.pastBody');
  } else if (status === 'unavailable') {
    title = T('ev.unavailableTitle');
    body = T('ev.unavailableBody');
  } else if (status === 'restricted') {
    // The country's weather law keeps forecasts to its own service
    // (app/worldwarn/policy.py): its words, and the way there.
    title = T('ev.restrictedTitle');
    body = T('ev.restrictedBody', { issuer: (event.forecast_policy || {}).issuer || '' });
  } else if (status === 'longrange') {
    title = T('ev.longrangeTitle');
    body = T('ev.longrangeBody', { days: event.access_days || 14 });
  }
  if (statusCard) {
    statusCard.hidden = !title;
    statusCard.dataset.status = status;
    text($('ev-status-title'), title);
    text($('ev-status-body'), body);
    const dates = $('ev-status-dates');
    dates.innerHTML = '';
    // When the hourly forecast opens, counted down live (2026-11-28).
    if ((status === 'longrange' || status === 'locked') && window.FW_LONGRANGE && FW_LONGRANGE.opensAt(event)) {
      dates.append(FW_LONGRANGE.opensLine(event, 'is-status'));
    }
    if (status === 'longrange') dates.append(longRangeDays(event.days || []));
    const home = (event.forecast_policy || {}).forecast_home;
    if (status === 'restricted' && /^https:\/\//.test(home || '')) {
      const go = document.createElement('a');
      go.className = 'ev-status-link';
      go.href = home;
      go.rel = 'noopener';
      go.target = '_blank';
      go.textContent = T('ev.restrictedLink', { issuer: event.forecast_policy.issuer || '' });
      dates.append(go);
    }
  }
  // Days too far ahead for the hourly forecast: the long-range outlook
  // (static/longrange.js), for a locked event all of its days.
  // For a sample: only while the preview is not on show (lr-card), and with
  // a button to show it.
  // The Crystal ball tab: the summary in the front page's slots, then the
  // weeks, the sources and the big picture.
  const lrCard = $('lr-card');
  const lrSlots = $('lr-slots');
  if (lrCard && window.FW_LONGRANGE) {
    lrSlots.hidden = !crystalAvail || !FW_LONGRANGE.slots(lrSlots, event, data.bands, { easy: easyView });
    // No weeks and outlooks that far ahead, only the climate: its numbers and
    // its sources are the detailed view's.
    if (crystalAvail && FW_LONGRANGE.isClimate(event)) {
      lrCard.hidden = easyView || !FW_LONGRANGE.climateDetail(lrCard, event, FW_SUIT.token(FW_SUIT.get()));
    } else {
      lrCard.hidden = !crystalAvail || !FW_LONGRANGE.render(lrCard, event.long_range, data.bands, { event, detail: true, easy: easyView });
    }
  }
  const none = $('crystal-none');
  if (none) {
    none.hidden = crystalAvail || !event.slug;
    text($('crystal-none-title'), status === 'past' ? T('ev.pastTitle') : T('ev.tabNoCrystal'));
    text($('crystal-none-body'), status === 'past' ? T('ev.pastBody') : T('ev.noCrystalBody', { event: event.short_name || event.name || '' }));
  }
  // The forecast tab is only reached without a forecast when there is no
  // crystal ball either: then the status card says why.

  // The index card shows whenever there is a forecast (2026-11-29): days
  // before the event, its absence read as a glitch. The hourly card too
  // (2026-11-30): before the event it shows the event's first hours, then
  // the next 24 (render, hourWindow).
  const [fsiCard, nextCard] = ['fsi-card', 'forecast-card'].map($);
  if (fsiCard) fsiCard.hidden = !forecast;
  if (nextCard) nextCard.hidden = !forecast;
  // The toolbar is for the forecast and for the crystal ball or climate.
  const tools = $('ev-tools');
  if (tools) tools.hidden = !forecast && !crystalAvail;
  document.body.classList.toggle('no-forecast', !forecast);
  // What to bring left the forecast page on 2026-12-21 (the owner); its
  // card and row are gone from index.html, bring.js stays for the front page.
  // Two columns whenever the card is there to stand beside the days.
  const cols = document.querySelector('.ev-cols');
  if (cols) cols.classList.toggle('is-live', forecast);
  if (daysCard) daysCard.hidden = !forecast || !(data.daily || []).length;

  if (forecast && event.slug) renderEventSummary(data);
  renderMiniMaps(data, forecast);
  if (window.FW_FEEDBACK) FW_FEEDBACK.show(forecast && event.slug ? event.slug : null);
  renderJumps();
  return { forecast, live, held };
}

/* ---------- A phone (2026-11-30) ---------- */
/** The small maps under the index, once it is known which maps there are. */
function renderMiniMaps(data, forecast) {
  const host = $('mini-maps');
  if (!host || !window.FW_MINIMAPS) return;
  if (!forecast) {
    host.hidden = true;
    return;
  }
  // Under the days (index.html). The simple view hides them (easy.css), and
  // a hidden host is never scrolled into view, so nothing is fetched for it.
  FW_MINIMAPS.render(host, {
    data,
    offer: mapsOffer,
    paths: PAGE_PATHS,
    open: (name) => {
      goPage(name);
      window.scrollTo(0, 0);
    },
  });
}

const EV_PHONE = '(max-width: 759px)';
const phoneView = () => Boolean(window.matchMedia && matchMedia(EV_PHONE).matches);

/** Under the index on a phone: buttons down to the next 24 hours and the
    event's days, each only while its card is there. */
function renderJumps() {
  const nav = $('ev-jump');
  if (!nav) return;
  let any = false;
  for (const link of nav.querySelectorAll('[data-jump]')) {
    const target = $(link.dataset.jump);
    link.hidden = !target || target.hidden;
    if (!link.hidden) any = true;
  }
  nav.hidden = !any;
}

/** The days only a long-range outlook will cover, as small dashed boxes. */
function longRangeDays(days) {
  const list = document.createElement('span');
  list.className = 'ev-lr-days';
  for (const day of days) {
    if (day.source !== 'longrange') continue;
    const item = document.createElement('span');
    item.className = 'ev-lr-day';
    item.textContent = `${EFW_I18N.dayStart(day.date).toLocaleDateString(EFW_I18N.locale(), {
      weekday: 'short', day: 'numeric', month: 'short',
    })}${day.role === 'day' ? '' : ` · ${roleLabel(day)}`}`;
    list.append(item);
  }
  return list;
}

/** Around the day rows: the days not in range yet, and which models the
    forecast is made of. Each day speaks for itself; there is no average over
    the event. */
function renderEventSummary(data) {
  const event = data.event || {};

  const lr = $('ev-longrange');
  const pending = (event.days || []).filter((d) => d.source === 'longrange');
  // The outlook card shows these days once it has them; until then, a note.
  lr.hidden = !pending.length;
  lr.innerHTML = '';
  if (pending.length) {
    const head = document.createElement('b');
    head.textContent = `${T('ev.longrangeTitle')}: `;
    lr.append(head, document.createTextNode(T('ev.longrangeBody', { days: event.access_days || 14 })), longRangeDays(pending));
    // Their outlook is on the Crystal ball tab (2026-11-24).
    if (dig(event, 'long_range', 'available')) {
      const go = document.createElement('a');
      go.className = 'press is-small ev-to-crystal';
      go.href = PAGE_PATHS.crystal;
      go.textContent = T('nav.crystal');
      go.addEventListener('click', (e) => {
        e.preventDefault();
        goPage('crystal');
        window.scrollTo(0, 0);
      });
      lr.append(go);
    }
  }

  const station = $('ev-station');
  const parts = [];
  const sources = data.sources;
  if (sources && !sources.mosmix_only) {
    // A stitched forecast says which models it is made of, in order.
    const names = unique((sources.segments || []).map((s) => s.name));
    if (names.length) parts.push(T('ev.models', { models: names.join(T('ev.modelsThen')) }));
    const ensembles = unique((sources.probability || []).map((s) => s.name));
    if (ensembles.length) parts.push(T('ev.probabilityFrom', { models: ensembles.join(', ') }));
    // Say where Open-Meteo's filled-in hours begin, if the forecast uses any.
    const filled = (sources.segments || []).filter((s) => s.interpolated)[0];
    if (filled) {
      const when = EFW_I18N.dateTime(filled.from, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
      parts.push(T('ev.interpolatedFrom', { when }));
    }
  } else if (data.location && data.location.station_name) {
    parts.push(T('ev.station', { station: data.location.station_name }));
  }
  // Where "now" was measured, when it was not the forecast station itself:
  // a NOAA airport report or one of the instance's own stations.
  const observed = data.location && data.location.observed;
  const measuredNow = data.current && ['metar', 'own'].indexOf(data.current.source) !== -1;
  if (observed && measuredNow) {
    const source = observed.source === 'noaa' ? `NOAA, METAR ${observed.id}` : observed.label || observed.source;
    parts.push(observed.km !== null && observed.km !== undefined
      ? T('ev.observedAt', { station: observed.name, source, km: String(observed.km).replace('.', EFW_I18N.getLang() === 'de' ? ',' : '.') })
      : T('ev.observedAtNoKm', { station: observed.name, source }));
  }
  if (!event.warnings_scope && !event.warnings_issuer) parts.push(T('ev.noWarnings'));
  // A country whose weather law limits what this site may show (app/worldwarn/policy.py).
  if (event.forecast_policy && event.forecast_policy.note) parts.push(event.forecast_policy.note);
  text(station, parts.join(' '));
}

function unique(list) {
  const out = [];
  for (const item of list) if (item && out.indexOf(item) < 0) out.push(item);
  return out;
}

function initSuit() {
  const host = $('ev-suit-picker');
  // Three choices in a bar, like the info kiosk's; the full partial and
  // the parts one by one behind "Customise".
  if (host) suitPicker = FW_SUIT.mount(host, { compact: true, presets: ['none', 'partial', 'fullsuit'] });
  // "Customise" is a button of its own beside the presets (2026-11-24).
  const custom = host && host.querySelector('.suit-customise');
  const bar = $('suit-bar');
  let figure = null; // the outfit, opened under the row
  if (custom && bar) {
    custom.classList.add('suit-outfit-btn');
    const words = custom.textContent;
    custom.textContent = '';
    // The icon is a file (2026-11-30: the user draws one): any one-colour
    // drawing with a transparent ground, shown in the button's text colour.
    custom.insertAdjacentHTML('afterbegin', '<span class="outfit-icon" aria-hidden="true"></span>');
    custom.setAttribute('aria-label', words);
    custom.append(Object.assign(document.createElement('span'), { className: 'suit-customise-label', textContent: words }));
    custom.title = T('suit.outfit');
    bar.append(custom);
    // The figure opens under the row, over its full width.
    figure = host.querySelector('.suit-body, .suit-figure, [data-suit-body]');
  }
  // In the row over the page, with "Simple | Details" (clean round
  // 2026-12-13: the menu beside the page took the tabs); on a phone in the
  // detailed view as an icon. The figure goes along, under the row.
  const place = () => {
    const tabRow = $('ev-tabrow');
    if (!bar || !tabRow) return;
    tabRow.append(bar);
    if (figure) bar.after(figure);
  };
  place();
  FW_SUIT.onChange(() => load());
  // Turning a tablet: the phone look and the wide one swap.
  if (window.matchMedia) {
    const query = matchMedia(EV_PHONE);
    const again = () => {
      place();
      load();
    };
    if (query.addEventListener) query.addEventListener('change', again);
    else if (query.addListener) query.addListener(again);
  }
}

/* ------------------------------------------------------------- preferences */

function initPreferences() {
  for (const button of $('lang-switch').children) {
    button.addEventListener('click', () => {
      EFW_I18N.setLang(button.dataset.lang);
      syncToggles();
      // The menu's words at once: syncToggles put back each entry's plain
      // name, the crystal ball's "Climate" among them.
      resyncTabs();
      if (suitPicker) suitPicker.refresh();
      load(); // generated text comes from the API, so refetch in the new language
    });
  }

  // Units, clock and wind are conversions of what we already hold, so they
  // redraw rather than refetch.
  for (const [id, apply] of [
    ['unit-switch', (button) => EFW_I18N.setUnit(button.dataset.unit)],
    ['clock-switch', (button) => EFW_I18N.setClock(button.dataset.clock)],
    ['wind-switch', (button) => EFW_I18N.setWind(button.dataset.wind)],
    ['rain-switch', (button) => EFW_I18N.setRain(button.dataset.rain)],
  ]) {
    for (const button of $(id).children) {
      button.addEventListener('click', () => {
        apply(button);
        syncToggles();
        if (latest) render(latest);
      });
    }
  }
  syncToggles();
}

function syncToggles() {
  for (const button of $('lang-switch').children) {
    button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
  }
  for (const button of $('unit-switch').children) {
    button.classList.toggle('active', button.dataset.unit === EFW_I18N.getUnit());
  }
  for (const button of $('clock-switch').children) {
    button.classList.toggle('active', button.dataset.clock === EFW_I18N.getClock());
  }
  for (const button of $('wind-switch').children) {
    button.classList.toggle('active', button.dataset.wind === EFW_I18N.getWind());
  }
  for (const button of $('rain-switch').children) {
    button.classList.toggle('active', button.dataset.rain === EFW_I18N.getRain());
  }
  EFW_I18N.apply();
  renderLoadNotice(); // its text is set in JS, so apply() cannot reach it
}

/* ------------------------------------------------------------------- load */

function render(data) {
  if (data.bands) EFW.setBands(data.bands);
  EFW.setPlace(data.location); // the sun there decides the night's icons (chart.js)
  // Every time on the page on the place's clock: MFF in Chicago time, from
  // wherever it is read (2026-11-29).
  EFW_I18N.setZone(dig(data, 'event', 'timezone') || dig(data, 'location', 'timezone') || '');

  charts = [];
  conditionsByTime = new Map((data.fsi_series || []).map((entry) => [entry.time, entry]));
  subLabels = labelsFor(data);

  renderHeader(data);
  startClock(); // after setZone above: the con's time, not the reader's
  const phase = renderEvent(data);
  renderAllergy(data);
  attachMascot(data);
  renderWarnings(phase.held ? [] : data.warnings, data);
  renderFurcasterWarnings(data.furcaster_warnings || []);
  renderForecasts(data.furcaster_forecasts || [], data.furcaster_contacts || []);
  if (!phase.forecast) {
    if (window.FW_LOOK) FW_LOOK.clear();
    renderFooterMeta(data);
    return; // nothing to forecast yet, or any more: the status card says why
  }
  renderFSI(data);

  const timeline = $('timeline');
  const easyHours = $('easy-hours');
  const first = firstHours(data);
  const outlook = first || EFW.outlook(data.fsi_series, 24, PAST_CONTEXT_HOURS);
  renderHoursHeading(data, Boolean(first));
  timeline.hidden = easyView;
  if (easyHours) easyHours.hidden = !easyView;
  if (easyView && easyHours) {
    // Every hour still to come; before the event from its start.
    const from = first ? EFW.hourStart(data.event.start) : EFW.hourStart(Date.now());
    const known = (data.fsi_series || []).filter((entry) => EFW.hourStart(entry.time) >= from);
    const ahead = known.length ? known : first || [];
    renderEasyHours(easyHours, ahead, registerChart('timeline', easyHours, null, ahead));
    const parts = $('parts-grid');
    parts.innerHTML = '';
    parts.hidden = true;
  } else {
    EFW.renderStrip(timeline, outlook, {
      labelEvery: 2,
      emptyLabel: T('days.noData'),
      warnings: EFW.warningRanges(data.warnings).concat(EFW.furcasterRanges(data.furcaster_warnings)),
      icons: 'svg',
      tempLine: true,
      formatTemp: (t) => EFW_I18N.tempShort(t),
      // No panel of its own: a picked bar shows in the card beside it.
      ...registerChart('timeline', timeline, null, outlook),
    });
    renderParts($('parts-grid'), outlook, timeline);
  }

  renderLegend($('legend-strip'), !easyView);
  renderConditions();
  fitSideColumn();
  queueFit();
  if (easyView) renderEasyDays(conDaily(data), eventDays(data));
  else renderDays(conDaily(data), eventDays(data));
  renderLook(data);
  renderModelLegend();
  if (modelInfo) {
    // All of these carry generated text, so they follow the language.
    buildModelTabs();
    syncModelHours();
    syncModelPlay();
  }
  applySelection(); // a panel left open survives the five-minute refresh

  // The subtitle is for trouble only, and says *which* kind of "not live" this
  // is: the offline copy, a server that could not reach DWD, or data that has
  // simply not been refreshed in a while.
  const subtitle = $('subtitle');
  let notice = null;
  if (offlineCopyAt) {
    // The service worker handed us its saved copy, so this is certain rather
    // than inferred -- and the age is measured on one clock, this browser's.
    notice = T('app.offlineCopy', { when: EFW_I18N.time(offlineCopyAt) });
  } else if ((data.degraded || []).length) {
    // We reached the server; the server did not reach DWD, and has no older
    // copy of that source to fall back on either. See _collect in service.py.
    notice = T('app.sourceDown');
  } else if (Date.now() - new Date(data.generated_at).getTime() > STALE_AFTER_MS) {
    notice = T('app.stale', {
      when: EFW_I18N.dateTime(data.generated_at, { day: 'numeric', month: 'short' }),
    });
  }
  subtitle.hidden = !notice;
  subtitle.classList.toggle('stale', Boolean(notice));
  if (notice) text(subtitle, notice);

  renderFooterMeta(data);
}

function renderFooterMeta(data) {
  const tips = $('tips');
  const tipUrl = dig(data, 'site', 'tip_url');
  if (tips) {
    tips.hidden = !/^https?:\/\//.test(tipUrl || '');
    if (!tips.hidden) $('tips-link').href = tipUrl;
  }

  // Each fact its own piece, laid out with space between rather than strung
  // together with dots.
  const stamp = { day: '2-digit', month: '2-digit', year: 'numeric' };
  const meta = [T('footer.updated', { when: EFW_I18N.dateTime(data.generated_at, stamp) })];
  const sources = data.sources;
  if (sources && !sources.mosmix_only) {
    // One run per model in the chain, each once, in the order they are used.
    const seen = {};
    const runs = (sources.segments || []).concat(sources.probability || []);
    for (const seg of runs) {
      if (seen[seg.model]) continue;
      seen[seg.model] = true;
      // A DWD model answered through Open-Meteo until its native run is in.
      const via = seg.via === 'openmeteo' && seg.fallback_reason ? ` (${T('footer.viaOpenMeteo')})` : '';
      meta.push((seg.run
        ? T('footer.modelRun', { model: seg.name, when: EFW_I18N.dateTime(seg.run, stamp) })
        : T('footer.modelRunUnconfirmed', { model: seg.name })) + via);
    }
  } else if (data.forecast_issued) {
    meta.push(T('footer.mosmixRun', { when: EFW_I18N.dateTime(data.forecast_issued, stamp) }));
  }
  if ((data.degraded || []).length) {
    meta.push(`${T('footer.degraded', { sources: data.degraded.join(', ') })}`);
  }
  // Everyone whose data is on the page: DWD always, and whichever models the
  // forecast is stitched from. CC BY data has to be credited where it is shown.
  const credit = $('data-credit');
  if (credit && (data.credits || []).length) {
    credit.innerHTML = '';
    data.credits.forEach((c, i) => {
      if (i) credit.append(document.createTextNode('; '));
      const link = document.createElement('a');
      link.href = /^https?:\/\//.test(c.url || '') ? c.url : '#';
      link.rel = 'noopener';
      link.textContent = c.text + (c.licence && c.licence !== 'GeoNutzV' && c.text.indexOf(c.licence) < 0 ? ` (${c.licence})` : '');
      credit.append(link);
    });
  }
  const footer = $('footer-meta');
  if (footer) {
    footer.innerHTML = '';
    for (const line of meta) {
      const span = document.createElement('span');
      span.textContent = line;
      footer.append(span);
    }
  }
}

/** The event, the place and the map credit, all of which come from config.json. */
/** The forecast itself (evlook.js, 2026-12-20): the timetable, the columns or
    the meteogram. The cards under it (.ev-cols) are the detailed view's. */
function renderLook(data) {
  if (!window.FW_LOOK) return;
  FW_LOOK.render(data, {
    easy: easyView, DAY_PARTS, fullDay, hourEntry, skyFor, partSummary, dayName, eventDays, roleLabel,
    shownHour, mascotImage, clockPlace, suitParts, registerChart, pickHour, clearPick, pickedHour,
    note: previewNote(data),
  });
}

/** A sample shown before its own dates says so: its days are today's weather
    at the venue, not the con's (2026-12-21). Empty for anything else. */
function previewNote(data) {
  const event = data.event || {};
  if (!event.slug || !event.preview) return '';
  const opens = event.opens_at
    ? new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ day: 'numeric', month: 'long', year: 'numeric' }))
    : '';
  return T('ev.previewNote', { event: event.short_name || event.name || '', place: clockPlace(data), date: opens });
}

function renderHeader(data) {
  // The event's full name: the title is sized to the column, so a long name
  // gets smaller rather than wrapping.
  const event = data.event || {};
  const name = event.name || event.short_name || '';
  const heading = name || T('app.headingPlain');
  text($('title'), heading);
  pageTitle = event.short_name || heading;
  syncDocumentTitle();

  // No line of dates and address under the name any more (2026-12-07, the
  // user): the days say when, the maps say where.

  // Operator-written HTML from config.json, like the credit Leaflet shows.
  const credit = $('map-credit');
  if (credit) credit.innerHTML = groundFor(data).tiles.attribution || '';
}

/* ---------- The con's clock (round 4, 2026-12-13, the owner) ----------
   The time where the con is, ticking, so "Forecast for 16:00" has a "now"
   beside it and a reader in another time zone need not work it out. */

let clockTimer = null;

/** The place the clock names: the con's city, else the forecast's place. */
function clockPlace(data) {
  return dig(data, 'event', 'location', 'city') || dig(data, 'location', 'name') || '';
}

/** The clock, once: the time on the page's clock (render sets the con's zone,
    EFW_I18N.setZone) in the reader's 12 or 24 hours, and where that is. */
function renderClock() {
  const host = $('ev-clock');
  if (!host || !latest) return;
  const now = new Date();
  const time = $('ev-clock-time');
  time.textContent = EFW_I18N.time(now);
  time.dateTime = now.toISOString();
  const place = clockPlace(latest);
  text($('ev-clock-place'), place ? T('ev.clockPlace', { place }) : '');
  $('ev-clock-now').title = T('ev.clockTitle');
  // Same time here and there: a phone leaves it out, its own status bar says
  // it (easy.css, .is-same-time). Compared as shown, so in minutes.
  const wall = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };
  host.classList.toggle('is-same-time', now.toLocaleString('en-GB', { ...wall, weekday: 'short' }) === now.toLocaleString('en-GB', EFW_I18N.zoned({ ...wall, weekday: 'short' })));
  host.hidden = false;
}

/** Keeps the clock right: it is redrawn as each minute turns, not every
    second (whole minutes are all it shows). */
function startClock() {
  clearTimeout(clockTimer);
  renderClock();
  clockTimer = setTimeout(startClock, 60000 - (Date.now() % 60000) + 50);
}

/**
 * Where the card's badge ("Forecast for Sun 16:00") sits. In the simple view
 * it stands beside the clock in the header (round 4, the owner), so the hour
 * the forecast is for reads next to the time it is now. In the detailed view
 * it stays in the card, by the readings it dates and where a picked hour's
 * way back to now belongs. One element, moved, so renderIndexPanel keeps
 * writing to it wherever it is.
 */
function placeSourceBadge() {
  const badge = $('fsi-source');
  const clock = $('ev-clock');
  const lead = document.querySelector('#fsi-card .cond-lead');
  if (!badge || !clock || !lead) return;
  const home = easyView ? clock : lead;
  if (badge.parentElement !== home) home.append(badge);
}

/** The mascot, once, on the index panel -- unless config.json switched it off. */
function attachMascot(data) {
  const settings = data.site && data.site.mascot;
  if (settings && settings.enabled === false) {
    if (mascot) mascot.hide(true);
    return;
  }
  if (!mascot && window.EFW_MASCOT) mascot = EFW_MASCOT.attach($('fsi-card'));
}

async function load() {
  lastLoadAt = Date.now(); // an attempt, so a failure throttles the retry too
  try {
    const response = await EFW_LOADING.track(
      fetch(
        `/api/summary?lang=${EFW_I18N.getLang()}${eventQuery()}&suit=${encodeURIComponent(FW_SUIT.token(FW_SUIT.get()))}${allergyQuery()}`,
        { cache: 'no-store' }
      )
    );
    const storedAt = response.headers.get('X-EFW-Stored-At');
    offlineCopyAt = storedAt ? Number(storedAt) : null;
    // Before the status check: a 429 under a rush is precisely when the visitor
    // most deserves to be told the site is busy rather than broken. A copy out
    // of the cache carries how busy the site was then, which is not news.
    if (!offlineCopyAt) readSiteLoad(response);
    if (!response.ok) throw new Error(`server ${response.status}`);
    const data = await response.json();

    latest = data;

    // Unhide first: the charts measure themselves as they draw -- how sparsely
    // to place the icons, which range labels still fit -- and inside a hidden
    // <main> every one of those measurements comes back zero.
    $('main').hidden = false;
    $('error').hidden = true;
    const skeleton = $('skeleton');
    if (skeleton) skeleton.hidden = true; // the real thing has arrived
    render(data);
    // Which map pages this instance offers, for the tabs; cheap, and asked once.
    if (!mapsOffer) fetchMaps().catch(() => {});
    startPage(); // the maps of whichever page is open, and only those
  } catch (error) {
    console.error('EFW load failed', error);
    const box = $('error');
    box.hidden = false;
    text(box, `${T('app.error')}: ${error.message}. ${T('app.retry')}`);
    $('subtitle').hidden = false; // it only ever says something when it is bad news
    text($('subtitle'), T('app.offline'));
    // Keep the skeleton up: it says "still trying" where a blank page would
    // just look broken, and the error sits above it either way.
    const skeleton = $('skeleton');
    if (skeleton && !latest) skeleton.hidden = false;
  }
}

/* Bar widths, how sparsely the icons are drawn and which range labels still fit
   are all measured at render time, so a resize has to redraw rather than
   reflow. Debounced: a drag fires this continuously. */
let resizeTimer = null;
// The card's column is sticky only while it fits; opening its breakdown can
// change that. (A details element's toggle does not bubble.)
for (const fold of document.querySelectorAll('#fsi-card details')) {
  fold.addEventListener('toggle', fitSideColumn);
}

window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => latest && render(latest), 200);
});

/* The offline copy. Registered after load so it never competes with the first
   paint, and failure-tolerant: a private window, an older browser or a plain
   HTTP origin refuses service workers, and all that should cost is the offline
   copy rather than the page. See sw.js. */
function initOffline() {
  if (!('serviceWorker' in navigator)) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch((error) => {
      console.warn('EFW: offline copy unavailable', error);
    });
  });
}

/* A tab nobody is looking at does not need a forecast, and a few thousand
   phones in pockets polling every five minutes is traffic -- ours and DWD's --
   that buys nothing. It catches up the moment the tab comes back. */
function refreshIfDue() {
  // Against our own last attempt, not against the payload's timestamp: a device
  // clock that disagrees with the server's would otherwise decide the data is
  // from the future and never refresh again.
  if (document.hidden || Date.now() - lastLoadAt < REFRESH_MS) return;
  load();
}

/* ------------------------------------------------------------------ pages */

/* Overview, radar and model maps are one document with three addresses. The
   path picks the page; the links in the top bar switch without a reload, and
   back and forward work as they would between real pages. A page's maps start
   the first time it is shown -- so nobody reading the overview costs the
   server a single model image. To move a card to another page, change the
   data-page of the block it sits in (index.html). */
const PAGE_PATHS = {
  home: EVENT_BASE || '/',
  crystal: `${EVENT_BASE}/crystal`,
  radar: `${EVENT_BASE}/radar`,
  maps: `${EVENT_BASE}/maps`,
};
const PAGE_NAMES = { home: 'nav.home', crystal: 'nav.crystal', radar: 'nav.radar', maps: 'nav.maps' };

let page = pageFromPath(location.pathname);
let pageTitle = '';

function pageFromPath(path) {
  const clean = path.replace(/\/+$/, '') || '/';
  for (const name of Object.keys(PAGE_PATHS)) if (PAGE_PATHS[name] === clean) return name;
  return 'home';
}

function syncDocumentTitle() {
  const heading = pageTitle ? `${pageTitle} – Weatherfur` : T('app.headingPlain');
  document.title = page === 'home' ? heading : `${T(PAGE_NAMES[page])} – ${heading}`;
}

/** Change tab from a script (the first load's choice): replace the address. */
function goPage(name, replace) {
  if (name === page) return;
  const url = `${PAGE_PATHS[name]}${location.search}`;
  if (replace) history.replaceState({ page: name }, '', url);
  else history.pushState({ page: name }, '', url);
  showPage(name);
}

function showPage(name) {
  page = PAGE_PATHS[name] ? name : 'home';
  document.body.dataset.page = page;
  for (const block of document.querySelectorAll('[data-page]')) {
    block.hidden = block.dataset.page !== page;
  }
  for (const link of document.querySelectorAll('.ev-menu [data-page-link]')) {
    const on = link.dataset.pageLink === page;
    link.classList.toggle('active', on);
    if (on) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  fitMenu();
  revealMenuEntry();
  queueFit();
  syncDocumentTitle();
  startPage();
}

/* ---------- The menu on a phone (2026-12-26, the owner: it took too much
   room) ----------
   One line under the name: the entries that work here and fit, then "More"
   with the rest. The entry on show always stays in the line. */
const PHONE_MENU = window.matchMedia('(max-width: 759px)');
let menuEntries = null; // the entries in the order of index.html

/** An entry inside the closed "More" list has no place on the screen:
    what hangs from it hangs from the button instead. */
function menuStandIn(entry) {
  return entry.closest('#ev-more-list') ? $('ev-more') : entry;
}

function openMore(open) {
  const button = $('ev-more');
  const list = $('ev-more-list');
  if (!button || !list) return;
  list.hidden = !open;
  button.setAttribute('aria-expanded', String(open));
}

/** Shares the entries out between the line and the "More" list. */
function fitMenu() {
  const menu = $('ev-menu');
  const button = $('ev-more');
  const list = $('ev-more-list');
  if (!menu || !button || !list) return;
  if (!menuEntries) menuEntries = Array.from(menu.querySelectorAll('a'));
  if (!PHONE_MENU.matches) {
    // Only when there is something to put back: on a wide screen the allergy
    // ticks may stand open between two entries.
    if (list.firstElementChild) for (const link of menuEntries) menu.insertBefore(link, button);
    openMore(false);
    button.hidden = true;
    return;
  }
  const inLine = new Set(menuEntries.filter((link) => !link.classList.contains('is-off') || link.classList.contains('active')));
  const place = () => {
    for (const link of menuEntries) {
      if (inLine.has(link)) menu.insertBefore(link, button);
      else list.append(link);
    }
    button.hidden = !menuEntries.some((link) => !inLine.has(link) && !link.hidden);
  };
  // Measured with the list closed: open, it could widen the menu itself.
  const wasOpen = !list.hidden;
  list.hidden = true;
  place();
  for (const link of menuEntries.slice().reverse()) {
    if (menu.scrollWidth <= menu.clientWidth) break;
    if (!inLine.has(link) || link.hidden || link.classList.contains('active')) continue;
    inLine.delete(link);
    place();
  }
  openMore(wasOpen && !button.hidden);
}

function initMore() {
  const button = $('ev-more');
  const list = $('ev-more-list');
  if (!button || !list) return;
  button.addEventListener('click', () => openMore(list.hidden));
  // A click on an entry or anywhere else closes it; a grey entry only says why.
  document.addEventListener('click', (event) => {
    if (list.hidden || button.contains(event.target)) return;
    const link = event.target.closest && event.target.closest('a');
    if (list.contains(event.target) && !(link && !link.classList.contains('is-off'))) return;
    openMore(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || list.hidden) return;
    openMore(false);
    button.focus();
  });
  window.addEventListener('resize', fitMenu);
  // The words are wider or narrower once the site's own font is in.
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitMenu);
}

/** On a tablet the menu is a row wider than the screen: slide it so the
    entry on show is in view (the maps are past the edge). Only the row
    moves, never the page, so no scrollIntoView. */
function revealMenuEntry() {
  const menu = $('ev-menu');
  const active = menu && menu.querySelector('a.active');
  if (!active || menu.scrollWidth <= menu.clientWidth) return;
  const left = active.getBoundingClientRect().left - menu.getBoundingClientRect().left + menu.scrollLeft;
  const right = left + active.offsetWidth;
  if (left < menu.scrollLeft) menu.scrollLeft = left;
  else if (right > menu.scrollLeft + menu.clientWidth) menu.scrollLeft = right - menu.clientWidth;
}

/** Bring up whatever the page on show needs, once the data is in. */
function startPage() {
  if (page !== 'maps') stopModelPlay(); // nobody is watching it
  if (!latest) return;

  if (page === 'radar') {
    initMap(latest);
    // A map set up while hidden, or resized while away, has the wrong size.
    if (map) map.invalidateSize();
    refreshRadar();
  }
  if (page === 'maps') {
    if (modelMap) modelMap.invalidateSize();
    initModel(); // fetches /api/model the first time only
    updateModel();
  }
}

function initPages() {
  initMore();
  // The links name the event's own pages, so they work in a new tab too.
  for (const link of document.querySelectorAll('[data-page-link]')) {
    if (PAGE_PATHS[link.dataset.pageLink]) link.href = PAGE_PATHS[link.dataset.pageLink];
  }
  const display = $('display-link');
  if (display && EVENT_SLUG) {
    // The kiosk takes the reader's units along in its address (2026-11-28):
    // a board on another screen has none of this browser's settings.
    const kioskHref = () => {
      const q = new URLSearchParams({ event: EVENT_SLUG });
      if (EFW_I18N.getUnit() === 'F') q.set('units', 'F');
      if (EFW_I18N.getWind() !== 'kmh') q.set('wind', EFW_I18N.getWind());
      if (EFW_I18N.getClock() === '12') q.set('clock', '12');
      return `/display?${q.toString()}`;
    };
    display.href = kioskHref();
    const refresh = () => { display.href = kioskHref(); };
    display.addEventListener('mousedown', refresh);
    display.addEventListener('focus', refresh);
    display.addEventListener('click', refresh);
  }
  // This event's card on the climate page; without an event, no entry.
  const climate = $('ev-menu-climate');
  if (climate) {
    climate.href = `/climate#${EVENT_SLUG || ''}`;
    climate.hidden = !EVENT_SLUG;
  }
  for (const link of document.querySelectorAll('[data-page-link]')) {
    link.addEventListener('click', (event) => {
      // A grey tab has nothing to show: it stays where it is.
      // The maps tab still opens: its page says who to ask (2026-11-29).
      if (link.classList.contains('is-off') && link.dataset.pageLink !== 'maps') {
        event.preventDefault();
        return;
      }
      // A new tab, a new window or a download is the browser's business.
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const name = link.dataset.pageLink;
      if (name !== page) {
        // The query string carries the language, units and the like: keep it.
        history.pushState({ page: name }, '', `${PAGE_PATHS[name]}${location.search}`);
        showPage(name);
      }
      window.scrollTo(0, 0);
    });
  }
  window.addEventListener('popstate', () => showPage(pageFromPath(location.pathname)));
  window.addEventListener('resize', queueFit);
  showPage(page);
}

EFW_I18N.apply();
initPreferences();
initViewSwitch();
initNowSwitch();
initPages();
initSuit();
initAllergy();
initOffline();
load();
setInterval(refreshIfDue, REFRESH_MS);
document.addEventListener('visibilitychange', refreshIfDue);
