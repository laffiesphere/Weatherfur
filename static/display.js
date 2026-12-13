/* Info kiosk (ConOps board). Reads the same /api/summary as the main page,
   refreshes itself, and is meant to be left open fullscreen.

   Always English: staff on shift are international, and the board should not
   change language because a visitor switched it on the public site. */

EFW_I18N.force('en');

const REFRESH_MS = 5 * 60 * 1000;
const HOURS_AHEAD = 24;
/* A little of the day that has gone by, drawn grey behind the now line, so the
   shift can see what the weather has been doing as well as where it is going. */
const PAST_CONTEXT_HOURS = 4;
/* Nobody stands at a wall board. Whatever hour someone picked, it goes back to
   live conditions on its own rather than sitting on a forecast all evening. */
const PICK_TIMEOUT_MS = 90 * 1000;

/* Most boards are a screen on a wall with no input device anywhere near them.
   There, a bar that reacts to a click is only a way for a stray cursor to leave
   the board sitting on a forecast. So the board is a plain monitor by default
   and interaction is opt-in per URL:

       /display?touch

   for the one screen at the desk that really is a touchscreen. */
const TOUCH = new URLSearchParams(location.search).has('touch');

/* Two boards in one (2026-12-04): the detailed one, and a simple one after the
   event page's simple view -- the score, the sky and the temperature, the next
   hours, the days. The event's admin picks (Info kiosk in the admin); a screen
   of its own with /display?view=simple or ?view=detailed. */
const VIEW = new URLSearchParams(location.search).get('view');
let simple = VIEW === 'simple';
const SIMPLE_HOURS = 8;

const $ = (id) => document.getElementById(id);
const fmt = (v, d = 0, u = '') => (v === null || v === undefined ? '–' : `${Number(v).toFixed(d)}${u}`);

/* The reader's units (2026-11-28): the same settings as the event page's
   footer (i18n.js, this browser's localStorage), or in the kiosk's own
   address for a screen of its own: ?units=F&wind=mph&clock=12. */
const tempUnit = () => `°${EFW_I18N.getUnit()}`;
const tempOf = (c) => (typeof c !== 'number' ? c : EFW_I18N.getUnit() === 'F' ? c * 1.8 + 32 : c);
const windUnit = () => EFW_I18N.windUnit();
const windOf = (kmh) => (typeof kmh !== 'number' ? kmh : Number(EFW_I18N.wind(kmh, { unit: false })));
const rainOf = (mm) => (typeof mm === 'number' && EFW_I18N.getRain() === 'in' ? mm / 25.4 : mm);
const rainDigits = () => (EFW_I18N.getRain() === 'in' ? 2 : 1);
const twelve = () => EFW_I18N.getClock() === '12';

let latest = null; // last good payload, so a redraw needs no fetch
let shown = []; // the hours currently on the chart
let picked = null; // ISO time of the bar someone tapped, if any
let pickTimer = null;
let mascot = null;

/* A stale cached script must never blank the board -- degrade one field. */
function setText(id, value) {
  const el = $(id);
  if (el) el.textContent = value;
  else console.warn('EFW display: missing element', id);
}

/* Every time on the board is on the event's clock, not the screen's
   (2026-11-30, the user: a board for MFF showed Berlin time). display.js
   calls EFW_I18N.setZone with the event's zone once the data is in; Z adds
   that zone to any date format. Until then (and for an unknown zone) it is
   the screen's own clock. */
const Z = (options) => EFW_I18N.zoned(options);

/** Both clocks, the chosen one first: "14:00 (2 PM)" or "2 PM (14:00)". */
function clockPair(value) {
  const at = new Date(value);
  const h24 = at.toLocaleTimeString('en-GB', Z({ hour: '2-digit', minute: '2-digit' }));
  const h12 = at
    .toLocaleTimeString('en-US', Z({ hour: 'numeric', minute: '2-digit' }))
    .replace(':00', '');
  return twelve() ? `${h12} (${h24})` : `${h24} (${h12})`;
}

/** A time of day on the chosen clock: "14:00" or "2:00 PM". */
const clock24 = (value) =>
  twelve()
    ? new Date(value).toLocaleTimeString('en-US', Z({ hour: 'numeric', minute: '2-digit' }))
    : new Date(value).toLocaleTimeString('en-GB', Z({ hour: '2-digit', minute: '2-digit' }));

/** An hour alone, for tight columns: "07" or "7 AM". */
const hourOnly = (value) =>
  twelve()
    ? new Date(value).toLocaleTimeString('en-US', Z({ hour: 'numeric' }))
    : new Date(value).toLocaleTimeString('en-GB', Z({ hour: '2-digit', minute: '2-digit' })).slice(0, 2);

/* The clock ticks independently so the display never looks frozen, even if a
   refresh fails or DWD is briefly unreachable. */
function tick() {
  const now = new Date();
  setText('clock', clock24(now));
  // The month short: the suit chips under the title need the width.
  setText('date', now.toLocaleDateString('en-GB', Z({ weekday: 'long', day: 'numeric', month: 'short' })));
}
setInterval(tick, 1000);
tick();

/* ------------------------------------------------- warnings & advisories */

/* A tile of its own under Right now: official DWD warnings and the
   furcasters' own, one row each, with when, where and who. On a quiet day it
   stays on the board with nothing in it, so the board keeps its shape. */

/** Rows a portrait board shows before it says "+N more". */
const PORTRAIT_ALERTS = 2;

/** "17:00", or "Sun 17:00" when it is not today. */
function alertClock(value) {
  const at = new Date(value);
  const sameDay = localDate(at) === localDate(new Date());
  const time = clock24(value);
  return sameDay ? time : `${at.toLocaleDateString('en-GB', Z({ weekday: 'short' }))} ${time}`;
}

/** "until 23:00" while it is on, "Sun 14:00 – 20:00" before it starts. */
function alertWhen(start, end) {
  const now = Date.now();
  const from = start ? new Date(start).getTime() : null;
  if (from === null || from <= now) return end ? `Now, until ${alertClock(end)}` : 'Now, until further notice';
  if (!end) return `From ${alertClock(start)}`;
  // The end on the same day as the start needs no weekday of its own.
  const sameDay = localDate(new Date(start)) === localDate(new Date(end));
  return `${alertClock(start)} – ${sameDay ? clock24(end) : alertClock(end)}`;
}

/**
 * One row. `badge` is the coloured tag that says what it is (DWD's level
 * colour, the furcaster's light), `title` the warning itself, `details`
 * when / where / who side by side, `text` a line of the furcaster's own.
 */
function alertRow({ badge, title, details, text, tone, kind }) {
  const row = document.createElement('div');
  row.className = `alert ${kind || ''}`.trim();
  row.setAttribute('role', 'listitem');
  if (tone) {
    row.style.setProperty('--tone', tone);
    row.style.setProperty('--tone-ink', EFW.contrastText(tone));
  }

  const head = document.createElement('div');
  head.className = 'alert-head';
  const tag = document.createElement('span');
  tag.className = 'alert-badge';
  tag.textContent = badge;
  const name = document.createElement('span');
  name.className = 'alert-title';
  name.textContent = title;
  head.append(tag, name);
  row.append(head);

  const parts = details.filter(Boolean);
  if (parts.length) {
    const line = document.createElement('div');
    line.className = 'alert-detail';
    for (const part of parts) {
      const span = document.createElement('span');
      span.textContent = part;
      line.append(span);
    }
    row.append(line);
  }
  if (text) {
    const body = document.createElement('p');
    body.className = 'alert-text';
    body.textContent = text;
    row.append(body);
  }
  return row;
}

/* Warnings in force first, then the furcasters', then DWD's advance notices
   and advisories (fog: official, but harmless in a suit), and pollen last --
   pollen only at "high", DWD's own threshold for heavy exposure, because
   grass counts sit above the moderate line for most of a northern-German
   summer, and a row that is there every day is a row nobody reads. */
