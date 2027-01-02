/* Weatherfur -- an event's forecast page (/e/<slug>, /radar, /maps).
   Author: laffiesphere. */

const REFRESH_MS = 5 * 60 * 1000;

/* Which event this page is for. The server only serves this document under
   /e/<slug>, so the slug is always there; the old single-venue addresses
   redirect (see app/routes/pages.py). */
const EVENT_MATCH = location.pathname.match(/^\/e\/([a-z0-9][a-z0-9-]*)(?:\/(radar|maps|crystal))?\/?$/);
const EVENT_SLUG = EVENT_MATCH ? EVENT_MATCH[1] : null;
const EVENT_BASE = EVENT_SLUG ? `/e/${EVENT_SLUG}` : '';
/* What the event page puts in front of every API call that is about it. */
const eventQuery = () => (EVENT_SLUG ? `&event=${EVENT_SLUG}` : '');
/** The reader's allergies, scored by the server (app/weather/allergy.py, 2026-12-13). */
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
  // The same over a list too old to be called current, with its time.
  const old = data && data.warnings_old_since;
  if ((old || !warnings.length) && issuer && !data.warnings_scope && /^https:\/\//.test(issuer.url || '')) {
    const box = document.createElement('p');
    box.className = 'warnings-elsewhere';
    box.append(document.createTextNode(`${old
      ? T('warnings.old', { issuer: issuer.short || issuer.name, when: EFW_I18N.time(old) })
      : T('warnings.elsewhere', { issuer: issuer.name })} `));
    const link = document.createElement('a');
    link.href = issuer.url;
    link.rel = 'noopener';
    link.target = '_blank';
    link.textContent = T('warnings.elsewhereLink');
    box.append(link);
    host.append(box);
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
 * (app/desk/furcasters.py): beside DWD's, never among them, with their name and
 * picture (static/warncard.js).
 */
function renderFurcasterWarnings(list) {
  const host = $('furcaster-warnings');
  if (!host) return;
  host.innerHTML = '';
  host.hidden = !list.length;
  for (const item of list) host.append(FW_WARN.card(item));
}

/** Forecasts a person signed (app/desk/forecasts.py), unfolded ones kept open
    when the page draws itself again. */
const openForecasts = new Set();

/** Who signed a forecast is asked there: nobody is named twice. */
function contactsBeside(list, contacts) {
  const named = new Set([].concat(...list.map((item) => (item.authors || []).map((a) => a.name))));
  return contacts.filter((c) => !named.has(c.name));
}

/** The furcasters' forecasts as cards. evlook.js puts them in its box; a page
    without a forecast to draw shows them on their own (renderForecasts). */
function forecastCards() {
  return FW_FORECAST.cards((latest && latest.furcaster_forecasts) || [], {
    contacts: (latest && latest.furcaster_contacts) || [],
    isOpen: (item) => openForecasts.has(item.id),
    onToggle: (item, open) => openForecasts[open ? 'add' : 'delete'](item.id),
  });
}

function askLine() {
  const list = contactsBeside((latest && latest.furcaster_forecasts) || [], (latest && latest.furcaster_contacts) || []);
  if (!list.length) return null;
  const line = document.createElement('p');
  line.className = 'ask-line';
  FW_ASK.contacts(line, list);
  return line;
}

/** On their own, while there is no forecast for evlook.js to draw. */
function renderForecasts(alone) {
  const host = $('furcaster-forecasts');
  const line = $('furcaster-contacts');
  if (!host || !line) return;
  const cards = alone ? forecastCards() : [];
  host.hidden = !cards.length;
  host.replaceChildren(...cards);
  FW_ASK.contacts(line, alone ? contactsBeside(latest.furcaster_forecasts || [], latest.furcaster_contacts || []) : []);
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
  nowFsi = fsi || null;
  nowMeta = {
    // The station's report does go missing, and then "current" is the
    // forecast: the weather hut (syncActs) goes grey.
    measured: Boolean(data.current && ['poi', 'metar', 'own'].indexOf(data.current.source) !== -1),
  };
}

/**
 * Which parts took points off the hour on show, and how many: the
 * temperature, the rain, the wind, the humidity.
 *
 * The score is the weighted mean of the parts, unless heat or rain is lower
 * on its own: either of those decides an hour by itself (app/weather/fsi.py). So a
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

/** The mascot's picture for a band (or "danger"), from config.json via the
    payload. A payload from before "danger" existed falls back to the band. */
function mascotImage(mood) {
  const images = latest && latest.site && latest.site.mascot && latest.site.mascot.images;
  return (images && images[mood]) || '/mascot/placeholder.svg';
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

const isNum = (value) => typeof value === 'number' && Number.isFinite(value);

/**
 * Readings from your own sensors at the venue, under the forecast's in
 * "Details" (evlook.js), or null.
 *
 * Only fresh ones arrive here (the server drops anything older than
 * measurements.max_age_seconds). They sit beside the station's numbers rather
 * than replacing them: the index is still scored from the station, and the two
 * are allowed to disagree.
 */
function venueReadings() {
  const list = (latest && latest.measurements) || [];
  if (!list.length) return null;
  const host = document.createElement('div');
  host.className = 'lk-venue';
  for (const reading of list) {
    const line = document.createElement('p');
    const temp = document.createElement('b');
    temp.textContent = EFW_I18N.temp(reading.temperature_c);
    const more = [
      isNum(reading.humidity_percent) ? fmt(reading.humidity_percent, 0, ' %') : '',
      isNum(reading.wind_speed_kmh) ? EFW_I18N.wind(reading.wind_speed_kmh) : '',
      isNum(reading.pressure_hpa) ? fmt(reading.pressure_hpa, 0, ' hPa') : '',
    ].filter(Boolean).map((words) => `, ${words}`).join('');
    line.append(`${T('venue.measuredAt', { place: reading.label || reading.sensor_id, time: EFW_I18N.time(reading.time) })} `, temp, more);
    host.append(line);
  }
  return host;
}

let conditionsByTime = new Map(); // ISO time -> the enriched entry from fsi_series
let nowFsi = null; // the current score
let nowMeta = { measured: false }; // whether a station reports right now

const hourEntry = (entry) => ({ ...entry, ...(conditionsByTime.get(entry.time) || {}) });

/* ---------- "Now": measured or forecast (2026-12-04, the user) ----------
   A station says what is and what fell; a forecast says what is likely. They
   were mixed (a "measured" hour with a chance of rain). The weather hut among
   the round buttons switches between them (2026-12-27). */
let nowView = 'forecast';

const showsMeasured = () => nowMeta.measured && nowView === 'measured';

/** This hour's forecast, or null when the forecast has none. */
function shownHour() {
  const at = EFW.hourStart(Date.now());
  const entry = ((latest && latest.fsi_series) || []).find((item) => EFW.hourStart(item.time) === at && isNum(item.score));
  return entry ? hourEntry(entry) : null;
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

/* ---------- Details (2026-12-27, the owner) ----------
   One page, with the readings and the hourly chart behind one word under the
   score, instead of a simple and a detailed view. Remembered in this browser,
   under the old switch's key: whoever had the details open keeps them. */
const VIEW_KEY = 'efw.view2';
let detailsOpen = false;
try { detailsOpen = localStorage.getItem(VIEW_KEY) === 'full'; } catch (e) { /* private mode */ }

function setDetails(open) {
  detailsOpen = open;
  try { localStorage.setItem(VIEW_KEY, open ? 'full' : 'easy'); } catch (e) { /* private mode */ }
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

/**
 * A part of a day summed up: its index (the mean of its hours), the band's
 * colour, its warmest hour and its words.
 *
 * The server sends this as the day's `day_parts` (app/weather/verdict.py), made from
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
  style: 'https://tiles.openfreemap.org/styles/positron',
  attribution:
    '<a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a>, data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
};
const RASTER_FALLBACK = {
  url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  max_zoom: 19,
  invert: true,
};

function isDefaultGround() {
  return /basemap\.?de/i.test(basemapSettings().url || '');
}

/** The tiles under both maps for this place, and whether they are our own
    config's (Germany, or a site that set other tiles) or the world map. */
function groundFor(data) {
  const settings = basemapSettings();
  if (!isDefaultGround() || inGermany(data)) return { tiles: settings, own: true };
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

function basemapLayer(own) {
  const settings = own || basemapSettings();
  return L.tileLayer(settings.url, {
    maxZoom: settings.max_zoom || 18,
    attribution: settings.attribution || '',
    // The site is dark; a light basemap is inverted to match it, in CSS and on
    // this layer alone, so the radar and the fields keep their real colours.
    // Asked for the way tileNames asks, so each tile is fetched once.
    crossOrigin: isDefaultGround() ? 'anonymous' : false,
    className: settings.invert ? 'basemap is-inverted' : 'basemap',
  });
}

/* The names on the model map (2026-12-31, the owner: "the names of the cities
   fade under the map"). Both grounds carry their names inside the picture, so
   the model's colours covered them. The field layer draws land, coasts, rivers
   and borders itself; all the ground still gave was names and streets. So the
   model map takes only those two from OpenFreeMap and puts them above the
   colours (350) and lines (360) of fieldlayer.js, below the venue's marker. */
const NAMES_PANE = 'names';

const isCountry = (layer) => layer.id.startsWith('label_country');

/** Countries in the reader's language, towns as their own signs say it:
    Wrocław, not Breslau. */
function placeName(layer) {
  const own = isCountry(layer) ? [['get', `name:${EFW_I18N.getLang()}`], ['get', 'name_en']] : [];
  return ['case', ['has', 'name:nonlatin'],
    ['concat', ['get', 'name:latin'], '\n', ['get', 'name:nonlatin']],
    ['coalesce', ...own, ['get', 'name']]];
}

const isPlace = (layer) => layer.type === 'symbol' && layer['source-layer'] === 'place';

function namesStyle(style, withStreets) {
  // Not the states: on a phone their capitals took the room of the towns.
  const names = style.layers.filter((layer) => isPlace(layer) && layer.id !== 'label_state');
  if (!names.length) throw new Error('no place names in the map style');
  for (const layer of names) {
    layer.layout['text-field'] = placeName(layer);
    // A firm white edge: the colours below can be anything.
    Object.assign(layer.paint, { 'text-color': '#14181f', 'text-halo-color': '#fff', 'text-halo-width': 1.6, 'text-halo-blur': 0.4 });
  }
  const streets = {
    id: 'streets',
    type: 'line',
    source: names[0].source,
    'source-layer': 'transportation',
    minzoom: 8,
    filter: ['match', ['get', 'class'], ['motorway', 'trunk', 'primary', 'secondary'], true, false],
    paint: { 'line-color': '#14181f', 'line-opacity': 0.3, 'line-width': ['interpolate', ['linear'], ['zoom'], 8, 0.6, 14, 3] },
  };
  return Object.assign({}, style, { layers: withStreets ? [streets, ...names] : names });
}

/** OpenFreeMap's style, once MapLibre can draw it. */
function loadVectorStyle() {
  if (!hasWebGL()) return Promise.reject(new Error('no WebGL'));
  const style = fetch(VECTOR_BASEMAP.style).then((response) => {
    if (!response.ok) throw new Error(`map style ${response.status}`);
    return response.json();
  });
  return Promise.all([style, loadMapLibre()]).then(([json]) => json);
}

/** Above the weather, below the venue's marker; clicks go through. */
function namesPane(leaflet) {
  const pane = leaflet.createPane(NAMES_PANE);
  pane.style.zIndex = '380';
  pane.style.pointerEvents = 'none';
}

function drawNames(leaflet, style, className) {
  namesPane(leaflet);
  const names = L.maplibreGL({ style, className, pane: NAMES_PANE, attributionControl: false }).addTo(leaflet);
  document.addEventListener('fw:lang', () => {
    const gl = names.getMaplibreMap();
    for (const layer of gl.getStyle().layers) {
      if (isCountry(layer)) gl.setLayoutProperty(layer.id, 'text-field', placeName(layer));
    }
  });
}

/** Names and streets above the model's colours. Without WebGL, or when they
    do not load, the ground of the radar map goes underneath instead. */
function addNames(leaflet) {
  loadVectorStyle()
    .then((style) => {
      drawNames(leaflet, namesStyle(style, true), '');
      leaflet.attributionControl.addAttribution(VECTOR_BASEMAP.attribution);
    })
    .catch((error) => {
      console.warn('EFW: no names above the map, using the ground below it', error);
      addGround(leaflet, groundFor(latest));
    });
}

/* The same for the radar, which keeps its ground: the names once more, above
   the rain. basemap.de's are part of its picture, but nothing else in it is
   as dark (names below 65 of 255, road signs from 95, roads from 110), so
   they can be taken out of it. */
const NAME_INK = { full: 65, none: 88 };

function keepNames(ctx, size) {
  const image = ctx.getImageData(0, 0, size.x, size.y);
  const d = image.data;
  for (let i = 0; i < d.length; i += 4) {
    const light = (d[i] + d[i + 1] + d[i + 2]) / 3;
    const ink = (NAME_INK.none - light) / (NAME_INK.none - NAME_INK.full);
    d[i + 3] *= Math.max(0, Math.min(1, ink));
  }
  ctx.putImageData(image, 0, 0);
}

function tileNames(leaflet, settings) {
  const Names = L.GridLayer.extend({
    createTile(coords, done) {
      const size = this.getTileSize();
      const tile = L.DomUtil.create('canvas');
      tile.width = size.x;
      tile.height = size.y;
      const picture = new Image();
      picture.crossOrigin = 'anonymous'; // or its pixels may not be read
      picture.onload = () => {
        const ctx = tile.getContext('2d', { willReadFrequently: true });
        ctx.drawImage(picture, 0, 0, size.x, size.y);
        keepNames(ctx, size);
        done(null, tile);
      };
      picture.onerror = () => done(new Error('no tile'), tile);
      picture.src = L.Util.template(settings.url, coords);
      return tile;
    },
  });
  namesPane(leaflet);
  new Names({ pane: NAMES_PANE, className: 'names-over is-cut', maxZoom: settings.max_zoom || 18 }).addTo(leaflet);
}

/** The vector ground without its names, and those above the rain. */
function vectorGround(leaflet, settings) {
  loadVectorStyle()
    .then((style) => {
      const names = namesStyle(style, false); // throws before anything is drawn
      const ground = Object.assign({}, style, { layers: style.layers.filter((layer) => !isPlace(layer)) });
      L.maplibreGL({ style: ground, className: 'basemap is-inverted', attributionControl: false }).addTo(leaflet);
      drawNames(leaflet, names, 'names-over');
      leaflet.attributionControl.addAttribution(settings.attribution);
    })
    .catch((error) => {
      console.warn('EFW: no vector map, using raster tiles', error);
      basemapLayer(RASTER_FALLBACK).addTo(leaflet);
    });
}

/** The model map's ground with its names in it, and ours where it has none. */
function addGround(leaflet, ground) {
  // The world's land comes from the field layer (fieldlayer.js); Europe's
  // file only names the cities here. OSM's tiles name their own towns.
  if (window.FW_EUROPE) FW_EUROPE.addTo(leaflet, { cities: ground.own, land: !window.FW_FIELD });
  const tiles = basemapLayer(ground.own ? ground.tiles : RASTER_FALLBACK).addTo(leaflet);
  if (modelMeter) modelMeter.follow(tiles);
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
    if (isDefaultGround()) tileNames(map, ground.tiles);
    map.attributionControl.addAttribution(window.FW_EUROPE ? FW_EUROPE.ATTRIBUTION : '');
  } else {
    vectorGround(map, ground.tiles);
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
    if (baseLayer) radarMeter.follow(baseLayer);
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
  showRaincast(source);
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
    radarStatus();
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
      } else if (changed && !radarAhead) {
        radarLayer.setUrl(info.tiles);
      }
      radarStatus();
      if (raincast && (changed || !radarAhead)) raincast.refresh();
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
  if (raincast) raincast.refresh();
  radarLayer.setParams({ _t: radarStamp(source) });
  radarStatus();
}

/* DWD's own radar forecast (raincast.js), where the admin switched it on: the
   row under the map picks a time, and the same layer shows it. */
let raincast = null;
let radarAhead = null; // the forecast time on the map in ms; null is the radar itself

function radarStatus() {
  $('radar-status').classList.toggle('is-ahead', Boolean(radarAhead));
  const source = radarSourceOf(radarSourceId);
  if (!radarAhead && source && source.kind === 'tiles') {
    if (operaInfo) operaStatus(operaInfo);
    return;
  }
  text($('radar-status'), radarAhead
    ? T('radar.forecast', { time: EFW_I18N.time(new Date(radarAhead)) })
    : T('radar.updated', { time: EFW_I18N.time(new Date()) }));
}

let aheadLayer = null; // a forecast from another service than the radar's own

function showRaincast(source) {
  radarAhead = null;
  dropAhead();
  $('radar-status').classList.remove('is-ahead');
  $('toggle-lightning').disabled = false;
  if (raincast) raincast.hide();
  raincast = null;
  if (!source || !window.FW_RAINCAST || !(source.forecast_minutes || source.frames)) return;
  raincast = FW_RAINCAST.create($('raincast'), {
    minutes: source.forecast_minutes,
    later: source.later,
    frames: source.frames,
    scan: source.kind === 'tiles',
    url: `/api/radar/nowcast?source=${source.id}${eventQuery()}`,
    pick: showRadarTime,
  });
  raincast.show();
}

function dropAhead() {
  if (aheadLayer) map.removeLayer(aheadLayer);
  aheadLayer = null;
}

/** The map at a forecast time (`at` in ms, null for the radar itself).
    `picture` is the server's frame, where it names them (raincast.js). */
function showRadarTime(at, picture) {
  radarAhead = at;
  // The flashes are what has happened: over a picture of later they would lie.
  if (lightning && $('toggle-lightning').checked) {
    if (at) lightning.hide();
    else lightning.show();
    $('lightning-note').hidden = Boolean(at);
  }
  $('toggle-lightning').disabled = Boolean(at);
  const source = radarSourceOf(radarSourceId);
  if (!radarLayer || !source) return;
  if (source.kind === 'tiles') {
    // A dry hour has no pictures of its own: the empty scan is right for it.
    radarLayer.setUrl((at && picture && picture.tiles) || operaInfo.tiles);
  } else if (source.ahead) {
    showAhead(source.ahead, at ? picture.time : null);
  } else {
    delete radarLayer.wmsParams.time;
    radarLayer.setParams({ _t: radarStamp(source), ...(at ? { time: FW_RAINCAST.iso(at) } : {}) });
  }
  radarStatus();
}

/** Another service's forecast in place of the radar, which waits unseen. */
function showAhead(ahead, time) {
  radarLayer.setOpacity(time ? 0 : 0.75);
  if (!time) {
    dropAhead();
    return;
  }
  if (aheadLayer) {
    aheadLayer.setParams({ time });
    return;
  }
  aheadLayer = L.tileLayer.wms(ahead.url, {
    layers: ahead.layer, format: 'image/png', transparent: true, version: '1.3.0', opacity: 0.75,
    attribution: ahead.attribution, time,
  }).addTo(map);
  if (radarMeter) radarMeter.follow(aheadLayer);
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
let mapWanted = ''; // the one to go back to where it has the map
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
   every score (app/weather/allergy.py, ?allergy= beside ?suit=), so the card, the
   bars and the days agree; the page only says which are on: under the menu
   entry, in a note beside "Simple | Details", and in the details. */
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

/** The entry's line in the list, and the note over the page. */
function renderAllergyNote(info, chosen) {
  const entry = $('ev-menu-allergy');
  if (entry) {
    // The venue page, or a server from before allergies: no entry. Before
    // the first answer (undefined) it stays, so the list does not jump.
    if (info !== undefined) entry.hidden = !info;
    if (entry.hidden) fold(entry, false);
  }
  text($('allergy-sub'), chosen.length ? allergyNames(chosen) : '');
  const note = $('allergy-note');
  if (!note) return;
  note.hidden = !info || !chosen.length;
  if (note.hidden) return;
  note.textContent = `${T('ev.scoredFor')} ${allergyNames(chosen)}${allergyMissing(info, chosen) ? ` (${T('allergy.noData')})` : ''}`;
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
    syncModelHours();
    updateModel();
  }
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
  followSize(modelMap);
  if (window.FW_FIELD) FW_FIELD.watermark(modelMap);
  const con = modelInfo.place;
  if (con && window.FW_FIELD && FW_FIELD.place) FW_FIELD.place(modelMap, con.latitude, con.longitude);
  // A site's own tiles (config.json) stay under the colours, names and all:
  // only the site knows what they show.
  if (window.FW_FIELD && isDefaultGround()) addNames(modelMap);
  else addGround(modelMap, groundFor(latest));
  modelMap.attributionControl.addAttribution(window.FW_EUROPE ? FW_EUROPE.ATTRIBUTION : '');
  if (window.FW_MAPCREDIT) FW_MAPCREDIT.below(modelMap, container);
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
  mapWanted = mapModel;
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

/** Kind first: from the reader's own model (or the one the page opened with)
    if that has it, else from the one on show, else from the sharpest. */
function pickMapKind(key) {
  stopModelPlay();
  const before = isPollen() ? null : mapTimes()[modelStep];
  modelParam = key;
  if (key !== 'pollen' && window.FW_MAPPICK) {
    const fits = FW_MAPPICK.modelsFor(offeredMapModels(), key);
    const best = [mapWanted, mapModel].find((id) => fits.some((m) => m.id === id));
    if (fits.length) mapModel = best || fits[0].id;
  }
  realignStep(before);
  buildModelTabs();
  syncModelHours();
  updateModel();
}

function pickMapModel(id) {
  stopModelPlay();
  const before = isPollen() ? null : mapTimes()[modelStep];
  mapModel = id;
  mapWanted = id;
  // A model without the parameter on show (greyed in the column, 2026-12-04)
  // brings its own first one; pollen gives way to the weather.
  const chosen = offeredMapModels().find((m) => m.id === id);
  if (chosen && window.FW_MAPPICK) modelParam = FW_MAPPICK.kindFor(chosen, isPollen() ? '' : modelParam, modelInfo && modelInfo.order);
  try { localStorage.setItem('efw.mapModel', mapModel); } catch (e) { /* private mode */ }
  realignStep(before);
  legendParam = null;
  buildModelTabs();
  syncModelHours();
  updateModel();
}

/** The names of the picker's sections, and the maps' short names in them. */
function mapPickWords(kinds) {
  const sections = {};
  for (const s of ['weather', 'temperature', 'rain', 'wind', 'upper', 'pollen']) sections[s] = T(`maps.sec.${s}`);
  const short = {};
  for (const k of kinds) if (T(`maps.short.${k.key}`).indexOf('maps.') !== 0) short[k.key] = T(`maps.short.${k.key}`);
  return { model: T('maps.model'), sections, short };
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
    // Only what there is a map for (2026-12-27): nothing greyed out.
    const kinds = modelParams().map((key) => ({ key, label: label(key), free: key === 'pollen' }));
    const daily = kinds.find((k) => k.free);
    if (daily) daily.label = `${T(`model.${pollenSpecies()}`)}, ${T('maps.pollenDaily')}`;
    const extra = $('map-switches');
    FW_MAPPICK.easy(
      tabs,
      { kinds, kind: modelParam, offered: offeredMapModels(), model: mapModel },
      { kind: pickMapKind, model: pickMapModel },
      mapPickWords(kinds),
      { menu: $('map-model'), extra: extra && !extra.hidden ? extra : null }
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
    syncModelHours();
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
  return FW_MAPPICK.lead(mapTimes(), step, T('model.now'));
}

function stepTitle(step) {
  if (isPollen()) return T('model.daysAhead', { n: step });
  const when = mapTimes()[step];
  return when ? EFW_I18N.dateTime(when, { weekday: 'short' }) : '';
}

/** One button per forecast step, "now" and then +1, +2, +3 … (mappick.js,
    shared with the furcaster desk), the one on show marked. */
function syncModelHours() {
  const host = $('model-hours');
  if (!host) return;
  host.setAttribute('aria-label', T(isPollen() ? 'model.stepDay' : 'model.step'));
  FW_MAPPICK.hours(host, {
    count: modelMaxStep() + 1,
    step: modelStep,
    label: stepLabel,
    title: stepTitle,
    stateOf: modelStepState,
    failed: T('model.stepFailed'),
  }, (step) => {
    stopModelPlay(); // picking a step by hand means you want to stay on it
    modelStep = step;
    updateModel();
  });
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
      // Under the borders and the names drawn on top.
      pane: modelField ? 'fwfield' : 'overlayPane',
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
   `event` block /api/summary adds for /e/<slug> (app/cons/events.py). */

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

/** The event's pages, as tabs and in the list: grey out an entry that has
    nothing to show, with why on it. Its words follow the language. */
function syncTabs(event, forecastAvail, crystalAvail) {
  lastTabs = [event, forecastAvail, crystalAvail];
  $('ev-menu').setAttribute('aria-label', T('ev.menu'));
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
  for (const link of document.querySelectorAll('[data-page-link]')) {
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
      : T(TAB_NAMES[name]);
    // Beside a grey entry, why it is grey (the list has room for it).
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
  placeTabs();
}

function renderEvent(data) {
  const event = data.event || {};
  const statusCard = $('event-status');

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
  // Made up, or a preview: a yellow word. What it means is a tap away
  // (2026-12-27, the owner), not a paragraph over the forecast.
  const sample = $('ev-sample');
  if (sample) {
    sample.hidden = !event.sample;
    text($('ev-sample-note'), event.sample ? previewNote(data) || T('ov.sampleNote') : '');
    if (!event.sample) $('ev-sample-note').hidden = true;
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
  // The Crystal ball tab: the summary in the front page's slots, the weeks,
  // the sources and the big picture closed under it.
  const lrSlots = $('lr-slots');
  if (lrSlots && window.FW_LONGRANGE) {
    lrSlots.hidden = !crystalAvail || !FW_LONGRANGE.slots(lrSlots, event, data.bands, { easy: false });
  }
  const none = $('crystal-none');
  if (none) {
    none.hidden = crystalAvail || !event.slug;
    text($('crystal-none-title'), status === 'past' ? T('ev.pastTitle') : T('ev.tabNoCrystal'));
    text($('crystal-none-body'), status === 'past' ? T('ev.pastBody') : T('ev.noCrystalBody', { event: event.short_name || event.name || '' }));
  }
  // The forecast tab is only reached without a forecast when there is no
  // crystal ball either: then the status card says why.

  document.body.classList.toggle('no-forecast', !forecast);
  document.body.classList.toggle('no-scores', !forecast && !crystalAvail);
  $('ev-longrange').hidden = true; // renderEventSummary shows it when there are such days

  if (forecast && event.slug) renderEventSummary(data);
  if (window.FW_FEEDBACK) FW_FEEDBACK.show(forecast && event.slug ? event.slug : null);
  return { forecast, live, held };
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

/** Under the days: the days not in range yet, and which models the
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

/* ---------- The three round buttons (2026-12-27, the owner) ----------
   The list (everything else about this event), the suit the scores are for
   and the weather hut (measured or forecast). They stand at the right of
   "now" on a phone, else at the end of the tabs' line, with their names. */

/** The suit as the button's disc says it: white, half and half, or grey. */
const SUIT_STEPS = ['fullsuit', 'partial', 'none'];
function suitStep(key) {
  return key === 'fullpartial' || key === 'custom' ? 'partial' : key; // some of a suit
}

function syncActs() {
  const key = FW_SUIT.keyOf(FW_SUIT.get());
  const name = FW_SUIT.presetName(key);
  for (const button of document.querySelectorAll('[data-suit-step]')) {
    button.dataset.suitStep = suitStep(key);
    button.setAttribute('aria-label', T('ev.suitButton', { suit: name }));
    button.title = button.getAttribute('aria-label');
  }
  text($('ev-suit-name'), name);

  const hut = $('ev-hut');
  if (!hut) return;
  const on = showsMeasured() && !(window.FW_LOOK && FW_LOOK.picked());
  hut.setAttribute('aria-pressed', String(on));
  hut.setAttribute('aria-disabled', String(!nowMeta.measured));
  hut.setAttribute('aria-label', !nowMeta.measured ? T('now.noStation') : T(on ? 'ev.hutMeasured' : 'ev.hutForecast'));
  hut.title = hut.getAttribute('aria-label');
  text($('ev-hut-name'), T(on ? 'now.measured' : 'now.forecast'));
  $('ev-hut-name').dataset.now = T('ev.hutNow'); // before it in the side menu, which has a page "Forecast" too
}

/** What a round button just did, in a word beside it, for a moment. */
let sayTimer = null;
function sayAt(button, words) {
  const tip = $('ev-tip');
  if (!tip) return;
  const frame = tip.offsetParent;
  tip.textContent = words;
  tip.classList.add('is-on');
  if (frame) {
    const box = frame.getBoundingClientRect();
    const own = button.getBoundingClientRect();
    tip.style.top = `${Math.round(own.top - box.top + own.height / 2)}px`;
    tip.style.right = SIDE_MENU.matches ? 'auto' : `${Math.round(box.right - own.left + 8)}px`;
    tip.style.left = SIDE_MENU.matches ? `${Math.round(own.right - box.left + 8)}px` : 'auto';
  }
  clearTimeout(sayTimer);
  sayTimer = setTimeout(() => tip.classList.remove('is-on'), Math.max(1600, words.length * 70));
}

function initSuit() {
  // The parts one by one, in the list behind the first button.
  const host = $('ev-suit-picker');
  if (host) suitPicker = FW_SUIT.mount(host);
  for (const button of document.querySelectorAll('[data-suit-step]')) {
    button.addEventListener('click', () => {
      const at = SUIT_STEPS.indexOf(suitStep(FW_SUIT.keyOf(FW_SUIT.get())));
      const next = SUIT_STEPS[(at + 1) % SUIT_STEPS.length];
      FW_SUIT.set(FW_SUIT.PRESETS[next]);
      if (button.closest('.ev-acts') && NARROW.matches) sayAt(button, FW_SUIT.presetName(next)); // a wide screen has the name beside it
    });
  }
  FW_SUIT.onChange(() => {
    syncActs();
    if (suitPicker) suitPicker.refresh();
    load();
  });
  const hut = $('ev-hut');
  if (hut) {
    hut.addEventListener('click', () => {
      if (!nowMeta.measured) {
        sayAt(hut, T('now.noStation'));
        return;
      }
      // With a day or an hour picked it shows neither: a tap asks for "measured".
      nowView = hut.getAttribute('aria-pressed') === 'true' ? 'forecast' : 'measured';
      FW_LOOK.unpick();
      FW_LOOK.draw();
      syncActs();
      if (NARROW.matches) sayAt(hut, T(nowView === 'measured' ? 'now.measured' : 'now.forecast'));
    });
  }
  $('ev-slim-go').addEventListener('click', () => FW_LOOK.toTop());
  const sample = $('ev-sample');
  sample.addEventListener('click', () => {
    const note = $('ev-sample-note');
    note.hidden = !note.hidden;
    sample.setAttribute('aria-expanded', String(!note.hidden));
  });
  syncActs();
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
      syncActs();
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

  conditionsByTime = new Map((data.fsi_series || []).map((entry) => [entry.time, entry]));

  renderHeader(data);
  startClock(); // after setZone above: the con's time, not the reader's
  const phase = renderEvent(data);
  renderAllergy(data);
  renderWarnings(phase.held ? [] : data.warnings, data);
  renderFurcasterWarnings(data.furcaster_warnings || []);
  renderForecasts(!phase.forecast || !(data.daily || []).length);
  if (!phase.forecast) {
    if (window.FW_LOOK) FW_LOOK.clear();
    placeActs();
    renderFooterMeta(data);
    return; // nothing to forecast yet, or any more: the status card says why
  }
  renderFSI(data);

  renderLook(data);
  renderModelLegend();
  if (modelInfo) {
    // All of these carry generated text, so they follow the language.
    buildModelTabs();
    syncModelHours();
    syncModelPlay();
  }
  syncActs();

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
/** The forecast itself (evlook.js): now, the furcaster's words, the days. */
function renderLook(data) {
  if (!window.FW_LOOK) return;
  FW_LOOK.render(data, {
    DAY_PARTS, fullDay, hourEntry, skyFor, partSummary, dayName, eventDays, roleLabel,
    shownHour, measured: showsMeasured, mascotImage, clockPlace, suitParts, pointsLost, quantity,
    details: () => detailsOpen, setDetails, changed: syncActs,
    furcasts: forecastCards, askLine, venue: venueReadings,
    pollenLine: (load) => T('allergy.day', { what: pollenWords(load) }),
  });
  placeActs();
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
   The time where the con is, ticking, in the line over "now" (evlook.js). */

let clockTimer = null;

/** The place the clock names: the con's city, else the forecast's place. */
function clockPlace(data) {
  return dig(data, 'event', 'location', 'city') || dig(data, 'location', 'name') || '';
}

/** Keeps the clock right: it is redrawn as each minute turns, not every
    second (whole minutes are all it shows). */
function startClock() {
  clearTimeout(clockTimer);
  if (window.FW_LOOK) FW_LOOK.tick();
  clockTimer = setTimeout(startClock, 60000 - (Date.now() % 60000) + 50);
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
let drawnWidth = window.innerWidth;
window.addEventListener('resize', () => {
  // A phone's address bar sliding away changes only the height.
  if (window.innerWidth === drawnWidth) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    drawnWidth = window.innerWidth;
    if (latest) render(latest);
  }, 200);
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
/* On the tabs and in the list: short, the page's own heading says the rest. */
const TAB_NAMES = { home: 'nav.home', crystal: 'nav.crystal', radar: 'ev.tabRadar', maps: 'ev.tabMaps' };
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
  for (const link of document.querySelectorAll('[data-page-link]')) {
    const on = link.dataset.pageLink === page;
    link.classList.toggle('active', on);
    if (on) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  placeTabs();
  placeActs();
  syncDocumentTitle();
  startPage();
}

/* ---------- The tabs and the list (2026-12-27, the owner) ----------
   On a phone three tabs: the forecast (the crystal ball while there is none),
   the maps and the radar; everything else is in the list behind the first
   round button. From a tablet up there is room, so nothing hides: the pages
   are all tabs, the rest stands beside the round buttons (placeList). On a
   computer the same line is a menu down the left side, icons and words
   (evlook.css). The page on show always has its tab. */

/** Shares the forecast and the crystal ball out between the tabs and the list. */
function placeTabs() {
  const tabs = $('ev-menu');
  const list = $('ev-list');
  if (!tabs || !list) return;
  const [event, forecastAvail, crystalAvail] = lastTabs || [{}, true, false];
  const link = (name) => document.querySelector(`[data-page-link="${name}"]`);
  const put = (node, home, before) => { if (node.parentElement !== home) home.insertBefore(node, before); };
  const crystalFirst = crystalAvail && Boolean(window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event));
  const crystalTab = page === 'crystal' || crystalFirst || (crystalAvail && (!forecastAvail || !NARROW.matches));
  const homeTab = page === 'home' || forecastAvail || !crystalAvail || !NARROW.matches;
  put(link('home'), homeTab ? tabs : list, homeTab ? tabs.firstElementChild : list.firstElementChild);
  put(link('crystal'), crystalTab ? tabs : list, crystalTab ? link('maps') : $('ev-allergy-at'));
}

/** Where the round buttons stand: over "now" on a phone, with the pages as
    the first of them (2026-12-27, the owner), else in the tabs' line. Moved only when that changes, so a tap never loses its button. */
const NARROW = window.matchMedia('(max-width: 719px)');
const SIDE_MENU = window.matchMedia('(min-width: 1000px)');
function placeActs() {
  const acts = $('ev-acts');
  if (!acts) return;
  const tabs = $('ev-menu');
  if (NARROW.matches && tabs.parentElement !== acts) acts.prepend(tabs);
  if (!NARROW.matches && tabs.parentElement === acts) $('ev-bar').prepend(tabs);
  const beside = NARROW.matches && page === 'home' && document.body.classList.contains('has-look');
  const home = beside ? $(latest ? 'ev-stage' : 'sk-stage') : $('ev-bar');
  if (acts.parentElement !== home) home.append(acts);
  if (home.lastElementChild !== $('ev-tip')) home.append($('ev-tip'));
}

/** The list's entries: in the list on a phone; on anything wider the climate
    is a tab and the others stand with the round buttons (2026-12-27, the
    owner: no overflow menu there). */
function placeList() {
  const list = $('ev-list');
  const wide = !NARROW.matches;
  const put = (id, home, before) => {
    const node = $(id);
    if (node && node.parentElement !== home) home.insertBefore(node, before);
  };
  if ($('ev-sheet').open) $('ev-sheet').close();
  put('ev-menu-climate', wide ? $('ev-menu') : list, wide ? null : list.firstElementChild);
  put('ev-menu-suit', wide ? $('ev-acts') : list, $(wide ? 'ev-hut' : 'suit-panel'));
  put('ev-menu-allergy', wide ? $('ev-acts') : list, wide ? null : $('allergy-panel'));
  put('display-link', wide ? $('ev-acts') : list, null);
  placeTabs();
  placeActs();
}

/** An entry of the list that opens in place: its panel and its state. */
function fold(entry, open) {
  const panel = $(entry.getAttribute('aria-controls'));
  if (panel) panel.hidden = !open;
  entry.setAttribute('aria-expanded', String(open));
}

/** The list: a sheet from the foot of a phone. On a wide screen a small panel
    under `entry`, with only what that opens. */
function openList(entry) {
  const sheet = $('ev-sheet');
  if (!sheet || sheet.open) return;
  for (const other of FOLDS.map($)) fold(other, other === entry);
  text($('ev-sheet-title'), NARROW.matches || !entry ? T('ev.more') : entry.querySelector('.tab-name').textContent);
  const own = (NARROW.matches || !entry ? $('ev-list-btn') : entry).getBoundingClientRect();
  // Beside the menu at the left of a computer, else under what was pressed.
  sheet.style.setProperty('--at-left', `${Math.round(own.right + 12)}px`);
  sheet.style.setProperty('--at-top', `${Math.round(SIDE_MENU.matches ? Math.max(16, Math.min(own.top, window.innerHeight - 420)) : own.bottom + 8)}px`);
  sheet.style.setProperty('--at-right', `${Math.max(16, Math.round(document.documentElement.clientWidth - own.right))}px`);
  sheet.showModal();
  if (entry && NARROW.matches) entry.focus();
}

const FOLDS = ['ev-menu-allergy', 'ev-menu-suit']; // the entries with a panel

function initList() {
  const sheet = $('ev-sheet');
  if (!sheet) return;
  $('ev-list-btn').addEventListener('click', () => openList());
  $('allergy-note').addEventListener('click', () => openList($('ev-menu-allergy')));
  for (const entry of FOLDS.map($)) {
    entry.addEventListener('click', () => {
      if (NARROW.matches) fold(entry, entry.getAttribute('aria-expanded') !== 'true');
      else openList(entry);
    });
  }
  sheet.addEventListener('close', () => { for (const entry of FOLDS.map($)) fold(entry, false); });
  sheet.addEventListener('click', (event) => {
    // The ground beside the sheet, or a page that opens, closes it; a grey
    // entry only says why.
    const link = event.target.closest('a');
    if (event.target === sheet || event.target.closest('.ev-sheet-close') || (link && !link.classList.contains('is-off'))) sheet.close();
  });
}

/** A map draws for the size it was made at. Its card settles only once the
    picker and the key are in it, and changes with the menu beside it. */
function followSize(leaflet) {
  if (!leaflet || leaflet.followed || !window.ResizeObserver) return;
  leaflet.followed = new ResizeObserver(() => leaflet.invalidateSize());
  leaflet.followed.observe(leaflet.getContainer());
}

/** Bring up whatever the page on show needs, once the data is in. */
function startPage() {
  if (page !== 'maps') stopModelPlay(); // nobody is watching it
  if (!latest) return;

  if (page === 'radar') {
    initMap(latest);
    // A map set up while hidden, or resized while away, has the wrong size.
    if (map) map.invalidateSize();
    followSize(map);
    refreshRadar();
  }
  if (page === 'maps') {
    if (modelMap) modelMap.invalidateSize();
    initModel(); // fetches /api/model the first time only
    updateModel();
  }
}

function initPages() {
  initList();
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
  placeList();
  if (NARROW.addEventListener) NARROW.addEventListener('change', placeList);
  else NARROW.addListener(placeList); // Safari before 14
  showPage(page);
}

EFW_I18N.apply();
initPreferences();
initPages();
initSuit();
renderAllergyNote(undefined, EFW_I18N.getAllergies());
initOffline();
load();
setInterval(refreshIfDue, REFRESH_MS);
document.addEventListener('visibilitychange', refreshIfDue);
