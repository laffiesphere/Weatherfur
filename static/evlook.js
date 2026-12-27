/* How an event's forecast is drawn (2026-12-27, the owner: much simpler,
   above all on a phone). One page for every screen; it replaces the
   timetable, the board and the switch between "Simple" and "Details".

     now       the hour it is, in the middle: headline, temperature, index and
               rain. What costs points wears the index's colour, so there is
               no "Why this score?" any more
     Details   six readings under the score, and the day's hourly chart
     the box   the furcaster's forecast ("Furcast") first, the summary second
     the days  a card per day; a part of a day tapped shows in "now"
     the bar   once "now" has scrolled away on a phone, a slim line of it

   Colour means the index and nothing else, but for the blue of rain. The
   words are the server's (app/verdict.py), but for the summary, which is put
   together here (summaryText).

   app.js draws the page and then calls FW_LOOK.render(data, kit); `kit`
   holds the helpers of app.js used here, so this file needs nothing from
   it behind its back. ES2018: see tests/test_frontend_syntax.py. */
window.FW_LOOK = (function () {
  'use strict';

  const HOUR = 3600 * 1000;
  const SVG = 'http://www.w3.org/2000/svg';
  const MARGIN_DRY = 10; // % chance of rain below which it is not worth a word

  const WORDS = {
    en: {
      now: 'Now, {time} in {place}', nowShort: 'Now', measuredAt: 'Measured at {time}', measuredShort: 'Measured', back: 'Back to now', toTop: 'Back to the top',
      details: 'Details', furcast: 'Furcast', words: 'Furcast and summary', days: 'The days', summary: 'Summary',
      chanceOf: 'chance of rain', lastHour: 'last hour', nothing: 'Nothing reported', scoreAria: '{score} out of 10',
      rainChance: '{p}% chance of rain', daytime: 'daytime', thunderChance: '{p}% chance of a thunderstorm',
      thunder: 'Thunderstorms are possible {when}.',
      highLow: 'High {high}, low {low}',
      best: 'The best time to be outside is {when}, from {from} to {to}.',
      // The summary (summaryText): the temperatures, the rain, the best time.
      feel: { cold: 'cold', cool: 'cool', mild: 'mild', warm: 'warm', hot: 'hot' }, temps: 'It will be {feel}, with temperatures from {low} to {high}.',
      hotOn: 'It will be hot {when}.',
      // The models' spread (app/providers/spread.py): under a day's high, and
      // in the summary where they are far apart.
      spread: 'high {from} to {to}', spreadTitle: 'The weather models are between {from} and {to} for the high, and between {lowFrom} and {lowTo} for the low',
      open: 'The weather models still disagree about the high {when}: they range from {from} to {to}.', keyBand: 'The pale band around the line shows how far the weather models differ.',
      rainLikely: 'Rain is likely {when}.', rainMaybe: 'Showers are possible {when}.', dryRest: 'Otherwise it looks dry.',
      allDry: 'It looks dry.', mostlyDry: 'It looks mostly dry.', and: 'and',
      today: { day: 'today', morning: 'this morning', afternoon: 'this afternoon', evening: 'this evening', night: 'tonight' },
      tomorrow: { day: 'tomorrow', morning: 'tomorrow morning', afternoon: 'tomorrow afternoon', evening: 'tomorrow evening', night: 'tomorrow night' },
      weekday: { day: 'on {day}', morning: 'on {day} morning', afternoon: 'on {day} afternoon', evening: 'on {day} evening', night: 'on {day} night' },
      night: 'night', partSpan: '{part}, {from} to {to}', nightSpan: 'The night into {day}, {from} to {to}; the temperature is its lowest',
      key: 'The line is the temperature, blue the chance of rain, the strip the index. Tap an hour to see it above.',
      chartLabel: 'Temperature, chance of rain and the index for every hour of the day',
    },
    de: {
      now: 'Jetzt, {time} in {place}', nowShort: 'Jetzt', measuredAt: 'Gemessen um {time}', measuredShort: 'Gemessen', back: 'Zurück zu jetzt', toTop: 'Zurück nach oben',
      details: 'Details', furcast: 'Furcast', words: 'Furcast und Zusammenfassung', days: 'Die Tage', summary: 'Zusammenfassung',
      chanceOf: 'Regenrisiko', lastHour: 'letzte Stunde', nothing: 'Keine Meldung', scoreAria: '{score} von 10',
      rainChance: '{p} % Regenwahrscheinlichkeit', daytime: 'tagsüber', thunderChance: '{p} % Gewitterwahrscheinlichkeit',
      thunder: 'Gewitter sind {when} möglich.',
      highLow: 'Höchstens {high}, mindestens {low}',
      best: 'Die beste Zeit für draußen ist {when} von {from} bis {to} Uhr.',
      feel: { cold: 'kalt', cool: 'kühl', mild: 'mild', warm: 'warm', hot: 'heiß' }, temps: 'Es wird {feel}, mit Temperaturen von {low} bis {high}.',
      hotOn: 'Heiß wird es {when}.',
      spread: 'Höchst {from} bis {to}', spreadTitle: 'Die Wettermodelle liegen beim Höchstwert zwischen {from} und {to}, beim Tiefstwert zwischen {lowFrom} und {lowTo}',
      open: 'Beim Höchstwert {when} sind sich die Wettermodelle noch uneinig: Sie liegen zwischen {from} und {to}.', keyBand: 'Das blasse Band um die Linie zeigt, wie weit die Wettermodelle auseinanderliegen.',
      rainLikely: 'Regen ist {when} wahrscheinlich.', rainMaybe: 'Schauer sind {when} möglich.', dryRest: 'Sonst sieht es trocken aus.',
      allDry: 'Es sieht trocken aus.', mostlyDry: 'Es sieht weitgehend trocken aus.', and: 'und',
      today: { day: 'heute', morning: 'heute Morgen', afternoon: 'heute Nachmittag', evening: 'heute Abend', night: 'heute Nacht' },
      tomorrow: { day: 'morgen', morning: 'morgen früh', afternoon: 'morgen Nachmittag', evening: 'morgen Abend', night: 'morgen Nacht' },
      weekday: { day: 'am {day}', morning: 'am {day}morgen', afternoon: 'am {day}nachmittag', evening: 'am {day}abend', night: 'in der {day}nacht' },
      night: 'nachts', partSpan: '{part}, {from} bis {to}', nightSpan: 'Die Nacht auf {day}, {from} bis {to}; die Temperatur ist ihr Tiefstwert',
      key: 'Die Linie ist die Temperatur, blau die Regenwahrscheinlichkeit, der Streifen der Index. Tippe auf eine Stunde, dann steht sie oben.',
      chartLabel: 'Temperatur, Regenwahrscheinlichkeit und Index für jede Stunde des Tages',
    },
  };

  let kit = null; // app.js's helpers, from the last render
  let last = null; // the payload last drawn
  let days = []; // its days, as readDays gives them
  let pick = null; // what "now" shows instead of now: {date, key}, a part of a day, or {time}, an hour
  let words = 'furcast'; // which of the box's two texts is on show

  const isNum = (value) => typeof value === 'number' && Number.isFinite(value);

  function W(key, vars) {
    let text = (WORDS[EFW_I18N.getLang()] || WORDS.en)[key];
    for (const name of Object.keys(vars || {})) text = text.replace(`{${name}}`, vars[name]);
    return text;
  }

  function el(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined && content !== null) node.textContent = content;
    return node;
  }

  function svg(tag, attributes, content) {
    const node = document.createElementNS(SVG, tag);
    for (const name of Object.keys(attributes || {})) node.setAttribute(name, attributes[name]);
    if (content !== undefined) node.textContent = content;
    return node;
  }


  /* ---------- the chance of rain and of a thunderstorm (2026-12-21) ----------
     The owner: the rain's percentage in its own colour, with a drop, at the
     right end like the high and low. A thunderstorm beside it only when it is
     worth a word. Both marks drawn here, in the text's colour; never emoji. */
  const THUNDER_MIN = 10; // % chance of a thunderstorm below which it is not shown
  const MARKS = {
    rain: ['0 0 12 16', 'M6 .6C7.4 4 10.6 6.6 10.6 10.2A4.6 4.6 0 0 1 1.4 10.2C1.4 6.6 4.6 4 6 .6Z'],
    thunder: ['0 0 12 16', 'M7.6 .4 1.4 9.2H5.6L4.2 15.6 10.6 6.4H6.4Z'],
  };

  function mark(kind) {
    const [box, d] = MARKS[kind];
    const pic = svg('svg', { class: 'lk-mark', viewBox: box, 'aria-hidden': 'true', focusable: 'false' });
    pic.append(svg('path', { d }));
    return pic;
  }

  /** "[drop] 80%": the chance of rain, or nothing when there is none to tell. */
  function chance(kind, p, always) {
    if (!isNum(p)) return null;
    if (kind === 'thunder' && p < THUNDER_MIN) return null;
    if (kind === 'rain' && p < MARGIN_DRY && !always) return null;
    const node = el('span', `lk-chance is-${kind}`);
    node.title = W(kind === 'rain' ? 'rainChance' : 'thunderChance', { p: Math.round(p) });
    node.append(mark(kind), el('span', null, `${Math.round(p)}%`));
    return node;
  }

  const highest = (list) => {
    const known = list.filter(isNum);
    return known.length ? Math.max.apply(null, known) : null;
  };
  const clock = (at) => EFW_I18N.time(new Date(at));

  /** The index as a number on its colour: square, like a stamp. */
  function stamp(score, color) {
    const node = el('b', 'lk-stamp', isNum(score) ? score.toFixed(1) : '–');
    if (isNum(score)) {
      const fill = color || EFW.band(score).color;
      node.style.background = fill;
      node.style.color = EFW.contrastText(fill);
    }
    return node;
  }

  /* ---------- reading the forecast ---------- */

  /* The night after a day's evening, to six the next morning (2026-12-21,
     the owner: a night beside the morning, afternoon and evening). Its hours
     come from the hourly forecast, as the next day may have no day of its
     own; its temperature is the lowest, the one to dress for. */
  const NIGHT = ['night', 0, 6];
  const PARTS = () => kit.DAY_PARTS.concat([NIGHT]);
  const partName = (key) => (key === 'night' ? W('night') : EFW_I18N.T(`easy.${key}`));

  /** The night summed up from its own hours: the mean index, the lowest
      temperature and the words most of its hours share (the server's for
      each hour, app/verdict.py). */
  function nightSummary(own) {
    const scored = own.filter((entry) => isNum(entry.score));
    if (!scored.length) return { score: null, color: null, temp: null, verdict: null };
    const mean = scored.reduce((sum, entry) => sum + entry.score, 0) / scored.length;
    const temps = scored.map((entry) => entry.temperature).filter(isNum);
    const count = {};
    let verdict = null;
    for (const entry of scored) {
      const said = entry.verdict;
      if (!said || !said.headline) continue;
      count[said.headline] = (count[said.headline] || 0) + 1;
      if (!verdict || count[said.headline] > count[verdict.headline]) verdict = said;
    }
    return {
      score: Math.round(mean * 10) / 10,
      color: null, // the band's
      temp: temps.length ? Math.min.apply(null, temps) : null,
      verdict,
    };
  }

  /** Whether a part is dark, as the server worked it out (`day_parts[].dark`). */
  function serverDark(day, key, fallback) {
    const own = (day.day_parts || []).find((part) => part.key === key);
    return own && typeof own.dark === 'boolean' ? own.dark : fallback;
  }

  /** The night as the server sums it up (the day's `day_parts`, app/verdict.py):
      its index, lowest temperature and words. Null for an older payload or a
      night with no hours (the last day), which nightSummary then reads from
      the hourly series. */
  function serverNight(day) {
    const own = (day.day_parts || []).find((part) => part.key === 'night');
    if (!own || !own.hours || !isNum(own.score)) return null;
    return { score: own.score, color: own.color, temp: own.temp_min, verdict: own.verdict || null };
  }

  /** Each day with its hours (with their weather) and its four parts. */
  function readDays(data) {
    const series = (data.fsi_series || []).map(kit.hourEntry);
    // A day that only continues the one before past midnight is part of it
    // (app.js, pastMidnight), not a day of its own.
    return (data.daily || []).filter((day) => !day.continues).map((day) => {
      const hours = kit.fullDay(day).map(kit.hourEntry);
      const begins = EFW_I18N.dayBegins(day.date);
      const next = EFW_I18N.localDate(begins + 30 * HOUR);
      const parts = PARTS().map(([key, from, to]) => {
        const night = key === 'night';
        const own = (night ? series : hours).filter((entry) => {
          const at = new Date(entry.time);
          const hour = EFW_I18N.hourOf(at);
          return hour >= from && hour < to && EFW_I18N.localDate(at) === (night ? next : day.date);
        });
        const end = own.length ? EFW.hourStart(own[own.length - 1].time) + HOUR : 0;
        const rain = own.map((entry) => entry.precipitation_prob).filter(isNum);
        // Its sky counted by day and drawn by night when most of it is dark.
        const scored = own.filter((entry) => entry.icon || entry.weather);
        const dark = scored.filter((entry) => EFW.isDark(entry)).length;
        const start = night ? EFW_I18N.dayBegins(next) : begins + from * HOUR;
        return Object.assign({
          key,
          start,
          end: start + (to - from) * HOUR,
          sky: kit.skyFor(scored.map((entry) => ({ icon: EFW.daySky(entry) }))),
          // The server's own call (the sun at this place and time, app/verdict.py);
          // the hours' flags only when an older payload has none.
          hours: own,
          dark: serverDark(day, key, scored.length ? dark * 2 > scored.length : null),
          rain: rain.length ? Math.max.apply(null, rain) : null,
          thunder: highest(own.map((entry) => entry.thunder_prob)),
          over: end <= Date.now(),
        }, night ? (serverNight(day) || nightSummary(own)) : kit.partSummary(day, key, own));
      });
      return { day, hours, parts, next, names: kit.dayName(day, EFW_I18N.locale()) };
    });
  }

  /** "Evening, 18:00 to 00:00": the hours a part covers, for its hover. */
  function partSpan(item, part) {
    const from = clock(part.start);
    const to = clock(part.end);
    if (part.key !== 'night') return W('partSpan', { part: partName(part.key), from, to });
    const day = EFW_I18N.dayStart(item.next).toLocaleDateString(EFW_I18N.locale(), { weekday: 'long' });
    return W('nightSpan', { day, from, to });
  }

  /** The best and the worst stretch of STRETCH hours still to come, between
      9 in the morning and midnight: when people are up and about. */
  const STRETCH = 3;
  function stretches(days) {
    let best = null;
    let worst = null;
    for (const item of days) {
      const awake = item.hours.filter((entry) => EFW_I18N.hourOf(new Date(entry.time)) >= 9
        && EFW.hourStart(entry.time) >= EFW.hourStart(Date.now()));
      for (let i = 0; i + STRETCH <= awake.length; i += 1) {
        const run = awake.slice(i, i + STRETCH);
        if (!run.every((entry) => isNum(entry.score))) continue;
        const mean = run.reduce((sum, entry) => sum + entry.score, 0) / STRETCH;
        const found = { item, mean, from: EFW.hourStart(run[0].time), to: EFW.hourStart(run[STRETCH - 1].time) + HOUR };
        // A little better is not better: the earlier one wins a near tie.
        if (!best || mean > best.mean + 0.05) best = found;
        if (!worst || mean < worst.mean - 0.05) worst = found;
      }
    }
    return { best, worst };
  }

  const stretchWords = (key, found) => W(key, { when: whenWords(found.item), from: clock(found.from), to: clock(found.to) });

  /* ---------- the summary (2026-12-21, the owner) ---------- */

  const LIKELY = 50; // % chance of rain from which rain "is likely"
  const MAYBE = 25; // and from which "maybe a shower"
  const HOT = 27; // deg C: a day's high from which it is hot
  const dict = () => WORDS[EFW_I18N.getLang()] || WORDS.en;

  /** "today", "tomorrow evening", "on Wednesday": when, as said in a sentence. */
  function whenWords(item, part) {
    const words = dict();
    const today = EFW_I18N.localDate(new Date());
    const tomorrow = EFW_I18N.localDate(new Date(Date.now() + 24 * HOUR));
    const set = item.day.date === today ? words.today : item.day.date === tomorrow ? words.tomorrow : words.weekday;
    return set[part ? part.key : 'day'].replace('{day}', item.names.long);
  }

  /** "a, b and c" */
  function listWords(list) {
    if (list.length < 2) return list.join('');
    return `${list.slice(0, -1).join(', ')} ${dict().and} ${list[list.length - 1]}`;
  }

  /** Where rain is likely (or maybe), day by day: a day with one wet part
      names that part, a day with more names the day. Only what is to come. */
  function rainWhen(open, from, below) {
    const found = [];
    for (const item of open) {
      const parts = item.parts.filter((part) => !part.over && isNum(part.rain));
      const wet = parts.filter((part) => part.rain >= from && part.rain < below);
      if (!wet.length) continue;
      found.push(whenWords(item, wet.length === 1 && parts.length > 1 ? wet[0] : null));
    }
    return found;
  }

  /** Where a thunderstorm is a real chance (STORMY or more), like rainWhen. */
  const STORMY = 25;
  function thunderWhen(open) {
    const found = [];
    for (const item of open) {
      const parts = item.parts.filter((part) => !part.over && isNum(part.thunder));
      const stormy = parts.filter((part) => part.thunder >= STORMY);
      if (!stormy.length) continue;
      found.push(whenWords(item, stormy.length === 1 && parts.length > 1 ? stormy[0] : null));
    }
    return found;
  }

  /* ---------- how far the models agree (2026-12-23) ---------- */

  const SPREAD_SHOWN = 2; // degrees C between the models from which a day says so
  const SPREAD_OPEN = 5; // and from which the summary says the high is open

  /** A day's models: {from, to, lowFrom, lowTo} in words, or null where they
      agree, where the day has none, or where both ends read the same. */
  function spreadOf(day, least) {
    const own = day.temp_spread;
    if (!own || !own.high || own.high[1] - own.high[0] < least) return null;
    const [from, to] = own.high.map((t) => EFW_I18N.tempShort(t));
    if (from === to) return null;
    const [lowFrom, lowTo] = own.low.map((t) => EFW_I18N.tempShort(t));
    // One degree sign for the pair: "5 to 8°".
    return { from: from.replace('°', ''), to, lowFrom: lowFrom.replace('°', ''), lowTo };
  }

  /** The con's forecast in a few plain sentences, from the same days the page
      shows: how warm, where the rain is, the best time to be out. Only the
      parts still to come count. */
  function summaryText(days) {
    const words = dict();
    const open = days.filter((item) => item.parts.some((part) => !part.over && part.sky));
    if (!open.length) return '';
    const said = [];

    const highs = open.map((item) => item.day.temp_max).filter(isNum);
    const lows = open.map((item) => item.day.temp_min).filter(isNum);
    if (highs.length && lows.length) {
      const mean = highs.reduce((a, b) => a + b, 0) / highs.length;
      const feel = mean < 6 ? 'cold' : mean < 14 ? 'cool' : mean < 21 ? 'mild' : mean < HOT ? 'warm' : 'hot';
      said.push(W('temps', {
        feel: words.feel[feel],
        low: EFW_I18N.tempShort(Math.min.apply(null, lows)),
        high: EFW_I18N.tempShort(Math.max.apply(null, highs)),
      }));
      // "Warm" on the whole can still hide a hot day, and that one matters.
      const hot = feel === 'hot' ? [] : open.filter((item) => isNum(item.day.temp_max) && item.day.temp_max >= HOT);
      if (hot.length) said.push(W('hotOn', { when: listWords(hot.map((item) => whenWords(item))) }));
    }
    // The day the models disagree on most, when they really do.
    const widest = open.filter((item) => spreadOf(item.day, SPREAD_OPEN))
      .sort((a, b) => (b.day.temp_spread.high[1] - b.day.temp_spread.high[0]) - (a.day.temp_spread.high[1] - a.day.temp_spread.high[0]))[0];
    if (widest) said.push(W('open', Object.assign({ when: whenWords(widest) }, spreadOf(widest.day, SPREAD_OPEN))));

    const likely = rainWhen(open, LIKELY, Infinity);
    const maybe = rainWhen(open, MAYBE, LIKELY);
    const rains = [].concat.apply([], open.map((item) => item.parts.filter((part) => !part.over).map((part) => part.rain))).filter(isNum);
    if (likely.length) said.push(W('rainLikely', { when: listWords(likely) }));
    if (maybe.length) said.push(W('rainMaybe', { when: listWords(maybe) }));
    if (likely.length && !maybe.length && likely.length < open.length) said.push(W('dryRest'));
    if (!likely.length && !maybe.length && rains.length) said.push(W(Math.max.apply(null, rains) < MARGIN_DRY ? 'allDry' : 'mostlyDry'));
    const storms = thunderWhen(open);
    if (storms.length) said.push(W('thunder', { when: listWords(storms) }));

    const found = stretches(days);
    if (found.best) said.push(stretchWords('best', found.best));
    return said.join(' ');
  }

  /* ---------- what "now" is about ---------- */

  const capital = (said) => said.charAt(0).toUpperCase() + said.slice(1);
  const pct = (p) => (isNum(p) ? `${Math.round(p)}%` : '–');
  const total = (list) => {
    const known = list.filter(isNum);
    return known.length ? known.reduce((a, b) => a + b, 0) : null;
  };

  /** The part of a day picked, or null: {item, part}. */
  function pickedPart() {
    if (!pick || !pick.key) return null;
    const item = days.find((one) => one.day.date === pick.date);
    const part = item && item.parts.find((one) => one.key === pick.key);
    return part && part.sky ? { item, part } : null;
  }

  function pickedHour() {
    if (!pick || !pick.time) return null;
    for (const item of days) {
      const entry = item.hours.find((one) => one.time === pick.time);
      if (entry && isNum(entry.score)) return entry;
    }
    return null;
  }

  /** Which parts of the score lost points, and how many (app.js, pointsLost).
      A part of a day: the mean over its hours. */
  function costsOf(hours) {
    const lost = {};
    for (const entry of hours) {
      for (const cost of kit.pointsLost(entry.subscores, entry.score) || []) {
        lost[cost.key] = (lost[cost.key] || 0) + cost.lost / hours.length;
      }
    }
    return lost;
  }

  /** The keys worth a colour: none while the index is in its best band, else
      the dearest one and any other that took half a point. */
  const COST_SHOWN = 0.5;
  function coloured(lost, score) {
    const keys = Object.keys(lost).sort((a, b) => lost[b] - lost[a]);
    if (!keys.length || !isNum(score) || score >= EFW.bands()[0].min) return [];
    return keys.filter((key, i) => !i || lost[key] >= COST_SHOWN);
  }

  /** An hour, measured or forecast, as "now" shows it. */
  function hourFacts(entry, more) {
    const facts = {
      temp: entry.temperature,
      sky: EFW.daySky(entry),
      dark: EFW.isDark(entry),
      text: (entry.weather && entry.weather.text) || '',
      score: entry.score,
      color: entry.color,
      verdict: entry.verdict || { headline: entry.label || '' },
      chance: entry.precipitation_prob,
      thunder: entry.thunder_prob,
      rain: entry.precipitation,
      humidity: entry.humidity,
      wetbulb: entry.wetbulb,
      dewpoint: entry.dewpoint,
      wind: entry.wind_speed_kmh,
      gusts: entry.wind_gust_kmh,
      from: entry.wind_direction_name || '',
      costs: coloured(costsOf([entry]), entry.score),
      pollen: entry.subscores && entry.subscores.pollen,
    };
    return Object.assign(facts, more);
  }

  /** A part of a day as "now" shows it: the hour its temperature is from
      stands for how damp it is; wind at its strongest, rain in all. */
  function partFacts(item, part) {
    const near = part.hours.filter((entry) => isNum(entry.temperature))
      .sort((a, b) => Math.abs(a.temperature - part.temp) - Math.abs(b.temperature - part.temp))[0] || {};
    const strongest = part.hours.slice().sort((a, b) => (b.wind_speed_kmh || 0) - (a.wind_speed_kmh || 0))[0] || {};
    const scored = part.hours.filter((entry) => isNum(entry.score));
    const pollen = scored.map((entry) => entry.subscores && entry.subscores.pollen).find(Boolean);
    return {
      stamp: capital(whenWords(item, part)),
      short: `${item.names.short} ${partName(part.key)}`,
      picked: true,
      temp: part.temp,
      sky: part.sky,
      dark: part.dark,
      text: '',
      score: part.score,
      color: part.color,
      verdict: part.verdict || {},
      chance: part.rain,
      thunder: part.thunder,
      rain: total(part.hours.map((entry) => entry.precipitation)),
      humidity: near.humidity,
      wetbulb: near.wetbulb,
      dewpoint: near.dewpoint,
      wind: strongest.wind_speed_kmh,
      gusts: highest(part.hours.map((entry) => entry.wind_gust_kmh)),
      from: strongest.wind_direction_name || '',
      costs: coloured(costsOf(scored), part.score),
      pollen,
    };
  }

  const nowWords = () => W('now', { time: EFW_I18N.time(new Date()), place: kit.clockPlace(last) });

  /** Everything "now" and the slim bar say: the part or hour picked, else what
      a station measured (the weather hut), else this hour's forecast. */
  function subject() {
    const found = pickedPart();
    if (found) return partFacts(found.item, found.part);
    const hour = pickedHour();
    if (hour) {
      return hourFacts(hour, {
        stamp: EFW_I18N.dateTime(hour.time, { weekday: 'long' }), short: EFW_I18N.time(hour.time), picked: true,
      });
    }
    const entry = kit.measured() ? null : kit.shownHour();
    if (entry) return hourFacts(entry, { stamp: nowWords(), short: W('nowShort'), clock: true });
    const seen = last.current;
    if (!seen || !last.fsi) return null;
    const measured = kit.measured();
    return hourFacts(Object.assign({}, seen, last.fsi, { time: seen.time || last.fsi.time }), measured
      ? { stamp: W('measuredAt', { time: EFW_I18N.time(seen.time_local) }), short: W('measuredShort'), measured: true }
      : { stamp: nowWords(), short: W('nowShort'), clock: true });
  }

  /* ---------- now ---------- */

  /** A figure; in the index's colour when it is what costs points. */
  function tint(node, facts, key) {
    if (facts.costs.indexOf(key) === -1) return node;
    const fill = facts.color || EFW.band(facts.score).color;
    node.classList.add('is-cost');
    node.style.setProperty('--c', fill);
    node.style.setProperty('--c-ink', EFW.contrastText(fill));
    return node;
  }

  function button(className, key, press) {
    const node = el('button', className);
    node.type = 'button';
    node.dataset.k = key; // so the focus survives a redraw (render)
    node.addEventListener('click', press);
    return node;
  }

  /** What stands beside the drop: the chance, or what a station saw fall. */
  const rainWords = (facts) => (facts.measured ? (isNum(facts.rain) ? EFW_I18N.rain(facts.rain) : '–') : pct(facts.chance));

  function figures(facts) {
    const box = el('div', 'lk-figures');
    const temp = el('b', 'lk-now-temp');
    temp.append(tint(el('span', null, isNum(facts.temp) ? EFW_I18N.tempShort(facts.temp) : '–'), facts, 'thermal_humidity'));

    const score = el('div', 'lk-now-score');
    const figure = el('p');
    figure.setAttribute('aria-label', `${FW_SUIT.indexName(kit.suitParts(last))}: ${isNum(facts.score) ? W('scoreAria', { score: facts.score.toFixed(1) }) : '–'}`);
    figure.append(stamp(facts.score, facts.color), el('span', 'lk-of10', '/10'));
    score.append(figure, el('small', null, FW_SUIT.presetName(FW_SUIT.keyOf(kit.suitParts(last)))));

    const rain = el('div', 'lk-now-rain');
    const chanceNode = el('p');
    const inner = el('span', 'lk-chance is-rain');
    inner.append(mark('rain'), el('span', null, rainWords(facts)));
    // Always blue-grey, also when rain costs points (2026-12-27, the owner);
    // the amount in the details wears the index's colour then.
    chanceNode.append(inner);
    rain.append(chanceNode, el('small', null, W(facts.measured ? 'lastHour' : 'chanceOf')));
    const storm = chance('thunder', facts.thunder);
    if (storm) rain.append(storm);

    box.append(temp, EFW.paintSky(el('span', 'lk-sky'), facts.sky, facts.text, facts.dark), score, rain);
    return box;
  }

  /** The six readings of "Details", and the con's own sensors under them. */
  function readings(facts) {
    const T = EFW_I18N.T;
    const list = el('dl', 'lk-readings');
    for (const [name, value, key, note] of [
      [T('now.humidity'), isNum(facts.humidity) ? `${Math.round(facts.humidity)} %` : null],
      [T('now.wetbulb'), isNum(facts.wetbulb) ? EFW_I18N.temp(facts.wetbulb) : null, 'thermal_humidity'],
      [T('now.dewpoint'), isNum(facts.dewpoint) ? EFW_I18N.temp(facts.dewpoint) : null, 'stickiness'],
      [T('now.wind'), isNum(facts.wind) ? EFW_I18N.wind(facts.wind) : null, 'wind', facts.from],
      [T('now.gusts'), isNum(facts.gusts) ? EFW_I18N.wind(facts.gusts) : null, 'wind'],
      [T('now.rain'), isNum(facts.rain) ? EFW_I18N.rain(facts.rain) : null, facts.rain >= 0.05 ? 'precipitation' : null], // "0.0 mm" costs nothing, its chance does
    ]) {
      const item = el('div');
      const figure = el('span', 'lk-reading');
      figure.append(value ? kit.quantity(value) : '–');
      const dd = el('dd');
      dd.append(key ? tint(figure, facts, key) : figure);
      if (note) dd.append(' ', el('small', null, note));
      item.append(el('dt', null, name), dd);
      list.append(item);
    }
    return list;
  }

  function nowBlock(facts) {
    const block = el('section', 'lk-now');
    block.setAttribute('aria-label', W('nowShort'));
    const when = el('p', 'lk-when');
    const said = el('span', facts.clock ? 'lk-clock' : null, facts.stamp);
    when.append(said);
    if (facts.picked) {
      const back = button('lk-back', 'back', () => choose(null));
      back.textContent = W('back');
      when.append(' ', back);
    }
    const verdict = facts.verdict || {};
    const line = el('p', 'lk-line', verdict.line || '');
    line.classList.toggle('is-safety', Boolean(verdict.safety));
    const top = el('div', 'lk-now-words');
    top.append(when, el('h2', null, verdict.headline || ''), line);
    block.append(top, figures(facts));

    // The one cause with no figure of its own: the reader's pollen.
    if (facts.costs.indexOf('pollen') !== -1 && facts.pollen) {
      const air = el('p', 'lk-pollen');
      air.append(tint(el('span', null, kit.pollenLine(facts.pollen)), facts, 'pollen'));
      block.append(air);
    }

    const more = button('lk-details', 'details', () => { kit.setDetails(!kit.details()); draw(); });
    more.setAttribute('aria-expanded', String(kit.details()));
    more.append(el('span', null, W('details')), chevron());
    block.append(more);
    if (kit.details()) {
      block.append(readings(facts));
      const own = facts.picked ? null : kit.venue();
      if (own) block.append(own);
    }
    const who = mascot(facts);
    if (who) block.append(who);
    return block;
  }

  function chevron() {
    const pic = svg('svg', { class: 'lk-chevron', viewBox: '0 0 12 12', 'aria-hidden': 'true' });
    pic.append(svg('path', { d: 'M2.5 4.5 6 8l3.5-3.5' }));
    return pic;
  }

  /** The mascot, as happy as the hour, where somebody has drawn one. */
  function mascot(facts) {
    const set = last.site && last.site.mascot;
    if ((set && set.enabled === false) || !isNum(facts.score)) return null;
    const from = EFW.hourStart(Date.now());
    const danger = !facts.picked && EFW.hazardDuring(last.warnings, from, from + HOUR);
    const src = kit.mascotImage(danger ? 'danger' : EFW.band(facts.score).key);
    if (/(^|\/)placeholder\.svg$/.test(src)) return null; // nobody drew this band: no dashed stand-in
    const img = el('img', 'lk-mascot');
    img.alt = '';
    img.src = src;
    return img;
  }

  /* ---------- the box: Furcast | Summary ---------- */

  /** The furcaster's own words come first (2026-12-27, the owner); without
      any there is only the summary, and nothing to choose. */
  function wordsBlock() {
    const text = summaryText(days);
    const cards = kit.furcasts();
    const block = el('section', 'lk-words');
    if (!text && !cards.length) return null;
    const ask = kit.askLine();
    if (!cards.length || !text) {
      block.append(el('h2', null, W(cards.length ? 'furcast' : 'summary')));
    } else {
      block.setAttribute('aria-label', W('words'));
      const tabs = el('div', 'lk-tabs');
      tabs.setAttribute('role', 'tablist');
      const keys = ['furcast', 'summary'];
      for (const key of keys) {
        const tab = button('lk-tab', `tab-${key}`, () => { words = key; draw(); });
        const on = words === key;
        tab.setAttribute('role', 'tab');
        tab.setAttribute('aria-selected', String(on));
        tab.setAttribute('aria-controls', 'lk-words-body');
        tab.id = `lk-tab-${key}`;
        tab.tabIndex = on ? 0 : -1;
        tab.append(el('span', null, W(key)));
        tabs.append(tab);
      }
      tabs.addEventListener('keydown', (event) => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        words = words === 'furcast' ? 'summary' : 'furcast';
        draw();
        document.getElementById(`lk-tab-${words}`).focus();
      });
      block.append(tabs);
    }
    const body = el('div', 'lk-words-body');
    body.id = 'lk-words-body';
    if (cards.length && text) {
      body.setAttribute('role', 'tabpanel');
      body.setAttribute('aria-labelledby', `lk-tab-${words}`);
    }
    if (cards.length && (words === 'furcast' || !text)) body.append(...cards);
    else body.append(el('p', 'lk-sum-text', text));
    block.append(body);
    if (ask) block.append(ask);
    return block;
  }

  /* ---------- the days ---------- */

  /** "Today" with "20 Dec, Day 1", and the high and low at the end. */
  function dayHead(item, roles) {
    const head = el('div', 'lk-day');
    const today = EFW_I18N.localDate(new Date());
    const tomorrow = EFW_I18N.localDate(new Date(Date.now() + 24 * HOUR));
    const name = item.day.date === today ? dict().today.day : item.day.date === tomorrow ? dict().tomorrow.day : item.names.long;
    const date = EFW_I18N.dayStart(item.day.date).toLocaleDateString(EFW_I18N.locale(), { day: 'numeric', month: 'short' });
    const high = EFW_I18N.tempShort(item.day.temp_max);
    const low = EFW_I18N.tempShort(item.day.temp_min);
    const hilo = el('span', 'lk-hilo');
    hilo.title = W('highLow', { high, low });
    hilo.append(el('b', null, high), ` / ${low}`);
    head.append(el('h3', null, capital(name)), el('small', null, [date, kit.roleLabel(roles.get(item.day.date))].filter(Boolean).join(', ')), hilo);
    const range = spreadOf(item.day, SPREAD_SHOWN);
    if (range) {
      const said = el('small', 'lk-spread', W('spread', range));
      said.title = W('spreadTitle', range);
      head.append(said);
    }
    return head;
  }

  /** One part of a day: its sky, temperature, index and chance of rain. A tap
      shows it in "now". */
  function partCell(item, part) {
    const name = partName(part.key);
    if (!part.sky) {
      const none = el('div', 'lk-part is-empty');
      none.append(el('span', 'lk-part-name', name));
      return none;
    }
    const cell = button(`lk-part${part.over ? ' is-over' : ''}`, `${item.day.date}-${part.key}`, () => {
      const same = pick && pick.date === item.day.date && pick.key === part.key;
      choose(same ? null : { date: item.day.date, key: part.key }, true);
    });
    const on = Boolean(pick && pick.date === item.day.date && pick.key === part.key);
    const temp = isNum(part.temp) ? EFW_I18N.tempShort(part.temp) : '';
    cell.setAttribute('aria-pressed', String(on));
    cell.setAttribute('aria-label', [
      capital(whenWords(item, part)), part.verdict && part.verdict.headline, temp,
      isNum(part.score) ? W('scoreAria', { score: part.score.toFixed(1) }) : '', isNum(part.rain) ? W('rainChance', { p: Math.round(part.rain) }) : '',
    ].filter(Boolean).join(', '));
    cell.title = partSpan(item, part);
    const rain = el('span', 'lk-part-rain');
    for (const node of [chance('rain', part.rain, true), chance('thunder', part.thunder)]) if (node) rain.append(node);
    cell.append(
      el('span', 'lk-part-name', name),
      EFW.paintSky(el('span', 'lk-sky'), part.sky, '', part.dark),
      el('b', 'lk-temp', temp),
      stamp(part.score, part.color),
      rain
    );
    return cell;
  }

  function daysBlock(data) {
    const roles = kit.eventDays(data);
    const block = el('section', 'lk-days');
    block.setAttribute('aria-label', W('days'));
    const names = el('div', 'lk-part-names');
    names.setAttribute('aria-hidden', 'true');
    for (const [key] of PARTS()) names.append(el('span', null, partName(key)));
    block.append(names);
    // A day that is over is no forecast any more; at the very end they stay.
    const ahead = days.filter((item) => item.parts.some((part) => !part.over));
    const shown = ahead.length ? ahead : days;
    block.style.setProperty('--days', shown.length);
    for (const item of shown) {
      const card = el('article', 'lk-card');
      const parts = el('div', 'lk-parts');
      for (const part of item.parts) parts.append(partCell(item, part));
      card.append(dayHead(item, roles), parts);
      block.append(card);
    }
    return block;
  }

  /* ---------- the meteogram ---------- */

  /** The day the chart is of: the one picked, else today, else the first
      still to come. */
  function chartDay() {
    const has = (item) => item.hours.some((entry) => isNum(entry.temperature));
    const today = EFW_I18N.localDate(new Date());
    const own = pick && days.find((item) => (pick.key ? item.day.date === pick.date : item.hours.some((entry) => entry.time === pick.time)));
    return own || days.find((item) => item.day.date === today && has(item))
      || days.find((item) => has(item) && item.parts.some((part) => !part.over)) || days.find(has) || null;
  }

  /** The meteogram of one day: `item` is one of readDays'. */
  function drawChart(scroller, data, item) {
    const roles = kit.eventDays(data);
    const list = [item];
    const hours = item.hours;
    if (!hours.length) return;
    const t0 = EFW.hourStart(hours[0].time);
    const tEnd = EFW.hourStart(hours[hours.length - 1].time) + HOUR;
    const wide = Math.max(scroller.clientWidth, hours.length * 7);
    const phone = scroller.clientWidth < 700;
    const foot = 24; // the clock under the index
    const high = phone ? 330 : 380;
    const step = wide / hours.length;
    const x = (i) => i * step;
    const xAt = (ms) => ((ms - t0) / HOUR) * step; // a moment, on the same scale
    const bar = 34; // the index along the foot
    const plotTop = 118; // under the day's name and the sky
    const plotEnd = high - bar - 14;
    const now = Date.now();

    const temps = hours.map((entry) => entry.temperature).filter(isNum);
    if (!temps.length) return;
    // The models' band (below) has to fit too.
    const reach = temps.concat(hours.map((entry) => entry.temp_from), hours.map((entry) => entry.temp_to)).filter(isNum);
    const low = Math.min.apply(null, reach) - 1;
    const span = Math.max(8, Math.max.apply(null, reach) + 1 - low); // a calm con stays a calm line
    const y = (t) => plotEnd - 46 - ((t - low) / span) * (plotEnd - 46 - plotTop);

    const pic = svg('svg', { width: wide, height: high + foot, viewBox: `0 0 ${wide} ${high + foot}`, role: 'img', 'aria-label': W('chartLabel') });

    // Rain from the foot up: the height is the chance.
    const rainTop = hours.map((entry) => {
      const p = isNum(entry.precipitation_prob) && entry.precipitation_prob >= MARGIN_DRY ? entry.precipitation_prob : 0;
      return plotEnd - (p / 100) * (plotEnd - plotTop) * 0.62;
    });
    let rain = `M0 ${plotEnd}`;
    rainTop.forEach((top, i) => { rain += `L${x(i)} ${top}h${step}`; });
    pic.append(svg('path', { class: 'lk-c-rain', d: `${rain}V${plotEnd}Z` }));

    // The index: an even strip, each hour its colour.
    hours.forEach((entry, i) => {
      if (!isNum(entry.score)) return;
      pic.append(svg('rect', { x: x(i), y: high - bar, width: step + 0.4, height: bar, fill: entry.color || EFW.band(entry.score).color }));
    });

    // The days: a line between them, the name on top (as much of it as the
    // day has room for), the sky by its parts, and each part's index written
    // into the strip where it is still to come, clear of the line for now.
    let i0 = 0;
    list.forEach((item) => {
      const n = item.hours.length;
      const width = x(n);
      if (i0) pic.append(svg('line', { class: 'lk-c-day', x1: x(i0), x2: x(i0), y1: 0, y2: high }));
      const pad = i0 ? 12 : 0;
      if (width >= 64) pic.append(svg('text', { class: 'lk-c-name', x: x(i0) + pad, y: 22 }, width < 150 ? item.names.short : item.names.long));
      const date = EFW_I18N.dayStart(item.day.date).toLocaleDateString(EFW_I18N.locale(), { day: 'numeric', month: 'short' });
      if (width >= 120) pic.append(svg('text', { class: 'lk-c-date', x: x(i0) + pad, y: 42 }, [date, kit.roleLabel(roles.get(item.day.date))].filter(Boolean).join(', ')));
      // An event day that runs on past midnight: a line where the date turns.
      const turn = item.hours.findIndex((entry) => EFW_I18N.localDate(new Date(entry.time)) !== item.day.date);
      if (turn > 0) {
        pic.append(svg('line', { class: 'lk-c-day is-midnight', x1: x(i0 + turn), x2: x(i0 + turn), y1: 30, y2: high }));
        const next = EFW_I18N.dayStart(item.next).toLocaleDateString(EFW_I18N.locale(), { weekday: 'short', day: 'numeric', month: 'short' });
        if (x(n - turn) >= 70) pic.append(svg('text', { class: 'lk-c-date', x: x(i0 + turn) + 8, y: 42 }, next));
      }
      i0 += n;
    });
    const size = Math.min(44, x(6) - 2);
    list.forEach((item) => {
      item.parts.forEach((part) => {
        const a = Math.max(part.start, t0);
        const b = Math.min(part.end, tEnd);
        if (xAt(b) - xAt(a) < size * 0.8) return; // too little of it on show
        const img = part.sky && EFW.paintSky(el('span'), part.sky, '', part.dark).querySelector('img');
        const mid = xAt((a + b) / 2);
        if (img) pic.append(svg('image', { href: img.getAttribute('src'), x: mid - size / 2, y: 54, width: size, height: size }));
        const ahead = Math.max(a, now);
        if (isNum(part.score) && xAt(b) - xAt(ahead) >= 38) {
          const fill = part.color || EFW.band(part.score).color;
          pic.append(svg('text', { class: 'lk-c-score', x: xAt((ahead + b) / 2), y: high - bar / 2 + 5, fill: EFW.contrastText(fill) }, part.score.toFixed(1)));
        }
      });
    });

    // How far the models are apart: a band round the line, one piece for each
    // unbroken run of hours that have it.
    let run = [];
    const band = () => {
      if (run.length > 1) {
        const edge = (list, key) => list.map((i) => `${(x(i) + step / 2).toFixed(1)} ${y(hours[i][key]).toFixed(1)}`).join('L');
        pic.append(svg('path', { class: 'lk-c-band', d: `M${edge(run, 'temp_to')}L${edge(run.slice().reverse(), 'temp_from')}Z` }));
      }
      run = [];
    };
    hours.forEach((entry, i) => { if (isNum(entry.temp_from) && isNum(entry.temp_to)) run.push(i); else band(); });
    band();

    // The temperature, its highest and lowest of each day written on it.
    let path = '';
    hours.forEach((entry, i) => {
      if (isNum(entry.temperature)) path += `${path ? 'L' : 'M'}${(x(i) + step / 2).toFixed(1)} ${y(entry.temperature).toFixed(1)}`;
    });
    pic.append(svg('path', { class: 'lk-c-temp', d: path }));
    i0 = 0;
    const labels = []; // drawn last, clear of the fade over what is past
    let lastLow = -99; // a low at midnight belongs to both days: written once
    // Is there rain under a label that hangs below the line? Then it goes over it.
    const wetUnder = (i, top) => [i - 1, i, i + 1].some((k) => k >= 0 && k < rainTop.length && rainTop[k] < top + 4);
    list.forEach((item) => {
      const own = item.hours.map((entry, i) => ({ t: entry.temperature, i: i0 + i })).filter((p) => isNum(p.t));
      if (own.length && x(item.hours.length) >= 40) {
        const hi = own.reduce((a, b) => (b.t > a.t ? b : a));
        const lo = own.reduce((a, b) => (b.t < a.t ? b : a));
        const mark = (p, dy, cls) => labels.push(svg('text', {
          class: cls, x: Math.max(16, Math.min(wide - 16, x(p.i) + step / 2)), y: y(p.t) + dy,
        }, EFW_I18N.tempShort(p.t)));
        mark(hi, -12, 'lk-c-hi');
        if (Math.round(hi.t) !== Math.round(lo.t) && (lo.i - lastLow) * step > 34) {
          const below = !wetUnder(lo.i, y(lo.t) + 24);
          mark(lo, below ? 24 : -12, 'lk-c-lo');
          lastLow = lo.i;
        }
      }
      i0 += item.hours.length;
    });

    // Warnings: a line over the hours they are for, in their own colour.
    const ranges = EFW.warningRanges(data.warnings).concat(EFW.furcasterRanges(data.furcaster_warnings));
    ranges.forEach((range) => {
      const end = range.end ? new Date(range.end).getTime() : t0 + hours.length * HOUR;
      const from = Math.max(0, (new Date(range.start).getTime() - t0) / HOUR);
      const to = Math.min(hours.length, (end - t0) / HOUR);
      if (to <= from) return;
      const line = svg('rect', { x: x(from), y: plotTop - 14, width: Math.max(4, x(to - from)), height: 5, fill: range.color });
      line.append(svg('title', {}, range.title || range.outsideLabel || ''));
      pic.append(line);
    });

    // What is over is faded; a line for now.
    const past = (Date.now() - t0) / HOUR;
    if (past > 0 && past < hours.length) {
      pic.append(svg('rect', { class: 'lk-c-past', x: 0, y: plotTop - 8, width: x(past), height: high - plotTop + 8 }));
      pic.append(svg('line', { class: 'lk-c-now', x1: x(past), x2: x(past), y1: plotTop - 8, y2: high }));
    }
    labels.forEach((label) => pic.append(label));

    // The clock, every six hours.
    hours.forEach((entry, i) => {
      const at = new Date(entry.time);
      if (i && EFW_I18N.hourOf(at) % 6 === 0) pic.append(svg('text', { class: 'lk-c-hour', x: x(i), y: high + 17 }, EFW_I18N.time(at)));
    });

    const cursor = svg('line', { class: 'lk-c-cursor', y1: plotTop - 8, y2: high, visibility: 'hidden' });
    pic.append(cursor);

    // A click on an hour shows it in "now"; the same click again, or "Back to
    // now", lets it go. What is on show is marked: the hour with a line, a
    // part of the day with a pale ground.
    const mine = pickedPart();
    if (mine && mine.item === item) {
      const from = Math.max(0, xAt(mine.part.start));
      pic.prepend(svg('rect', { class: 'lk-c-part', x: from, y: plotTop - 8, width: Math.max(0, Math.min(wide, xAt(mine.part.end)) - from), height: high - plotTop + 8 }));
    }
    const at = (event) => hours[Math.floor((event.clientX - pic.getBoundingClientRect().left) / step)];
    const point = (entry) => {
      cursor.setAttribute('visibility', entry ? 'visible' : 'hidden');
      if (!entry) return;
      const i = hours.indexOf(entry);
      cursor.setAttribute('x1', x(i) + step / 2);
      cursor.setAttribute('x2', x(i) + step / 2);
    };
    const kept = hours.find((entry) => pick && entry.time === pick.time) || null;
    point(kept);
    pic.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'mouse') point(at(event) || kept);
    });
    pic.addEventListener('pointerleave', () => point(kept));
    pic.addEventListener('click', (event) => {
      const entry = at(event);
      if (entry && isNum(entry.score)) choose(kept === entry ? null : { time: entry.time });
    });
    scroller.replaceChildren(pic);
  }

  /* ---------- the slim bar ---------- */

  /** "Now" in one line, for when it has scrolled away (easy to miss which hour
      a long page was about). A tap goes back up. */
  function drawBar(facts) {
    const go = document.getElementById('ev-slim-go');
    if (!go) return;
    go.replaceChildren();
    if (!facts) return;
    go.setAttribute('aria-label', W('toTop'));
    go.title = W('toTop');
    go.append(
      el('span', 'lk-slim-when', facts.short),
      EFW.paintSky(el('span', 'lk-sky'), facts.sky, '', facts.dark),
      tint(el('b', 'lk-slim-temp', isNum(facts.temp) ? EFW_I18N.tempShort(facts.temp) : '–'), facts, 'thermal_humidity'),
      stamp(facts.score, facts.color)
    );
    const rain = el('span', 'lk-chance is-rain');
    rain.append(mark('rain'), el('span', null, rainWords(facts)));
    go.append(rain);
  }

  const still = () => Boolean(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);

  /** Up to "now". */
  function toTop() {
    window.scrollTo({ top: 0, behavior: still() ? 'auto' : 'smooth' });
  }

  let watcher = null;
  function watch(block) {
    const bar = document.getElementById('ev-slim');
    if (!bar || !window.IntersectionObserver) return;
    if (watcher) watcher.disconnect();
    watcher = new IntersectionObserver((seen) => {
      const entry = seen[seen.length - 1];
      bar.classList.toggle('is-on', !entry.isIntersecting && entry.boundingClientRect.top < 0);
    }, { rootMargin: '-64px 0px 0px 0px' });
    watcher.observe(block);
  }

  /* ---------- in and out ---------- */

  /** Show a part or an hour in "now", or now itself (null). From the days the
      page goes up to it when it is out of sight. */
  function choose(what, reveal) {
    pick = what;
    draw();
    if (kit.changed) kit.changed();
    const block = document.querySelector('#ev-look .lk-now');
    if (what && reveal && block && block.getBoundingClientRect().top < 0) toTop();
  }

  function draw() {
    const host = document.getElementById('ev-look');
    if (!host || !last) return;
    const held = document.activeElement && host.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    if (pick && !pickedPart() && !pickedHour()) pick = null; // it dropped off the forecast
    const facts = subject();
    host.replaceChildren();
    const now = facts ? nowBlock(facts) : null;
    if (now) host.append(now);
    const box = wordsBlock();
    if (box) host.append(box);
    if (kit.details()) {
      const item = chartDay();
      if (item) {
        const part = el('section', 'lk-chart-box');
        const scroller = el('div', 'lk-chart');
        const banded = item.hours.some((entry) => isNum(entry.temp_from));
        part.append(scroller, el('p', 'lk-quiet', W('key').replace('. ', banded ? `. ${W('keyBand')} ` : '. ')));
        host.append(part);
        drawChart(scroller, last, item);
      }
    }
    host.append(daysBlock(last));
    drawBar(facts);
    if (now) watch(now);
    if (held) {
      const again = host.querySelector(`[data-k="${held}"]`) || host.querySelector('[data-k="details"]');
      if (again) again.focus({ preventScroll: true });
    }
  }

  /** Draw the page's forecast, or take it away when there is none. */
  function render(data, helpers) {
    last = data;
    kit = helpers;
    const host = document.getElementById('ev-look');
    if (!host) return;
    const on = Boolean((data.daily || []).length);
    host.hidden = !on;
    document.body.classList.toggle('has-look', on);
    days = on ? readDays(data) : [];
    if (on) draw();
    else host.replaceChildren();
  }

  function clear() {
    last = null;
    days = [];
    pick = null;
    const host = document.getElementById('ev-look');
    if (host) host.hidden = true;
    document.body.classList.remove('has-look');
  }

  /** The minute turned: only the words that tell the time (app.js, startClock). */
  function tick() {
    const node = document.querySelector('#ev-look .lk-clock');
    if (node && last) node.textContent = nowWords();
  }

  return { render, clear, draw, tick, toTop, picked: () => Boolean(pick), unpick: () => { pick = null; } };
})();