function renderAlerts(data) {
  const host = $('alerts');
  if (!host) return;
  host.innerHTML = '';
  const official = (data.warnings || []).filter((w) => !(w.end && new Date(w.end).getTime() <= Date.now()));
  const rank = (w) => (w.advance ? 2 : EFW.isHazard(w) ? 0 : 3);

  const rows = [];
  for (const warning of official) {
    rows.push({
      order: rank(warning),
      start: warning.start || '',
      badge: warning.advance ? 'Advance notice' : EFW.isHazard(warning) ? 'Official warning' : 'Official advisory',
      title: warning.advance ? (warning.event_en || '').replace(/^Advance notice:\s*/, '') : warning.event_en,
      details: [alertWhen(warning.start, warning.end), warning.region],
      tone: warning.color,
      kind: `is-official${warning.advance ? ' is-advance' : ''}${EFW.isHazard(warning) ? '' : ' is-advisory'}`,
    });
  }
  // The furcasters' own warnings (app/furcasters.py): theirs, not DWD's,
  // with the volunteer's name, so staff know who to ask.
  for (const item of data.furcaster_warnings || []) {
    rows.push({
      order: 1,
      start: item.start || '',
      badge: item.level_label || 'Furcaster',
      title: item.title || item.kind_label,
      details: [alertWhen(item.start, item.end), item.kind_label, item.author ? `${item.author}, furcaster` : 'Furcaster'],
      text: item.text,
      tone: item.color,
      kind: 'is-furcaster',
    });
  }
  for (const reading of data.pollen || []) {
    if (!reading.warn) continue;
    rows.push({
      order: 4,
      start: '',
      badge: 'Pollen',
      title: `${EFW_I18N.T(`pollen.${reading.key}`)} ${EFW_I18N.T(`pollen.level.${reading.level}`).toLowerCase()}`,
      details: [`${fmt(reading.value, 0)} grains/m³`, 'DWD forecast, not a measurement'],
      tone: reading.color,
      kind: 'is-pollen is-advisory',
    });
  }

  rows.sort((a, b) => a.order - b.order || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0));
  for (const row of rows) host.append(alertRow(row));
  const tile = $('alerts-tile');
  if (tile) tile.classList.toggle('is-empty', rows.length === 0);
}

/** When they do not all fit, the furcaster's words go to one line, then
    every row to one line (what it is, and when); rows that still do not fit whole are left out, last
    first, and the heading says how many more there are: a wall board has
    nobody to scroll it. */
function fitAlerts() {
  const tile = $('alerts-tile');
  const host = $('alerts');
  if (!tile || !host) return;
  const rows = [...host.children];
  rows.forEach((row) => {
    row.hidden = false;
  });
  host.classList.remove('is-brief', 'is-compact');
  setText('alerts-more', '');
  if (!rows.length || !tile.offsetHeight) return;
  const bottom = tile.getBoundingClientRect().bottom - parseFloat(getComputedStyle(tile).paddingBottom || '0');
  // Standing on its end the tile has no height of its own: it takes it from
  // the chart. So it is always compact there, and two rows at most.
  const portrait = window.matchMedia('(orientation: portrait)').matches;
  const overflows = () => rows[rows.length - 1].getBoundingClientRect().bottom > bottom + 1;
  // First the furcaster's words go to one line, then every row to one line.
  if (!portrait && overflows()) host.classList.add('is-brief');
  if (portrait || overflows()) host.classList.add('is-compact');
  let dropped = 0;
  for (let i = rows.length - 1; i > 0; i -= 1) {
    const fits = portrait ? i < PORTRAIT_ALERTS : rows[i].getBoundingClientRect().bottom <= bottom + 1;
    if (fits) break;
    rows[i].hidden = true;
    dropped += 1;
  }
  if (dropped) setText('alerts-more', `+${dropped} more`);
}

/* ------------------------------------------------------- suits, in turn */

/* The board takes turns between three ways of being out there: a full suit,
   part of one (head, hand paws and tail), and none at all. Each shift reads
   its own as it comes round, and the chips under the score say all three at
   once. ?suit= holds the board on one, as it always did. */
const SUITS = [
  { key: 'fullsuit', name: 'Full suit' },
  { key: 'partial', name: 'Partial', long: 'Partial suit' },
  { key: 'none', name: 'No suit' },
];
const SUIT_NAMES = { fullsuit: 'Full suit', fullpartial: 'Full partial', partial: 'Partial suit', none: 'No suit' };
const SUIT_TURN_MS = 10 * 1000;

const heldSuit = new URLSearchParams(location.search).get('suit');
const suits = heldSuit ? [{ key: heldSuit, name: SUIT_NAMES[heldSuit] || 'Your suit' }] : SUITS;

const payloads = {}; // suit key -> its last good /api/summary
let suitIndex = 0;
let suitHeldUntil = 0; // a tap on a chip (?touch) holds that suit a while
let turnTimer = null;

const activeSuit = () => suits[suitIndex];

/** One suit's score for the hour on show: the picked bar's, or now. */
function suitEntry(data) {
  if (!data) return null;
  if (picked) {
    const hit = (data.fsi_series || []).find((entry) => entry.time === picked);
    if (hit) return hit;
  }
  return data.fsi;
}

/* --------------------------------------------------- the suit carousel */

/* The chips stand on a tilted ring under the title, like a carousel seen from
   a little above: the suit on show at the front, full size and lit in its own
   band colour; the others behind it, smaller and dimmer. Each turn the ring
   rotates and the next suit swings round to the front. Drawn in 2D from the
   ring's angle (pseudo 3D), so it needs no 3D support from the screen. */
const RING_RX_VMIN = 15; // the ring's half width
const RING_RY_VMIN = 2; // its half height: how far it is tilted towards us
const SPIN_MS = 900;
const REDUCED_MOTION = !!window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

let ringAngle = 0; // where the ring stands now, degrees
let ringTarget = 0; // where it is turning to
let spinFrame = null;

const step = () => 360 / suits.length;

/** Place each chip on the ring for the current angle: the front is 0°. */
function placeSuits() {
  const host = $('suits');
  if (!host) return;
  const vmin = Math.min(window.innerWidth, window.innerHeight) / 100;
  [...host.querySelectorAll('.suit')].forEach((chip, index) => {
    const theta = ((index * step() + ringAngle) * Math.PI) / 180;
    const depth = (1 + Math.cos(theta)) / 2; // 1 at the front, 0 at the back
    const x = Math.sin(theta) * RING_RX_VMIN * vmin;
    const y = Math.cos(theta) * RING_RY_VMIN * vmin;
    chip.style.transform = `translate(-50%, -50%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${(0.7 + 0.3 * depth).toFixed(3)})`;
    // Further back is darker, not see-through: the ring stays behind them.
    chip.style.filter = depth > 0.99 ? '' : `brightness(${(0.5 + 0.5 * depth).toFixed(3)})`;
    chip.style.zIndex = String(Math.round(depth * 100));
  });
}

/** Turn the ring to `target` degrees, easing in and out. */
function spinTo(target) {
  ringTarget = target;
  cancelAnimationFrame(spinFrame);
  const from = ringAngle;
  const start = performance.now();
  const frame = (now) => {
    const t = REDUCED_MOTION ? 1 : Math.min(1, (now - start) / SPIN_MS);
    const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    ringAngle = from + (target - from) * eased;
    placeSuits();
    if (t < 1) spinFrame = requestAnimationFrame(frame);
  };
  spinFrame = requestAnimationFrame(frame);
}

/** The ring turned so `index` is at the front, the shortest way round. */
function ringFor(index) {
  let delta = -(index * step() + ringTarget) % 360;
  if (delta > 180) delta -= 360;
  if (delta <= -180) delta += 360;
  return ringTarget + delta;
}

