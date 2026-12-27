/* How an event's forecast is drawn (2026-12-27, the owner: much simpler,
   above all on a phone). One page for every screen; it replaces the
   timetable, the board and the switch between "Simple" and "Details".

     now       the hour it is, in the middle: headline, temperature, index and
               rain. What costs points wears the index's colour, so there is
               no "Why this score?" any more
     Details   six readings under the score, and the day's hourly chart
     the box   the furcaster's forecast ("Furcast") first, the summary second
     the days  the parts of each day, and a tapped one shows in "now"; one
               button folds them all to the index and the chance of rain,
               hour by hour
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
      details: 'Details', furcast: 'Furcast', words: 'Furcast and summary', days: 'The days', daysMore: 'Show more', daysLess: 'Show less', summary: 'Summary', summaryBy: 'Automatic summary based on forecast',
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
      chartLabel: 'Weather, temperature, chance and amount of rain, wind and the index for every hour of the day', rainRow: 'Chance of rain', sunrise: 'Sunrise', sunset: 'Sunset',
    },
    de: {
      now: 'Jetzt, {time} in {place}', nowShort: 'Jetzt', measuredAt: 'Gemessen um {time}', measuredShort: 'Gemessen', back: 'Zurück zu jetzt', toTop: 'Zurück nach oben',
      details: 'Details', furcast: 'Furcast', words: 'Furcast und Zusammenfassung', days: 'Die Tage', daysMore: 'Mehr anzeigen', daysLess: 'Weniger anzeigen', summary: 'Zusammenfassung', summaryBy: 'Automatische Zusammenfassung auf Basis der Vorhersage',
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
      chartLabel: 'Wetter, Temperatur, Regenwahrscheinlichkeit und -menge, Wind und Index für jede Stunde des Tages', rainRow: 'Regenrisiko', sunrise: 'Sonnenaufgang', sunset: 'Sonnenuntergang',
    },
  };

  let kit = null; // app.js's helpers, from the last render
  let last = null; // the payload last drawn
  let days = []; // its days, as readDays gives them
  let pick = null; // what "now" shows instead of now: {date, key}, a part of a day, or {date, time}, an hour of its chart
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

  /** From grey to blue, the likelier the bluer: the share of blue in a figure's
      colour. It starts higher than the days' bars (dayBars), since a pale blue
      that shows in an area cannot be told from grey in thin digits. */
  const blueness = (p) => (isNum(p) && p >= MARGIN_DRY ? 0.5 + 0.5 * p / 100 : 0);
  function rainTint(node, share) {
    node.style.setProperty('--blue', `${Math.round(share * 100)}%`);
    return node;
  }

  /** "[drop] 80%": the chance of rain, or nothing when there is none to tell. */
  function chance(kind, p, always) {
    if (!isNum(p)) return null;
    if (kind === 'thunder' && p < THUNDER_MIN) return null;
    if (kind === 'rain' && p < MARGIN_DRY && !always) return null;
    const node = el('span', `lk-chance is-${kind}`);
    node.title = W(kind === 'rain' ? 'rainChance' : 'thunderChance', { p: Math.round(p) });
    node.append(mark(kind), el('span', null, `${Math.round(p)}%`));
    return kind === 'rain' ? rainTint(node, blueness(p)) : node;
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

  /** A part summed up from its own hours: the mean index, the lowest
      temperature of a night or the highest of any other part, and the words
      most of its hours share (the server's for each hour, app/verdict.py). */
  function hoursSummary(own, night) {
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
      temp: temps.length ? Math[night ? 'min' : 'max'].apply(null, temps) : null,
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
      night with no hours (the last day), which hoursSummary then reads from
      the hourly series. */
  function serverNight(day) {
    const own = (day.day_parts || []).find((part) => part.key === 'night');
    if (!own || !own.hours || !isNum(own.score)) return null;
    return { score: own.score, color: own.color, temp: own.temp_min, verdict: own.verdict || null };
  }

  /** The sky of an hour. The weather code and the chance of rain can come from
      two models: a rain cloud over "0%" (and an index that counts it as dry)
      contradicts itself, so there the cloud stays without the rain. Snow and
      thunder are always shown, and so is what a station reports. */
  function skyOf(entry) {
    const sky = EFW.daySky(entry);
    const dry = isNum(entry.precipitation_prob) && entry.precipitation_prob < MARGIN_DRY;
    return dry && /[\u{1F326}\u{1F327}]/u.test(sky) ? '\u2601' : sky;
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
        const all = (night ? series : hours).filter((entry) => {
          const at = new Date(entry.time);
          const hour = EFW_I18N.hourOf(at);
          return hour >= from && hour < to && EFW_I18N.localDate(at) === (night ? next : day.date);
        });
        const end = all.length ? EFW.hourStart(all[all.length - 1].time) + HOUR : 0;
        // Of the part that is running only what is still ahead counts: the
        // rain of an hour ago is no reason to say "rain is likely this
        // evening" (2026-12-27). One that is over keeps its hours.
        const ahead = all.filter((entry) => EFW.hourStart(entry.time) + HOUR > Date.now());
        const running = ahead.length > 0 && ahead.length < all.length;
        const own = running ? ahead : all;
        const rain = own.map((entry) => entry.precipitation_prob).filter(isNum);
        // Its sky counted by day and drawn by night when most of it is dark.
        const scored = own.filter((entry) => entry.icon || entry.weather);
        const dark = scored.filter((entry) => EFW.isDark(entry)).length;
        const start = night ? EFW_I18N.dayBegins(next) : begins + from * HOUR;
        return Object.assign({
          key,
          start,
          end: start + (to - from) * HOUR,
          sky: kit.skyFor(scored.map((entry) => ({ icon: skyOf(entry) }))),
          // The server's own call (the sun at this place and time, app/verdict.py);
          // the hours' flags only when an older payload has none.
          hours: own,
          dark: serverDark(day, key, scored.length ? dark * 2 > scored.length : null),
          rain: rain.length ? Math.max.apply(null, rain) : null,
          thunder: highest(own.map((entry) => entry.thunder_prob)),
          over: end <= Date.now(),
        }, running ? hoursSummary(own, night) : night ? (serverNight(day) || hoursSummary(own, true)) : kit.partSummary(day, key, own));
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
      const entry = item.day.date === pick.date && chartHours(item).find((one) => one.time === pick.time);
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
      sky: skyOf(entry),
      dark: EFW.isDark(entry),
      text: (skyOf(entry) === EFW.daySky(entry) && entry.weather && entry.weather.text) || '',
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

  /** The same with its drop. What a station saw fall is blue, a dry hour grey. */
  function rainFigure(facts) {
    const node = rainTint(el('span', 'lk-chance is-rain'), facts.measured ? Number(facts.rain > 0) : blueness(facts.chance));
    node.append(mark('rain'), el('span', null, rainWords(facts)));
    return node;
  }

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
    // Its own grey to blue, also when rain costs points (2026-12-27, the
    // owner); the amount in the details wears the index's colour then.
    chanceNode.append(rainFigure(facts));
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
    else body.append(el('p', 'lk-sum-text', text), el('p', 'lk-quiet lk-sum-by', W('summaryBy')));
    block.append(body);
    if (ask) block.append(ask);
    return block;
  }

  /* ---------- the days ---------- */

  /** "Today", "Tomorrow" or the weekday. */
  function dayTitle(item) {
    const today = EFW_I18N.localDate(new Date());
    const tomorrow = EFW_I18N.localDate(new Date(Date.now() + 24 * HOUR));
    return capital(item.day.date === today ? dict().today.day : item.day.date === tomorrow ? dict().tomorrow.day : item.names.long);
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

  const DAY_HOURS = 24;

  /** How many hours the bars are long: a day, or more where one of them runs
      on past midnight, so that an hour sits at the same place in every row. */
  const barHours = (list) => Math.max(DAY_HOURS, ...list.map((item) => {
    const end = item.hours.length ? EFW.hourStart(item.hours[item.hours.length - 1].time) + HOUR : 0;
    return Math.ceil((end - EFW_I18N.dayBegins(item.day.date)) / HOUR);
  }));

  /** A day in two bars, an hour a step: the index in its colours, and under it
      the chance of rain, the bluer the likelier. */
  function dayBars(item, length) {
    const pic = svg('svg', { class: 'lk-bars', viewBox: `0 0 ${length} 30`, preserveAspectRatio: 'none' });
    const begins = EFW_I18N.dayBegins(item.day.date);
    const now = EFW.hourStart(Date.now());
    pic.append(svg('rect', { class: 'lk-bar-none', x: 0, y: 0, width: length, height: 18 }), svg('rect', { class: 'lk-bar-none', x: 0, y: 21, width: length, height: 9 }));
    for (const entry of item.hours) {
      const at = EFW.hourStart(entry.time);
      const place = { x: Math.round((at - begins) / HOUR), width: 1 };
      const over = at < now ? ' is-over' : '';
      if (isNum(entry.score)) pic.append(svg('rect', Object.assign({ class: `lk-bar${over}`, y: 0, height: 18, fill: entry.color || EFW.band(entry.score).color }, place)));
      const p = entry.precipitation_prob;
      if (isNum(p) && p >= MARGIN_DRY) pic.append(svg('rect', Object.assign({ class: `lk-bar is-rain${over}`, y: 21, height: 9, 'fill-opacity': (0.2 + 0.8 * p / 100).toFixed(2) }, place)));
    }
    return pic;
  }

  /* Whether the days show their parts under the bars: open until the reader
     closes them, all with one button, and kept in this browser (2026-12-27,
     the owner). */
  const DAYS_KEY = 'efw.days';
  let daysOpen = null;
  function daysAreOpen() {
    if (daysOpen === null) {
      try { daysOpen = localStorage.getItem(DAYS_KEY) !== 'bars'; } catch (error) { daysOpen = true; }
    }
    return daysOpen;
  }
  function openDays(open) {
    daysOpen = open;
    try { localStorage.setItem(DAYS_KEY, open ? 'open' : 'bars'); } catch (error) { /* not remembered, still applied */ }
    draw();
    // The page above the button grew or shrank: it stays in sight.
    const again = document.querySelector('#ev-look [data-k="days"]');
    if (again) again.scrollIntoView({ block: 'nearest' });
  }

  /** A day: its name, the date and which day of the event it is. Open, its
      high and low and its parts; closed, only its two bars. */
  function dayRow(item, length, roles) {
    const open = daysAreOpen();
    const high = EFW_I18N.tempShort(item.day.temp_max);
    const low = EFW_I18N.tempShort(item.day.temp_min);
    const date = EFW_I18N.dayStart(item.day.date).toLocaleDateString(EFW_I18N.locale(), { day: 'numeric', month: 'short' });
    const card = el('article', 'lk-card');
    const row = el('div', open ? 'lk-row is-open' : 'lk-row');
    const name = el('h3', 'lk-row-day');
    name.append(el('b', null, dayTitle(item)), ' ', el('small', null, [date, kit.roleLabel(roles.get(item.day.date))].filter(Boolean).join(', ')));
    row.append(name);
    card.append(row);
    if (!open) {
      const rain = highest(item.hours.map((entry) => entry.precipitation_prob));
      const bars = dayBars(item, length);
      bars.setAttribute('role', 'img');
      bars.setAttribute('aria-label', [
        W('highLow', { high, low }), isNum(item.day.fsi_avg) ? W('scoreAria', { score: item.day.fsi_avg.toFixed(1) }) : '',
        isNum(rain) ? W('rainChance', { p: Math.round(rain) }) : '',
      ].filter(Boolean).join(', '));
      row.append(bars);
      return card;
    }
    const hilo = el('span', 'lk-hilo');
    hilo.title = W('highLow', { high, low });
    hilo.append(el('b', null, high), ` / ${low}`);
    row.append(hilo);
    const range = spreadOf(item.day, SPREAD_SHOWN);
    if (range) {
      const said = el('small', 'lk-spread', W('spread', range));
      said.title = W('spreadTitle', range);
      row.append(said);
    }
    const parts = el('div', 'lk-parts');
    for (const part of item.parts) parts.append(partCell(item, part));
    card.append(parts);
    return card;
  }

  function daysBlock(data) {
    const roles = kit.eventDays(data);
    const block = el('section', 'lk-days');
    block.setAttribute('aria-label', W('days'));
    // A day that is over is no forecast any more; at the very end they stay.
    const ahead = days.filter((item) => item.parts.some((part) => !part.over));
    const shown = ahead.length ? ahead : days;
    const length = barHours(shown);
    for (const item of shown) block.append(dayRow(item, length, roles));
    const open = daysAreOpen();
    const more = button('lk-details', 'days', () => openDays(!open));
    more.setAttribute('aria-expanded', String(open));
    more.append(el('span', null, W(open ? 'daysLess' : 'daysMore')), chevron());
    block.append(more);
    return block;
  }

  /* ---------- the meteogram ---------- */

  /** The day the chart is of: the one picked, else today, else the first
      still to come. */
  function chartDay() {
    const has = (item) => item.hours.some((entry) => isNum(entry.temperature));
    const today = EFW_I18N.localDate(new Date());
    const own = pick && days.find((item) => item.day.date === pick.date);
    return own || days.find((item) => item.day.date === today && has(item))
      || days.find((item) => has(item) && item.parts.some((part) => !part.over)) || days.find(has) || null;
  }

  /** "15", or "3pm" on a twelve-hour clock. */
  function hourName(time) {
    const hour = EFW_I18N.hourOf(new Date(time));
    if (EFW_I18N.getClock() !== '12') return String(hour).padStart(2, '0');
    return `${hour % 12 || 12}${hour < 12 ? 'am' : 'pm'}`;
  }

  /** Whether the models are sure of a dry hour: no rain, no chance of any, and
      no weather code that says otherwise (51 and up: drizzle, rain, snow,
      thunder), which gives away a trace too small for the amount. Only then do
      its rain figures stay empty, since "0.0" reads as slight rain (2026-12-27,
      the owner). An unknown chance is not a sure one. */
  const surelyDry = (entry) => !(entry.precipitation > 0)
    && isNum(entry.precipitation_prob) && Math.round(entry.precipitation_prob) === 0
    && !(entry.weather && entry.weather.code >= 51);

  /** The rain of an hour as the chart writes it, without the unit. A trace is
      "0.0", and an amount shows at any chance: the two do not always agree, and
      a gap would hide that. */
  function fallOf(entry) {
    if (!isNum(entry.precipitation) || surelyDry(entry)) return '';
    const inches = EFW_I18N.rainUnit() === 'in';
    const amount = inches ? entry.precipitation / 25.4 : entry.precipitation;
    // Three characters at most, so that a downpour stays in its own column.
    const said = inches ? amount.toFixed(amount < 0.995 ? 2 : 1) : amount.toFixed(amount < 9.95 ? 1 : 0);
    return inches ? said.replace(/^0/, '') : said;
  }

  // Where each row of the chart sits, from the top in px.
  const CHART_ROWS = { clock: 16, sky: 24, icon: 28, sun: 80, top: 112, foot: 226, rain: 246, amount: 264, wind: 286, strip: 298, bar: 30, high: 328 };
  let chartAt = null; // {date, left}: how far the chart is scrolled, kept over a redraw

  /** The hours the sun is down, as [from, to] in ms, and every sunrise and
      sunset, between two moments. From the server's times (`daily[].sun`). */
  function nightsIn(from, to, fallback) {
    const turns = [];
    for (const day of last.daily || []) {
      for (const kind of ['sunrise', 'sunset']) {
        const at = day.sun && day.sun[kind] ? new Date(day.sun[kind]).getTime() : null;
        if (at !== null && at > from && at < to) turns.push({ at, kind });
      }
    }
    turns.sort((a, b) => a.at - b.at);
    const nights = [];
    // No turn at all: a polar day or night, or an old answer without the times.
    let dark = turns.length ? turns[0].kind === 'sunrise' : fallback;
    let start = from;
    for (const turn of turns.concat([{ at: to }])) {
      if (dark) nights.push([start, turn.at]);
      start = turn.at;
      dark = turn.kind === 'sunset';
    }
    return { nights, turns };
  }

  /** A day's hours with the night after it, as its card has them: late in the
      evening the chart still has something ahead. */
  function chartHours(item) {
    const night = item.parts.find((part) => part.key === 'night');
    const own = item.hours.map((entry) => entry.time);
    return item.hours.concat((night ? night.hours : []).filter((entry) => own.indexOf(entry.time) === -1));
  }

  /** The meteogram of one day (`item`, one of readDays'), hour by hour: the
      sky, the temperature, the chance of rain, the wind and the index. Wider
      than a phone, so it scrolls and opens at now. */
  function drawChart(box, data, item) {
    const hours = chartHours(item);
    const R = CHART_ROWS;
    const temps = hours.map((entry) => entry.temperature).filter(isNum);
    if (!temps.length) return;

    // The day's name stays while the hours scroll under it.
    const head = el('div', 'lk-chart-head');
    const date = EFW_I18N.dayStart(item.day.date).toLocaleDateString(EFW_I18N.locale(), { day: 'numeric', month: 'short' });
    head.append(el('h3', null, dayTitle(item)), el('small', null, [date, kit.roleLabel(kit.eventDays(data).get(item.day.date))].filter(Boolean).join(', ')));

    // What the two rows of figures are: a drop, and the wind with its unit.
    const names = svg('svg', { class: 'lk-chart-names', width: 34, height: R.high, viewBox: `0 0 34 ${R.high}`, role: 'img', 'aria-label': `${W('rainRow')}, ${EFW_I18N.T('now.rain')} (${EFW_I18N.rainUnit()}), ${EFW_I18N.T('now.wind')} (${EFW_I18N.windUnit()})` });
    const drop = svg('svg', { class: 'lk-mark', x: 0, y: R.rain - 13, width: 12, height: 16, viewBox: MARKS.rain[0] });
    drop.append(svg('path', { d: MARKS.rain[1] }));
    names.append(drop, svg('text', { class: 'lk-c-unit', x: 14, y: R.rain }, '%'), svg('text', { class: 'lk-c-unit', x: 0, y: R.amount }, EFW_I18N.rainUnit()), svg('text', { class: 'lk-c-unit', x: 0, y: R.wind }, EFW_I18N.windUnit()));

    const scroller = el('div', 'lk-chart');
    scroller.tabIndex = 0;
    scroller.setAttribute('role', 'group');
    scroller.setAttribute('aria-label', W('chartLabel'));
    const frame = el('div', 'lk-chart-frame');
    frame.append(names, scroller);
    box.append(head, frame);

    const room = scroller.clientWidth;
    // A finger's width on a phone. On a wider screen as narrow as the figures
    // allow, so that the whole day fits and no hour is cut off at the edge.
    const long = temps.some((t) => EFW_I18N.tempShort(t).length > 3);
    const step = Math.max(room < 600 ? 42 : long ? 27 : 23, room / hours.length);
    const wide = step * hours.length;
    const t0 = EFW.hourStart(hours[0].time);
    const tEnd = EFW.hourStart(hours[hours.length - 1].time) + HOUR;
    const x = (i) => i * step;
    const mid = (i) => (i + 0.5) * step;
    const xAt = (ms) => ((ms - t0) / HOUR) * step; // a moment, on the same scale
    const reach = temps.concat(hours.map((entry) => entry.temp_from), hours.map((entry) => entry.temp_to)).filter(isNum);
    const low = Math.min.apply(null, reach);
    const span = Math.max(8, Math.max.apply(null, reach) - low); // a calm day stays a calm line
    const y = (t) => R.foot - 34 - ((t - low) / span) * (R.foot - 34 - R.top - 14);

    const pic = svg('svg', { class: step < 34 ? 'is-tight' : '', width: wide, height: R.high, viewBox: `0 0 ${wide} ${R.high}`, 'aria-hidden': 'true' });
    const row = (className, i, at, content, more) => pic.append(svg('text', Object.assign({ class: className, x: mid(i), y: at }, more), content));

    // Night: a darker ground, with the minute the sun rises and sets.
    const sun = nightsIn(t0, tEnd, EFW.isDark(hours[Math.floor(hours.length / 2)]));
    for (const [from, to] of sun.nights) pic.append(svg('rect', { class: 'lk-c-night', x: xAt(from), y: R.sky, width: xAt(to) - xAt(from), height: R.strip - R.sky }));

    // What "now" shows, when an hour or a part was tapped.
    const mine = pickedPart();
    const kept = hours.find((entry) => pick && entry.time === pick.time) || null;
    if (mine && mine.item === item && xAt(mine.part.end) > 0 && mine.part.start < tEnd) {
      pic.append(svg('rect', { class: 'lk-c-part', x: Math.max(0, xAt(mine.part.start)), y: 0, width: Math.min(wide, xAt(mine.part.end)) - Math.max(0, xAt(mine.part.start)), height: R.strip }));
    }
    const cursor = svg('rect', { class: 'lk-c-part', y: 0, width: step, height: R.strip, visibility: 'hidden' });
    pic.append(cursor);

    // Rain from the foot up: the height is the chance.
    hours.forEach((entry, i) => {
      if (!isNum(entry.precipitation_prob) || entry.precipitation_prob < MARGIN_DRY) return;
      const tall = (entry.precipitation_prob / 100) * (R.foot - R.top) * 0.62;
      pic.append(svg('rect', { class: 'lk-c-rain', x: x(i) + 1, y: R.foot - tall, width: step - 2, height: tall }));
    });

    // How far the models are apart: a band round the line, one piece for each
    // unbroken run of hours that have it.
    let run = [];
    const band = () => {
      if (run.length > 1) {
        const edge = (list, key) => list.map((i) => `${mid(i).toFixed(1)} ${y(hours[i][key]).toFixed(1)}`).join('L');
        pic.append(svg('path', { class: 'lk-c-band', d: `M${edge(run, 'temp_to')}L${edge(run.slice().reverse(), 'temp_from')}Z` }));
      }
      run = [];
    };
    hours.forEach((entry, i) => { if (isNum(entry.temp_from) && isNum(entry.temp_to)) run.push(i); else band(); });
    band();

    for (const turn of sun.turns) {
      const at = Math.max(26, Math.min(wide - 26, xAt(turn.at)));
      const mark = svg('g', { class: 'lk-c-sun', transform: `translate(${at.toFixed(1)} ${R.sun})` });
      // Half a sun on the horizon, with an arrow up or down over it.
      mark.append(
        svg('path', { d: `M-9 0H9M-5 0a5 5 0 0 1 10 0M0-16v7${turn.kind === 'sunrise' ? 'M-3-13 0-16l3 3' : 'M-3-12 0-9l3-3'}` }),
        svg('text', { y: 16 }, EFW_I18N.time(new Date(turn.at)))
      );
      mark.append(svg('title', {}, W(turn.kind)));
      pic.append(mark);
    }

    let path = '';
    hours.forEach((entry, i) => {
      if (isNum(entry.temperature)) path += `${path ? 'L' : 'M'}${mid(i).toFixed(1)} ${y(entry.temperature).toFixed(1)}`;
    });
    pic.append(svg('path', { class: 'lk-c-temp', d: path }));

    // A line for now, under the figures so that it strikes none out.
    const past = xAt(Date.now());
    const today = past > 0 && past < wide;
    const turn = hours.findIndex((entry, i) => i && EFW_I18N.hourOf(new Date(entry.time)) === 0);
    if (turn > 0) pic.append(svg('line', { class: 'lk-c-day', x1: x(turn), x2: x(turn), y1: 2, y2: R.strip }));
    if (today) pic.append(svg('line', { class: 'lk-c-now', x1: past, x2: past, y1: R.sky, y2: R.strip }));

    // Every hour's own figures. The pictures have a margin of their own, so
    // they may stand a little closer than their size.
    const size = Math.min(44, step + 4);
    // "100" is wider than an hour where the whole day fits the page.
    const narrow = (said) => (step < 30 && String(said).length > 2 ? { style: 'font-size: 0.75rem' } : {});
    hours.forEach((entry, i) => {
      row('lk-c-hour', i, R.clock, hourName(entry.time));
      const sky = skyOf(entry);
      const drawn = sky && EFW.paintSky(el('span'), sky, '', EFW.isDark(entry));
      const img = drawn && drawn.querySelector('img');
      if (img) pic.append(svg('rect', { class: `lk-c-sky${drawn.classList.contains('is-night-sky') ? ' is-night-sky' : ''}`, x: x(i), y: R.sky + 1, width: step + 0.4, height: 36 }));
      if (img) pic.append(svg('image', { href: img.getAttribute('src'), x: mid(i) - size / 2, y: R.icon + 15 - size / 2, width: size, height: size }));
      if (isNum(entry.temperature)) row('lk-c-t', i, y(entry.temperature) - 10, EFW_I18N.tempShort(entry.temperature));
      if (isNum(entry.precipitation_prob) && !surelyDry(entry)) row(`lk-c-p${entry.precipitation_prob < MARGIN_DRY ? ' is-dry' : ''}`, i, R.rain, Math.round(entry.precipitation_prob), narrow(Math.round(entry.precipitation_prob)));
      const fall = fallOf(entry);
      if (fall) row(`lk-c-mm${Number(fall) ? '' : ' is-dry'}`, i, R.amount, fall);
      if (isNum(entry.wind_speed_kmh)) row('lk-c-w', i, R.wind, EFW_I18N.wind(entry.wind_speed_kmh, { unit: false }), narrow(EFW_I18N.wind(entry.wind_speed_kmh, { unit: false })));
      if (!isNum(entry.score)) return;
      const fill = entry.color || EFW.band(entry.score).color;
      pic.append(svg('rect', { x: x(i), y: R.strip, width: step + 0.4, height: R.bar, fill }));
      row('lk-c-score', i, R.strip + 20, entry.score.toFixed(1).replace('10.0', '10'), { fill: EFW.contrastText(fill) });
    });

    // Warnings: a line over the hours they are for, in their own colour.
    for (const range of EFW.warningRanges(data.warnings).concat(EFW.furcasterRanges(data.furcaster_warnings))) {
      const from = Math.max(0, xAt(new Date(range.start).getTime()));
      const to = Math.min(wide, range.end ? xAt(new Date(range.end).getTime()) : wide);
      if (to <= from) continue;
      const line = svg('rect', { x: from, y: R.sky - 3, width: Math.max(4, to - from), height: 4, fill: range.color });
      line.append(svg('title', {}, range.title || range.outsideLabel || ''));
      pic.append(line);
    }

    // The hours that are over are faded.
    const gone = Math.floor(past / step);
    if (today && gone) pic.append(svg('rect', { class: 'lk-c-past', x: 0, y: 0, width: x(gone), height: R.high }));

    // A click on an hour shows it in "now"; the same click again, or "Back to
    // now", lets it go.
    const at = (event) => hours[Math.floor((event.clientX - pic.getBoundingClientRect().left) / step)];
    const point = (entry) => {
      cursor.setAttribute('visibility', entry ? 'visible' : 'hidden');
      if (entry) cursor.setAttribute('x', x(hours.indexOf(entry)));
    };
    point(kept);
    pic.addEventListener('pointermove', (event) => {
      if (event.pointerType === 'mouse') point(at(event) || kept);
    });
    pic.addEventListener('pointerleave', () => point(kept));
    pic.addEventListener('click', (event) => {
      const entry = at(event);
      if (entry && isNum(entry.score)) choose(kept === entry ? null : { date: item.day.date, time: entry.time });
    });
    scroller.append(pic);

    // Where it was, else at the part picked, else just before now.
    const same = chartAt && chartAt.date === item.day.date && !(mine && mine.item === item);
    scroller.scrollLeft = same ? chartAt.left : (mine && mine.item === item ? xAt(mine.part.start) : today ? x(gone - 1) : 0);
    chartAt = { date: item.day.date, left: scroller.scrollLeft };
    scroller.addEventListener('scroll', () => { chartAt = { date: item.day.date, left: scroller.scrollLeft }; }, { passive: true });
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
    const rain = rainFigure(facts);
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
    // Two halves: one under the other on a phone, side by side from a tablet
    // up, with the words under "now" (2026-12-27, the owner).
    const here = el('div', 'lk-side');
    const ahead = el('div', 'lk-main');
    host.append(here, ahead);
    const now = facts ? nowBlock(facts) : null;
    if (now) here.append(now);
    const box = wordsBlock();
    if (box) here.append(box);
    if (kit.details()) {
      const item = chartDay();
      if (item) {
        const part = el('section', 'lk-chart-box');
        ahead.append(part);
        drawChart(part, last, item);
        if (item.hours.some((entry) => isNum(entry.temp_from))) part.append(el('p', 'lk-quiet', W('keyBand')));
      }
    }
    ahead.append(daysBlock(last));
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