function scheduleTurn() {
  clearTimeout(turnTimer);
  if (suits.length > 1) turnTimer = setTimeout(nextSuit, SUIT_TURN_MS);
}

/** The chips' content: a dot in each suit's band colour, its name and its
    number; the front one lit in that colour, filling up over its turn. Built
    once, then only updated, so the ring keeps turning smoothly. */
function renderSuits() {
  const host = $('suits');
  if (!host) return;
  host.hidden = suits.length < 2;
  if (host.hidden) return;
  host.style.setProperty('--turn', `${SUIT_TURN_MS}ms`);
  host.classList.toggle('is-held', Boolean(picked) || Date.now() < suitHeldUntil);

  if (!host.querySelector('.suit')) {
    const ring = document.createElement('span');
    ring.className = 'suit-ring';
    host.append(ring);
    suits.forEach((suit, index) => {
      const chip = document.createElement(TOUCH ? 'button' : 'span');
      chip.className = 'suit';
      if (TOUCH) {
        chip.type = 'button';
        chip.addEventListener('click', () => holdSuit(index));
      }
      const dot = document.createElement('i');
      const name = document.createElement('span');
      name.textContent = suit.name;
      const value = document.createElement('b');
      chip.append(dot, name, value);
      host.append(chip);
    });
    ringAngle = ringTarget = ringFor(suitIndex);
    placeSuits();
  }

  [...host.querySelectorAll('.suit')].forEach((chip, index) => {
    const entry = suitEntry(payloads[suits[index].key]);
    const scored = entry && typeof entry.score === 'number';
    const color = scored ? entry.color || EFW.scoreColor(entry.score) : '';
    chip.style.setProperty('--c', color || 'transparent');
    chip.style.setProperty('--c-ink', color ? EFW.contrastText(color) : 'inherit');
    chip.querySelector('b').textContent = scored ? entry.score.toFixed(1) : '–';
    chip.classList.toggle('is-on', index === suitIndex);
  });
}

/** Put one suit on the board: the score, the bars and the days are its own;
    the weather, the warnings and the clock are everybody's. */
function showSuit(animate) {
  const data = payloads[activeSuit().key];
  if (!data) return;
  latest = data;
  if (data.bands) EFW.setBands(data.bands);
  // Out of suit the same number is an outdoor index.
  setText('index-name', data.profile && data.profile.suited === false ? 'Outdoor Index' : 'Fursuiting Index');
  // Say whose bars these are whenever it is not simply "a full suit".
  const note = suits.length > 1 || activeSuit().key !== 'fullsuit' ? activeSuit().long || activeSuit().name : '';
  setText('chart-suit', note);
  setText('days-suit', note);
  const draw = () => {
    renderDays(data);
    drawTimeline();
    renderLegend();
    showConditions();
    // After the score is drawn: its width decides how wide the advice is.
    reserveScoreText();
    settle();
  };
  const screen = $('screen');
  if (!animate || !screen) return draw();
  screen.classList.add('is-turning');
  setTimeout(() => {
    draw();
    screen.classList.remove('is-turning');
  }, 260);
}

/**
 * Keep the score tile one size while the suits take turns: the band name and
 * the advice get the height of the tallest text any suit could put there
 * (one band's advice runs to three lines where another's takes two). Measured
 * on the board itself, so it holds for any screen and any font.
 */
function reserveScoreText() {
  const labels = [];
  const advice = [];
  for (const suit of suits) {
    const data = payloads[suit.key];
    if (!data) continue;
    for (const band of data.bands || []) {
      if (band.label) labels.push(band.label);
      if (band.advice) advice.push(band.advice);
    }
    if (data.fsi && data.fsi.advice) advice.push(data.fsi.advice);
  }
  const reserve = (id, texts) => {
    const el = $(id);
    if (!el || !texts.length) return;
    const was = el.textContent;
    el.style.minHeight = '';
    let tallest = 0;
    for (const text of texts) {
      el.textContent = text;
      tallest = Math.max(tallest, el.getBoundingClientRect().height);
    }
    el.textContent = was;
    el.style.minHeight = `${Math.ceil(tallest)}px`;
  };
  fitBand(labels);
  reserve('label', labels);
  reserve('advice', advice);
}

/** The band's type size, down from the stylesheet's until the longest band
    name fits its space; the same size for every name, so it never jumps. */
function fitBand(labels) {
  const el = $('label');
  if (!el || !labels.length) return;
  const was = el.textContent;
  el.style.fontSize = '';
  const base = parseFloat(getComputedStyle(el).fontSize);
  let size = base;
  const overflows = () =>
    labels.some((text) => {
      el.textContent = text;
      return el.scrollWidth > el.clientWidth + 1;
    });
  for (let i = 0; i < 12 && overflows(); i += 1) {
    size *= 0.95;
    el.style.fontSize = `${size.toFixed(1)}px`;
  }
  el.textContent = was;
}

function nextSuit() {
  if (picked || Date.now() < suitHeldUntil) {
    renderSuits();
    return scheduleTurn();
  }
  for (let ahead = 1; ahead < suits.length; ahead += 1) {
    const index = (suitIndex + ahead) % suits.length;
    if (payloads[suits[index].key]) {
      suitIndex = index;
      // Always the same way round: the next suit comes in from the right.
      spinTo(ringTarget - ahead * step());
      showSuit(true);
      return scheduleTurn();
    }
  }
  return scheduleTurn();
}

function holdSuit(index) {
  if (!payloads[suits[index].key]) return;
  suitIndex = index;
  suitHeldUntil = Date.now() + PICK_TIMEOUT_MS;
  spinTo(ringFor(index));
  showSuit(false);
  scheduleTurn();
}
/* -------------------------------------------------------------- score tile */

/** The index tile, for now or for the picked hour -- one hour, and it says
    which, the same way the public page does. */
function showScore(entry) {
  const tile = $('score-tile');
  const source = entry || (latest && latest.fsi);
  if (!tile || !source) return;

  const band = EFW.band(source.score);
  const color = source.color || band.color;
  // The tile is the score: its background is the band colour, with ink picked
  // for contrast so amber and green stay readable.
  tile.style.setProperty('--ink', EFW.contrastText(color));
  tile.style.setProperty('--fsi', color);
  // The lit suit chip under the title wears the same colour.
  const chips = $('suits');
  if (chips) {
    chips.style.setProperty('--ink', EFW.contrastText(color));
    chips.style.setProperty('--fsi', color);
  }
  setText('score', source.score.toFixed(1));
  setText('label', source.label || band.label);
  setText('advice', entry ? band.advice || '' : source.advice);

  if (mascot) {
    // A warning in force for the hour on show outranks the score.
    const from = entry ? EFW.hourStart(entry.time) : Date.now();
    const mood = EFW.hazardDuring(latest.warnings, from, from + 3600 * 1000) ? 'danger' : band.key;
    const images = latest.site && latest.site.mascot && latest.site.mascot.images;
    mascot.show((images && images[mood]) || '/mascot/placeholder.svg', mood);
  }
}

/* ---------------------------------------------------------- conditions tile */

/** A number with its unit beside it in smaller type: "8.4" and "°C". */
function quantity(value, digits, unit) {
  const out = document.createDocumentFragment();
  const num = document.createElement('span');
  num.className = 'num';
  num.textContent = fmt(value, digits);
  out.append(num);
  if (unit && value !== null && value !== undefined) {
    const small = document.createElement('span');
    small.className = 'unit';
    small.textContent = unit;
    out.append(small);
  }
  return out;
}

/** The weather and the temperature large on the left, everything else as a
    label over a value in the grid beside it. An item is
    [label, value, digits, unit, note], the note a smaller line underneath. */
function fillConditions(lead, items) {
  EFW.paintSky($('cond-icon'), lead.icon);
  setText('cond-text', lead.text || '–');
  const temp = $('cond-temp');
  if (temp) {
    temp.innerHTML = '';
    temp.append(quantity(tempOf(lead.temperature), 1, tempUnit()));
  }

  const host = $('conditions');
  if (!host) return;
  host.innerHTML = '';
  for (const [label, value, digits, unit, note] of items) {
    const item = document.createElement('div');
    item.className = 'item';
    const term = document.createElement('dt');
    term.textContent = label;
    const detail = document.createElement('dd');
    detail.append(quantity(value, digits, unit));
    if (note) {
      const small = document.createElement('small');
      small.textContent = note;
      detail.append(small);
    }
    item.append(term, detail);
    host.append(item);
  }
}

function observedConditions(current, fsi) {
  const weather = current.weather || {};
  return {
    lead: { icon: weather.icon, text: weather.text, temperature: current.temperature },
    items: [
      ['Humidity', current.humidity, 0, '%'],
      // Named for what they are: both read below the air temperature, so
      // "Feels like" on either of them looked like a fault on a muggy evening.
      ['Wet-bulb', tempOf(fsi && fsi.wetbulb), 1, tempUnit()],
      ['Dew point', tempOf(fsi && fsi.dewpoint), 1, tempUnit()],
      ['Wind', windOf(current.wind_speed_kmh), 0, windUnit()],
      ['Gusts', windOf(current.wind_gust_kmh), 0, windUnit()],
      ['Rain, 1 h', rainOf(current.precipitation), rainDigits(), EFW_I18N.rainUnit()],
    ],
  };
}

function forecastConditions(entry) {
  const weather = entry.weather || {};
  const gust = entry.wind_gust_kmh;
  return {
    lead: { icon: weather.icon, text: weather.text, temperature: entry.temperature },
    items: [
      ['Humidity', entry.humidity, 0, '%'],
      ['Wet-bulb', tempOf(entry.wetbulb), 1, tempUnit()],
      ['Dew point', tempOf(entry.dewpoint), 1, tempUnit()],
      ['Wind', windOf(entry.wind_speed_kmh), 0, windUnit(), typeof gust === 'number' ? `gusts ${windOf(gust)}` : ''],
      ['Rain', rainOf(entry.precipitation), rainDigits(), EFW_I18N.rainUnit()],
      ['Chance of rain', entry.precipitation_prob, 0, '%'],
    ],
  };
}

/** Show the observation, or the hour of whichever bar was tapped. */
function showConditions() {
  const tile = document.querySelector('.conditions-tile');
  const entry = picked ? shown.find((item) => item.time === picked) : null;
  tile && tile.classList.toggle('is-picked', Boolean(entry));
  showScore(entry);
  renderSuits();

  if (entry) {
    setText('conditions-head', `Forecast for ${clockPair(entry.time)}`);
    setText('conditions-note', 'Back to live shortly');
    const shownNow = forecastConditions(entry);
    fillConditions(shownNow.lead, shownNow.items);
    return;
  }

  setText('conditions-head', 'Right now');
  const current = latest && latest.current;
  // No station and time line: the footer says when the reading is from, and
  // the board has no room for small print. What does
  // get a line is your own sensor at the venue, when one has reported.
  const venue = (latest && latest.measurements) || [];
  const reading = venue[0];
  setText(
    'conditions-note',
    reading ? `${reading.label || reading.sensor_id}: ${fmt(tempOf(reading.temperature_c), 1, ` ${tempUnit()}`)}` : ''
  );
  if (current) {
    const shownNow = observedConditions(current, latest.fsi);
    fillConditions(shownNow.lead, shownNow.items);
  }
  // The simple board's rain: what was measured, else the hour's chance.
  if (current && typeof current.precipitation === 'number') {
    setText('cond-rain', `${fmt(rainOf(current.precipitation), rainDigits())} ${EFW_I18N.rainUnit()}💧`);
  } else {
    const hour = EFW.outlook(latest && latest.fsi_series, 1, 0)[0];
    fillRain($('cond-rain'), hour && hour.precipitation_prob);
  }
}

function markSelection() {
  for (const column of $('timeline').querySelectorAll('.hour')) {
    column.classList.toggle('is-selected', column.dataset.time === picked);
  }
}

function pickHour(time) {
  picked = picked === time ? null : time; // tapping the same bar goes back to now
  clearTimeout(pickTimer);
  if (picked) pickTimer = setTimeout(() => pickHour(picked), PICK_TIMEOUT_MS);
  markSelection();
  showConditions();
}

/* --------------------------------------------------------------- the chart */

function drawTimeline() {
  if (!latest) return;
  if (simple) {
    renderEasyHours();
    return;
  }
  shown = EFW.outlook(latest.fsi_series, HOURS_AHEAD, PAST_CONTEXT_HOURS);
  if (picked && !shown.some((entry) => entry.time === picked)) picked = null;

  EFW.renderStrip($('timeline'), shown, {
    // Every third hour (00, 03, 06 ...): one label per bar ran together from
    // across the room.
    labelEvery: 3,
    icons: 'svg',
    markNow: true,
    values: true,
    // The same temperature line as the forecast chart on the event page.
    tempLine: true,
    formatTemp: (t) => EFW_I18N.tempShort(t),
    selected: picked,
    // No handler means renderStrip leaves the columns inert: a monitor board
    // gets bars that are only a picture.
    onSelect: TOUCH ? (entry) => pickHour(entry.time) : null,
    // Also on the bars, not only in the strip above: the strip says a warning
    // is in force, the hatching says which hours it covers.
    warnings: EFW.warningRanges(latest.warnings).concat(EFW.furcasterRanges(latest.furcaster_warnings)),
  });
  markStretches();
}

/**
 * Underline the hours that are good for suiting, and the ones to avoid, right
 * under their bars: a green line or a pink one, with no words.
 *
 * This used to be a band of its own below the chart reading "GOOD 23:00 (11
 * PM) – Mon 23:00 (11 PM)", which took a row of the board to say what the bar
 * colours already showed. The line ties the stretch to the bars it covers, and
 * the legend says what the two colours mean.
 */
function markStretches() {
  const marked = [
    ...(latest.good_windows || []).map((window) => [window, 'is-good']),
    ...(latest.avoid_windows || []).map((window) => [window, 'is-avoid']),
  ];
  const columns = [...$('timeline').querySelectorAll('.hour')];
  const kindOf = (column) => {
    const at = new Date(column.dataset.time).getTime();
    const hit = marked.find(
      ([window]) => at >= new Date(window.start).getTime() && at < new Date(window.end).getTime()
    );
    return hit ? hit[1] : '';
  };
  const kinds = columns.map(kindOf);
  columns.forEach((column, index) => {
    const kind = kinds[index];
    if (!kind) return;
    column.classList.add(kind);
    // Round the ends of each stretch, and only the ends.
    if (kinds[index - 1] !== kind) column.classList.add('run-start');
    if (kinds[index + 1] !== kind) column.classList.add('run-end');
  });
}

function renderLegend() {
  const host = $('legend');
  host.innerHTML = '';
  const item = (className, color, label) => {
    const mark = document.createElement('span');
    mark.className = className;
    if (color) mark.style.setProperty('--c', color);
    const wrap = document.createElement('span');
    wrap.className = 'legend-item';
    wrap.append(mark, document.createTextNode(label));
    host.append(wrap);
  };
  for (const { color, label } of EFW.bands()) item('chip', color, label);
  if (simple) return; // no bars to underline
  // The two lines under the bars, set apart from the colours of the bars.
  item('line is-good', '', 'Good for suiting');
  item('line is-avoid', '', 'Avoid');
}

/* ------------------------------------------------------------ next days */

/** The day's date as the forecast names it (YYYY-MM-DD), on the event's clock. */
function localDate(at) {
  const pad = (n) => String(n).padStart(2, '0');
  const w = EFW_I18N.wall ? EFW_I18N.wall(at) : null;
  if (!w) return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`;
  return `${w.y}-${pad(w.m)}-${pad(w.d)}`;
}

/** "07–13", short enough for a column of them. */
const hours = (window) => `${hourOnly(window.start)}–${hourOnly(window.end)}`;

/** "Today", "Tomorrow" or the weekday, and the date to go under it. */
function dayNames(date) {
  const today = localDate(new Date());
  const tomorrow = localDate(new Date(Date.now() + 24 * 3600 * 1000));
  // Noon of that day on the event's clock, so the weekday is that day's.
  const at = new Date(EFW_I18N.dayBegins(date) + 12 * 3600e3);
  const near = date === today || date === tomorrow;
  return {
    name: date === today ? 'Today' : date === tomorrow ? 'Tomorrow' : at.toLocaleDateString('en-GB', Z({ weekday: 'long' })),
    date: at.toLocaleDateString('en-GB', Z({ ...(near ? { weekday: 'short' } : {}), day: 'numeric', month: 'short' })),
  };
}

/** A day's hours as a row of thin bars in the index colours, gone-by hours
    greyed: the shape of the day at a glance, without the full chart. */
function miniStrip(day) {
  const strip = document.createElement('div');
  strip.className = 'mini';
  const now = Date.now();
  for (const entry of day.series || []) {
    const bar = document.createElement('i');
    bar.style.setProperty('--c', entry.color || EFW.scoreColor(entry.score));
    bar.style.height = `${Math.max(8, entry.score * 10)}%`;
    if (EFW.hourStart(entry.time) + 3600 * 1000 <= now) bar.className = 'is-past';
    strip.append(bar);
  }
  return strip;
}

/** The score as a pill in its band colour. */
function scorePill(score, withLabel) {
  const pill = document.createElement('span');
  pill.className = 'avg';
  if (typeof score !== 'number') return pill;
  const band = EFW.band(score);
  pill.style.setProperty('--c', band.color);
  pill.style.setProperty('--c-ink', EFW.contrastText(band.color));
  pill.textContent = withLabel ? `${score.toFixed(1)} ${band.label}` : score.toFixed(1);
  pill.title = band.label;
  return pill;
}

/** The sky's picture and its words: "Light drizzle". */
function skyText(host, weather) {
  const sky = document.createElement('span');
  EFW.paintSky(sky, weather && weather.icon);
  host.append(sky, document.createTextNode(` ${(weather && weather.text) || ''}`));
  return host;
}

/* ------------------------------------------------------ the simple board */

/** A chance of rain with its drop; nothing when there is next to none. */
function fillRain(host, p) {
  if (!host) return host;
  const known = typeof p === 'number' && p >= 10;
  host.textContent = known ? `${Math.round(p)}%💧` : '';
  return host;
}

const easyPart = (className, content) => {
  const span = document.createElement('span');
  span.className = className;
  if (content !== undefined) span.textContent = content;
  return span;
};

/** The next hours side by side: the time, the sky, the temperature, the
    chance of rain, the score. */
function renderEasyHours() {
  const host = $('easy-hours');
  if (!host) return;
  host.innerHTML = '';
  for (const entry of EFW.outlook(latest.fsi_series, SIMPLE_HOURS, 0)) {
    const hour = easyPart('easy-hour');
    hour.append(
      easyPart('easy-when', twelve() ? hourOnly(entry.time) : clock24(entry.time)),
      EFW.paintSky(easyPart('easy-sky'), entry.icon),
      easyPart('easy-temp', fmt(tempOf(entry.temperature), 0, '°')),
      fillRain(easyPart('easy-rain'), entry.precipitation_prob),
      scorePill(entry.score, false)
    );
    host.append(hour);
  }
}

const DAY_PARTS = [['Morning', 6, 12], ['Afternoon', 12, 18], ['Evening', 18, 24]];
const WET_SKY = /[\u{1F326}\u{1F327}\u{1F328}\u{1F9CA}\u2744\u26C8]/u;

/** The sky that stands for some hours, as on the event page (app.js, skyFor):
    the commonest, except that rain or snow in a third of them wins. */
function skyFor(entries) {
  const icons = entries.map((entry) => entry.icon).filter(Boolean);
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

/** Today and the days after it: each day's morning, afternoon and evening,
    its temperatures, and its hours as one bar in the index colours. */
function renderEasyDays(data) {
  const today = localDate(new Date());
  const days = (data.daily || []).filter((day) => day.date >= today && day.hour_count >= 3);
  const rain = new Map((data.fsi_series || []).map((entry) => [EFW.hourStart(entry.time), entry.precipitation_prob]));
  $('days-tile').hidden = !days.length;
  for (const day of days) {
    const row = easyPart('day');
    const names = dayNames(day.date);
    const when = easyPart('when');
    when.append(easyPart('name', names.name), easyPart('date', names.date));
    row.append(when);
    for (const [label, from, to] of DAY_PARTS) {
      const entries = (day.series || []).filter((entry) => {
        const hour = EFW_I18N.hourOf(entry.time);
        return hour >= from && hour < to;
      });
      const part = easyPart('easy-part');
      const chances = entries.map((entry) => rain.get(EFW.hourStart(entry.time))).filter((p) => typeof p === 'number');
      part.append(
        EFW.paintSky(easyPart('easy-sky'), skyFor(entries) || '–'),
        easyPart('easy-label', label),
        fillRain(easyPart('easy-rain'), chances.length ? Math.max(...chances) : null)
      );
      const last = entries[entries.length - 1];
      part.classList.toggle('is-over', !last || EFW.hourStart(last.time) + 3600 * 1000 <= Date.now());
      row.append(part);
    }
    const temps = easyPart('temps');
    const high = document.createElement('b');
    high.textContent = fmt(tempOf(day.temp_max), 0, '°');
    temps.append(high, document.createTextNode(` ${fmt(tempOf(day.temp_min), 0, '°')}`));
    row.append(temps, miniStrip(day));
    $('days').append(row);
  }
}

/** Every day of the forecast, today first, one row each: weather, temperatures,
    the day's score in its colour, its hours as a strip, and when it is good
    for suiting or one to avoid. An event of a single day gets one card for
    its own hours instead (renderEventDay). */
function renderDays(data) {
  const tile = $('days-tile');
  const host = $('days');
  if (!tile || !host) return;
  const today = localDate(new Date());
  // A day with only an hour or two of forecast (the end of the horizon) says
  // nothing worth a row.
  const covered = (data.daily || []).filter((day) => day.date >= today && day.hour_count >= 3);
  tile.classList.remove('is-single');
  host.innerHTML = '';
  setText('days-head', 'Day by day');
  if (simple) {
    renderEasyDays(data);
    return;
  }

  // A one-day event keeps its card on the day itself: it is the event's
  // hours, not a day of the list.
  const own = (data.event && data.event.days) || [];
  if (covered.length === 1 && own.length === 1 && own[0].date === covered[0].date) {
    tile.hidden = false;
    renderEventDay(data, covered[0], own[0]);
    return;
  }

  // Today is the chart's: the list starts tomorrow.
  const days = covered.filter((day) => day.date > today);
  tile.hidden = !days.length;

  for (const day of days) {
    const row = document.createElement('div');
    row.className = day.date === today ? 'day is-today' : 'day';

    const names = dayNames(day.date);
    const when = document.createElement('div');
    when.className = 'when';
    const name = document.createElement('span');
    name.className = 'name';
    name.textContent = names.name;
    const date = document.createElement('span');
    date.className = 'date';
    date.textContent = names.date;
    when.append(name, date);

    const cond = document.createElement('span');
    cond.className = 'cond';
    skyText(cond, day.weather);

    const temps = document.createElement('span');
    temps.className = 'temps';
    temps.innerHTML = `<b>${fmt(tempOf(day.temp_max), 0, '°')}</b> ${fmt(tempOf(day.temp_min), 0, '°')}`;

    // The number alone: its colour already says the band, and the word
    // beside it doubled every row's length.
    const score = scorePill(day.fsi_avg, false);

    // Good and avoid stretches, each on its own line, by band rather than by
    // comparison with the rest of the day. Only what the strip does not say at
    // a glance: a day good all through is a green strip and needs no words.
    const plan = document.createElement('span');
    plan.className = 'plan';
    const good = day.fsi_good_windows || [];
    const avoid = day.fsi_avoid_windows || [];
    const line = (className, text) => {
      const span = document.createElement('span');
      span.className = className;
      span.textContent = text;
      plan.append(span);
    };
    if (!day.fsi_good_all_day) {
      if (good.length) line('good', `Good ${good.map(hours).join(', ')}`);
      else line('none', 'No good hours');
    }
    if (avoid.length) line('avoid', `Avoid ${avoid.map(hours).join(', ')}`);

    row.append(when, cond, temps, score, miniStrip(day), plan);
    host.append(row);
  }
}

/** The weather said most often over some hours, with its icon. */
function commonWeather(series) {
  const seen = {};
  let best = null;
  for (const entry of series) {
    const weather = entry.weather;
    if (!weather || !weather.text) continue;
    const count = (seen[weather.text] = (seen[weather.text] || 0) + 1);
    if (!best || count > seen[best.text]) best = weather;
  }
  return best;
}

/**
 * A one-day event: a list of one day stretched a single row over the whole
 * tile. Instead, one card for the event's own hours -- an evening event runs
 * past midnight, so the hours come from the whole forecast, not the calendar
 * day: its weather, temperatures, rain and gusts, its score, and its hours
 * as bars with their numbers.
 */
function renderEventDay(data, day, own) {
  const tile = $('days-tile');
  const host = $('days');
  tile.classList.add('is-single');
  const from = own.from ? new Date(own.from).getTime() : null;
  const to = own.to ? new Date(own.to).getTime() : null;
  const series =
    from !== null && to !== null
      ? (data.fsi_series || []).filter((entry) => {
          const at = EFW.hourStart(entry.time);
          return at >= from && at < to && typeof entry.score === 'number';
        })
      : (day.series || []).filter((entry) => typeof entry.score === 'number');
  const summary = own.summary || {};

  const names = dayNames(day.date);
  const span = from !== null && to !== null ? `, ${clock24(from)}–${clock24(to)}` : '';
  const near = names.name === 'Today' || names.name === 'Tomorrow';
  setText('days-head', `${near ? names.name : `${names.name} ${names.date}`}${span}`);

  const card = document.createElement('div');
  card.className = 'event-day';

  const facts = document.createElement('div');
  facts.className = 'ev-facts';
  const fact = (className, html) => {
    const item = document.createElement('span');
    item.className = className;
    item.innerHTML = html;
    facts.append(item);
  };
  const weather = commonWeather(series) || day.weather || {};
  const cond = document.createElement('span');
  cond.className = 'cond';
  skyText(cond, weather);
  facts.append(cond);
  const tMax = typeof summary.temp_max === 'number' ? summary.temp_max : day.temp_max;
  const tMin = typeof summary.temp_min === 'number' ? summary.temp_min : day.temp_min;
  fact('temps', `<b>${fmt(tempOf(tMax), 0, '°')}</b> ${fmt(tempOf(tMin), 0, '°')}`);
  if (typeof summary.precipitation_prob === 'number') fact('fact', `<small>Rain</small> ${fmt(summary.precipitation_prob, 0)}<small>%</small>`);
  if (typeof summary.gust_max === 'number') fact('fact', `<small>Gusts</small> ${fmt(windOf(summary.gust_max), 0)}<small>${windUnit()}</small>`);
  const score = typeof summary.score === 'number' ? summary.score : day.fsi_avg;
  facts.append(scorePill(score, true));
  card.append(facts);

  // The hours themselves, with their numbers while there are few enough.
  const bars = document.createElement('div');
  bars.className = 'ev-bars';
  const now = Date.now();
  const every = series.length > 12 ? 3 : 1;
  for (const entry of series) {
    const column = document.createElement('div');
    column.className = 'ev-hour';
    if (EFW.hourStart(entry.time) + 3600 * 1000 <= now) column.classList.add('is-past');
    const bar = document.createElement('i');
    const color = entry.color || EFW.scoreColor(entry.score);
    bar.style.setProperty('--c', color);
    bar.style.height = `${Math.max(10, entry.score * 10)}%`;
    if (every === 1) {
      const value = document.createElement('b');
      value.textContent = entry.score.toFixed(1);
      value.style.color = EFW.contrastText(color);
      bar.append(value);
    }
    const hour = EFW_I18N.hourOf(entry.time);
    const label = document.createElement('span');
    label.textContent = hour % every === 0 ? hourOnly(entry.time) : '';
    column.append(bar, label);
    bars.append(column);
  }
  card.append(bars);

  if (series.length) {
    let top = series[0];
    for (const entry of series) if (entry.score > top.score) top = entry;
    const best = document.createElement('p');
    best.className = 'ev-best';
    best.textContent = `Best ${top.score.toFixed(1)} at ${clock24(top.time)}`;
    card.append(best);
  }
  host.append(card);
}

/* The chart's least height, as a share of the screen: it starts here and
   gives way, a step at a time down to the floor, until three days fit. */
const CHART_MIN_VH = 12;
const CHART_FLOOR_VH = 7;
const DAYS_WANTED = 3;

/** Hide the days at the end that do not fit whole. Returns how many show. */
function dropOverflowingDays(tile, rows) {
  for (const row of rows) row.hidden = false;
  // A row may reach a little into the tile's padding, not past its edge.
  const bottom = tile.getBoundingClientRect().bottom - parseFloat(getComputedStyle(tile).paddingBottom || '0') / 2;
  let shown = rows.length;
  for (let i = rows.length - 1; i > 0; i -= 1) {
    if (rows[i].getBoundingClientRect().bottom <= bottom + 1) break;
    rows[i].hidden = true;
    shown -= 1;
  }
  return shown;
}

/** The days get what the chart leaves above its least height, and three of
    them are worth more than the last few pixels of bar: the chart gives way
    until they fit. Days that still do not fit whole are left out -- a day cut
    in half is worse than one left for the next screen -- and each one left
    out gives its height back to the chart. */
function fitDays() {
  const tile = $('days-tile');
  const host = $('days');
  const grid = document.querySelector('.grid');
  if (!tile || !host || !grid) return;
  grid.style.setProperty('--chart-min', `${CHART_MIN_VH}vh`);
  if (tile.hidden) return;
  const rows = [...host.children];
  if (simple) {
    dropOverflowingDays(tile, rows);
    return;
  }
  // Warnings in force come before the third day: the chart keeps its height
  // for their bands, and the days give way instead.
  const alerts = $('alerts-tile');
  const warned = alerts && !alerts.classList.contains('is-empty');
  const wanted = Math.min(warned ? 1 : DAYS_WANTED, rows.length);
  let chartMin = CHART_MIN_VH;
  while (dropOverflowingDays(tile, rows) < wanted && chartMin > CHART_FLOOR_VH) {
    chartMin -= 1;
    grid.style.setProperty('--chart-min', `${chartMin}vh`);
  }
}

/** Once everything is drawn: the warnings and the days are cut to what fits.
    That changes the chart's height, and its temperature line is drawn for one
    height only, so the chart comes once more, last. */
function settle() {
  fitAlerts();
  fitDays();
  drawTimeline();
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

/**
 * The QR code as an SVG: rounded dots, and a dark tile in the middle for the
 * site's icon, which renderQr lays over it. The three eyes stay square:
 * with rounded corners, tested against OpenCV and ZXing at board sizes, the
 * code failed to read about a third of the time; square, almost never. Error correction H
 * restores up to 30 % of the code, which pays for the tile (6 to 11 % of
 * it: `share` is its side against the code's); the ink is near black and the eyes a deep blue on white, which every
 * scanner reads. Returns the SVG and the tile's share of the code's width.
 */
function qrSvg(text, share) {
  const code = qrcode(0, 'H');
  code.addData(text);
  code.make();
  const n = code.getModuleCount();
  // The icon's square, in whole modules, centred: n is always odd, so the
  // square must be odd too.
  let logo = Math.round(n * share);
  if (logo % 2 === 0) logo += 1;
  const lo = (n - logo) / 2;
  const hi = lo + logo;
  const eye = (r, c) => (r < 7 && c < 7) || (r < 7 && c >= n - 7) || (r >= n - 7 && c < 7);

  const dots = [];
  for (let r = 0; r < n; r += 1) {
    for (let c = 0; c < n; c += 1) {
      if (!code.isDark(r, c) || eye(r, c)) continue;
      if (r >= lo && r < hi && c >= lo && c < hi) continue;
      dots.push(`<rect x="${c + 0.04}" y="${r + 0.04}" width="0.92" height="0.92" rx="0.26"/>`);
    }
  }
  const eyes = [
    [0, 0],
    [0, n - 7],
    [n - 7, 0],
  ]
    .map(
      ([r, c]) =>
        `<rect class="qr-ring" x="${c + 0.5}" y="${r + 0.5}" width="6" height="6"/>` +
        `<rect class="qr-pupil" x="${c + 2}" y="${r + 2}" width="3" height="3"/>`
    )
    .join('');
  const pad = 0.6;
  const tile = logo - pad * 2;
  const quiet = 2; // with the white card round it, the quiet zone scanners want
  const size = n + quiet * 2;
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${-quiet} ${-quiet} ${size} ${size}" role="img" aria-label="QR code">` +
    `<rect x="${-quiet}" y="${-quiet}" width="${size}" height="${size}" fill="#fff"/>` +
    `<g class="qr-dots">${dots.join('')}</g>` +
    `<g class="qr-eyes">${eyes}</g>` +
    `<rect class="qr-logo-bg" x="${lo + pad}" y="${lo + pad}" width="${tile}" height="${tile}" rx="${tile * 0.26}"/>` +
    `</svg>`;
  return { svg, logo: tile / size };
}

/** A QR code to the public site, drawn once. The address is site.public_url
    from config.json; without one, the address this board was opened on. */
/* The event's own look on its board (2026-11-30, branch ui): its banner
   (the cover picture) faded in behind the header, its logo before the name.
   The placeholder logo of an event without one is left out. */
function renderBrand(event) {
  const logo = $('ev-logo');
  const src = (event.partner && event.partner.logo) || '';
  const real = src && !/placeholder/.test(src);
  if (logo) {
    if (real && logo.getAttribute('src') !== src) logo.src = src;
    logo.hidden = !real;
  }
  const banner = $('top-banner');
  const cover = event.cover && event.cover.image;
  if (banner) {
    // Uploads under 1600 x 400 px are refused (app/images.py MIN_SIZE), but
    // covers stored before that can be small and blur across a kiosk screen.
    // As on the event page (app.js), such a cover is left out, and the banner
    // stays hidden until the picture has loaded and passed, so nothing
    // blurred flashes up first.
    const show = (yes) => {
      const was = !banner.hidden;
      banner.hidden = !yes;
      document.body.classList.toggle('has-banner', yes);
      // The board measures itself as it draws: redraw as a resize would.
      if (was !== yes) window.dispatchEvent(new Event('resize'));
    };
    if (cover) {
      banner.style.backgroundPosition = `center ${Number(event.cover.focus) >= 0 ? Number(event.cover.focus) : 50}%`;
    }
    if (!cover) {
      banner.dataset.cover = '';
      show(false);
    } else if (banner.dataset.cover !== cover) {
      banner.dataset.cover = cover;
      show(false);
      const probe = new Image();
      probe.onload = () => {
        if (banner.dataset.cover !== cover) return; // another cover since
        const big = probe.naturalWidth >= 1600 && probe.naturalHeight >= 400;
        if (big) banner.style.backgroundImage = `url("${encodeURI(cover)}")`;
        show(big);
      };
      probe.onerror = () => {
        if (banner.dataset.cover === cover) show(false);
      };
      probe.src = cover;
    }
  }
}

/** "WeatherMFF" with a small "weatherfur" under it, as on the event's page;
    an event whose name is no single short word keeps "Weather for ...". */
function renderTitle(word, name) {
  const title = $('title');
  title.classList.toggle('is-wordmark', Boolean(word));
  if (!word) {
    title.textContent = name ? `Weather for ${name}` : 'Weatherfur';
    return;
  }
  const own = document.createElement('b');
  own.textContent = word;
  const site = document.createElement('small');
  site.textContent = 'weatherfur';
  title.replaceChildren('Weather', own, site);
}

function renderQr(data) {
  const link = $('qr');
  const host = $('qr-code');
  if (!link || !host || host.childElementCount || typeof qrcode !== 'function') return;
  // An event's board points at the event's own page, not the overview.
  const base = ((data.site && data.site.public_url) || location.origin).replace(/\/+$/, '');
  const slug = data.event && data.event.slug;
  const url = slug ? `${base}/e/${slug}` : base;
  try {
    // The site root with its slash; an event page without one, as it is routed.
    // A con's logo has finer lines than the site's mark: it gets a bigger tile.
    const src = (data.event && data.event.partner && data.event.partner.logo) || '';
    const own = Boolean(src) && !/placeholder/.test(src);
    const drawn = qrSvg(slug || url.endsWith('/') ? url : `${url}/`, own ? 0.33 : 0.25);
    host.innerHTML = drawn.svg;
    host.style.setProperty('--qr-logo', `${(drawn.logo * 100).toFixed(2)}%`);
    // The con's own logo in the middle; the site's brand mark (theme.css)
    // for an event without one, or when it does not load.
    const siteMark = () => {
      host.classList.remove('has-logo');
      const mark = document.createElement('span');
      mark.className = 'qr-logo brand-mark';
      host.append(mark);
    };
    if (own) {
      const logo = document.createElement('img');
      logo.className = 'qr-logo';
      logo.alt = '';
      logo.addEventListener('error', () => {
        logo.remove();
        siteMark();
      });
      logo.src = src;
      host.classList.add('has-logo');
      host.append(logo);
    } else {
      siteMark();
    }
    link.href = url;
    link.hidden = false;
  } catch (error) {
    console.warn('EFW display: no QR code', error);
  }
}

/* Whose data is on the board, and only that (2026-11-29): the models behind
   the hours the bars and the days show, whoever measured "Right now", and
   DWD for warnings or pollen only while one of those rows is up. Grouped by
   licence, so the footer reads as a few short lists rather than one run-on
   line. Without the stitching record (an event not open yet) it falls back
   to the payload's own credit list. */
const LICENCE_ORDER = ['GeoNutzV', 'CC BY 4.0', 'CC BY-SA 4.0', 'Licence Ouverte 2.0', 'Public domain (US government)'];
const LICENCE_SHORT = { 'Public domain (US government)': 'Public domain' };
const DWD_LICENCE = 'GeoNutzV';

function boardCredits(data) {
  const used = []; // [licence, name]
  const add = (licence, name) => {
    if (name && !used.some((u) => u[0] === licence && u[1] === name)) used.push([licence, name]);
  };
  const series = data.fsi_series || [];
  const sources = data.sources;
  if (sources && series.length) {
    const from = new Date(series[0].time).getTime();
    const to = new Date(series[series.length - 1].time).getTime() + 3600e3;
    const shown = (seg) => new Date(seg.from).getTime() < to && new Date(seg.to).getTime() > from;
    const stretches = [...(sources.segments || []), ...(sources.probability || [])].filter(shown);
    for (const seg of [...stretches, ...(sources.fills || [])]) {
      const credit = seg.credit || {};
      const name = seg.model === 'mosmix' ? 'DWD MOSMIX' : seg.name || credit.text;
      add(credit.licence || '', name);
      if (seg.via === 'openmeteo') add('CC BY 4.0', 'Open-Meteo');
    }
  } else {
    for (const c of data.credits || []) {
      add(c.licence || '', String(c.text).replace('Deutscher Wetterdienst (DWD)', 'DWD').replace(/ \(CC BY[^)]*\)/, ''));
    }
  }
  const observed = data.location && data.location.observed;
  if (data.current && observed) {
    if (observed.source === 'dwd') add(DWD_LICENCE, 'DWD observations');
    if (observed.source === 'noaa') add('Public domain (US government)', 'NOAA METAR');
  }
  const live = (data.warnings || []).some((w) => !(w.end && new Date(w.end).getTime() <= Date.now()));
  if (live) add(DWD_LICENCE, 'DWD warnings');
  if ((data.pollen || []).some((r) => r.warn)) add(DWD_LICENCE, 'DWD pollen');

  const rank = (licence) => {
    const i = LICENCE_ORDER.indexOf(licence);
    return i < 0 ? LICENCE_ORDER.length : i;
  };
  const groups = [];
  for (const [licence, name] of used) {
    let group = groups.find((g) => g.licence === licence);
    if (!group) groups.push((group = { licence, names: [] }));
    group.names.push(name);
  }
  // Open-Meteo last in its list: it carries the models, it did not make them.
  for (const group of groups) {
    group.names.sort((a, b) => (a === 'Open-Meteo') - (b === 'Open-Meteo'));
  }
  groups.sort((a, b) => rank(a.licence) - rank(b.licence) || a.licence.localeCompare(b.licence));
  return groups;
}

function renderCredits(data) {
  const host = $('foot-right');
  if (!host) return;
  const groups = boardCredits(data);
  if (!groups.length) return;
  host.innerHTML = '';
  const head = document.createElement('span');
  head.className = 'credit-head';
  head.textContent = 'Data';
  host.append(head);
  for (const group of groups) {
    const item = document.createElement('span');
    item.className = 'credit';
    if (group.licence) {
      const licence = document.createElement('small');
      licence.className = 'credit-licence';
      licence.textContent = LICENCE_SHORT[group.licence] || group.licence;
      item.append(licence);
    }
    const names = document.createElement('span');
    names.className = 'credit-names';
    group.names.forEach((name, i) => {
      // A name never breaks inside itself ("Open-|Meteo"); the list may wrap
      // between names.
      if (i) names.append(document.createTextNode(', '));
      const one = document.createElement('span');
      one.className = 'credit-name';
      one.textContent = name;
      names.append(one);
    });
    item.append(names);
    host.append(item);
  }
}

/** The footer, as separate pieces rather than one line joined with dots. */
function setFooter(parts, stale) {
  const host = $('foot-left');
  if (!host) return;
  host.innerHTML = '';
  for (const part of parts) {
    const span = document.createElement('span');
    span.textContent = part;
    host.append(span);
  }
  host.classList.toggle('stale', Boolean(stale));
}

/** One suit's forecast. */
async function fetchSuit(key, eventQuery) {
  const response = await fetch(`/api/summary?lang=en${eventQuery}&suit=${encodeURIComponent(key)}`, {
    cache: 'no-store',
  });
  if (!response.ok) throw new Error(`server ${response.status}`);
  return response.json();
}

async function load() {
  try {
    // ?event=<slug> puts an event's forecast on the board; without one it is
    // the venue in config.json. The event comes from ?event=<slug> or from
    // the address /e/<slug>/display.
    const asked = new URLSearchParams(location.search);
    const onPath = location.pathname.match(/^\/e\/([a-z0-9][a-z0-9-]*)\/display\/?$/);
    const wanted = asked.get('event') || (onPath ? onPath[1] : '');
    const eventQuery = /^[a-z0-9][a-z0-9-]*$/.test(wanted) ? `&event=${wanted}` : '';

    // Every suit at once: three small answers every five minutes. A suit
    // whose answer fails keeps its last one; only all three failing counts.
    const results = await Promise.all(
      suits.map((suit) =>
        fetchSuit(suit.key, eventQuery).then(
          (data) => ({ suit, data }),
          (error) => ({ suit, error })
        )
      )
    );
    const answered = results.filter((result) => result.data);
    if (!answered.length) throw results[0].error;
    for (const result of answered) payloads[result.suit.key] = result.data;
    if (!payloads[activeSuit().key]) suitIndex = suits.indexOf(answered[0].suit);
    // The weather, the warnings and the event are the same for every suit.
    const data = answered[0].data;

    const event = data.event || {};
    // The units the event's admin picked for its boards (Info kiosk in the
    // admin); what is left unset there is this browser's own choice.
    EFW_I18N.prefer(event.kiosk);
    // The event's clock for every time on the board, the big clock included.
    const zone = event.timezone || (data.location && data.location.timezone) || '';
    if (zone !== EFW_I18N.getZone()) {
      EFW_I18N.setZone(zone);
      tick();
    }
    const name = event.short_name || event.name;
    renderTitle(event.wordmark, name);
    document.title = name ? `Weather for ${name} – Weatherfur` : 'Info kiosk – Weatherfur';
    simple = VIEW ? VIEW === 'simple' : Boolean(event.kiosk && event.kiosk.view === 'simple');
    document.body.classList.toggle('is-simple', simple);
    setText('chart-head', simple ? 'Hour by hour' : 'Forecast, next 24 hours');
    renderBrand(event);

    // Unhide before drawing: the chart measures itself as it draws, and inside
    // a hidden screen every one of those measurements comes back zero.
    $('screen').hidden = false;
    $('boot').hidden = true;

    const mascotOn = !(data.site && data.site.mascot && data.site.mascot.enabled === false);
    if (mascotOn && !mascot && window.EFW_MASCOT) {
      mascot = EFW_MASCOT.attach($('score-tile'));
    }
    if (mascot) mascot.hide(!mascotOn);

    renderQr(data);
    renderCredits(data);
    renderAlerts(data);
    showSuit(false);
    // The first answer starts the turns; a refresh leaves them be, so the
    // lit chip's line and the turn stay together.
    if (!turnTimer) scheduleTurn();
    const first = payloads[suits[0].key] || data;
    renderEasterEgg(first.fsi && first.fsi.easter_egg);

    const parts = [];
    if (data.current) parts.push(`Observed ${clockPair(data.current.time_local)}`);
    parts.push(`Updated ${clockPair(new Date())}`);
    if (data.degraded.length) parts.push(`⚠️ Missing: ${data.degraded.join(', ')}`);
    const failed = results.filter((result) => result.error).map((result) => result.suit.name);
    if (failed.length) parts.push(`⚠️ Not updated: ${failed.join(', ')}`);
    setFooter(parts, data.degraded.length || failed.length);
  } catch (error) {
    // Keep the last good screen up rather than blanking the display; only the
    // footer admits that the data has stopped updating.
    console.error('EFW display refresh failed', error);
    if ($('screen') && $('screen').hidden !== false) {
      setText('boot', `Could not load weather data: ${error.message}. Retrying…`);
    } else {
      setFooter([`⚠️ Update failed at ${clockPair(new Date())}`, 'Showing the last known data'], true);
    }
  }
}

/* Bar widths and which range labels still fit are measured at render time, so a
   resize -- or a board turned between portrait and landscape -- has to redraw
   rather than reflow. */
let resizeTimer = null;

/* Units switched in another tab of this browser (the event page's footer):
   the board follows at once rather than at the next refresh. */
window.addEventListener('storage', (event) => {
  if (/^efw\.(unit|wind|clock)$/.test(event.key || '')) load();
});
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    drawTimeline();
    settle();
    placeSuits();
  }, 200);
});

load();
setInterval(load, REFRESH_MS);
