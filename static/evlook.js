/* How an event's forecast is drawn (2026-12-20, the owner: the page looked
   generated; the timetable for phones, the meteogram for the details, new
   tiles for a large screen).

     phone, simple view    the timetable: a line per day, its morning,
                           afternoon and evening, the day's rain and its
                           high and low at the right end
     wide, simple view     the board: the hour it is now large on the left,
                           the days beside it (settled 2026-12-21)
     details               the meteogram: the whole con on one line of time.
                           An hour picked on it drives the readings below
                           (app.js, pickHour).

   Every look starts with a summary of the con's forecast in a few plain
   sentences (summaryText; 2026-12-21, the owner: "Summary" where "Now in
   Paris" stood). Nothing is circled any more, and what to bring is gone.

   What they share: no boxes, no pills, no emoji. Colour means the index and
   nothing else. The words are the server's (app/verdict.py), but for the
   summary, which is put together here.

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
      summary: 'Summary', now: 'Now', measured: 'Measured in {place} at {time}', of10: 'of 10', rain: '{p}% rain', dry: 'dry', high: 'High', low: 'Low',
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
      key: 'The line is the temperature, blue the chance of rain, the strip the index. Pick an hour to see it in full below.', back: 'Back to now',
      chartLabel: 'Temperature, chance of rain and the index for every hour of the event',
    },
    de: {
      summary: 'Zusammenfassung', now: 'Jetzt', measured: 'Gemessen in {place} um {time}', of10: 'von 10', rain: '{p} % Regen', dry: 'trocken', high: 'Höchst', low: 'Tiefst',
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
      key: 'Die Linie ist die Temperatur, blau die Regenwahrscheinlichkeit, der Streifen der Index. Wähle eine Stunde, dann steht sie unten ganz ausführlich.', back: 'Zurück zu jetzt',
      chartLabel: 'Temperatur, Regenwahrscheinlichkeit und Index für jede Stunde des Events',
    },
  };

  let kit = null; // app.js's helpers, from the last render
  let last = null; // the payload last drawn, for a resize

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

  /** "[drop] 80%": the chance of rain, or nothing when there is none to tell.
      With `words`, "[drop] 80 % chance" (the line under "now"). */
  function chance(kind, p, always, words) {
    if (!isNum(p)) return null;
    if (kind === 'thunder' && p < THUNDER_MIN) return null;
    if (kind === 'rain' && p < MARGIN_DRY && !always) return null;
    const node = el('span', `lk-chance is-${kind}`);
    node.title = W(kind === 'rain' ? 'rainChance' : 'thunderChance', { p: Math.round(p) });
    node.append(mark(kind), el('span', null, words ? EFW_I18N.T('now.chance', { p: Math.round(p) }) : `${Math.round(p)}%`));
    return node;
  }

  /** The chance of rain and, when worth it, of a thunderstorm, together. */
  function chances(rain, thunder, className, always, words) {
    const box = el('span', className || 'lk-chances');
    const wet = chance('rain', rain, always, words);
    const storm = chance('thunder', thunder, false, words);
    if (wet) box.append(wet);
    if (storm) box.append(storm);
    return box;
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

  /** "Summary", and the con's forecast told in a few sentences: in a box of
      its own, under "Now" (2026-12-21, the owner). */
  function summaryBlock(days) {
    const text = summaryText(days);
    const block = el('section', 'lk-sum');
    if (!text) return block;
    block.append(el('h2', 'lk-when', W('summary')), el('p', 'lk-sum-text', text));
    return block;
  }

  /* ---------- parts every look has ---------- */

  /** One hour told: where, how warm, what sky, the index, and its words.
      `entry` is an hour of the forecast; `label` says which. */
  function hourBlock(entry, label) {
    const block = el('section', 'lk-now');
    const verdict = entry.verdict || {};
    const facts = el('div', 'lk-now-facts');
    const text = (entry.weather && entry.weather.text) || '';
    const sky = EFW.paintSky(el('span', 'lk-sky'), EFW.daySky(entry), text, EFW.isDark(entry));
    // "Light rain, [drop] 95 % chance" (2026-12-21: "95% rain" read oddly).
    const more = el('span', 'lk-now-more');
    const odds = chances(entry.precipitation_prob, entry.thunder_prob, null, true, true);
    if (text) more.append(el('span', null, odds.childNodes.length ? `${text},` : text));
    if (odds.childNodes.length) more.append(odds);
    facts.append(
      sky,
      el('b', 'lk-now-temp', isNum(entry.temperature) ? EFW_I18N.tempShort(entry.temperature) : ''),
      more
    );
    // The index's name over the figure, "of 10" on the figure's line: the
    // long "of 10 on the Fursuiting Index" beside it wrapped badly (2026-12-21).
    const score = el('div', 'lk-now-score');
    const figure = el('span', 'lk-now-figure');
    figure.append(stamp(entry.score, entry.color), el('span', 'lk-of10', W('of10')));
    score.append(el('span', 'lk-index-name', FW_SUIT.indexName(kit.suitParts(last))), figure);
    const words = el('div', 'lk-now-words');
    words.append(el('h2', null, verdict.headline || entry.label || ''), el('p', null, verdict.line || ''));
    words.classList.toggle('is-safety', Boolean(verdict.safety));
    block.append(el('p', 'lk-when', label), words, facts, score);
    return block;
  }

  /** The hour it is: its forecast, or what was measured (the detailed view's
      "Right now" switch: app.js, shownHour is then nothing). */
  function nowBlock(data) {
    const place = kit.clockPlace(data);
    const entry = kit.shownHour();
    if (entry) return hourBlock(entry, W('now'));
    const seen = data.current;
    if (!seen || !data.fsi) return el('section', 'lk-now');
    return hourBlock(Object.assign({}, data.fsi, {
      temperature: seen.temperature, icon: seen.weather && seen.weather.icon, weather: seen.weather, precipitation_prob: null,
      time: seen.time || data.fsi.time, is_day: seen.is_day,
    }), W('measured', { place, time: EFW_I18N.time(seen.time_local) }));
  }

  /** The mascot, as happy as the hour. Standing on the page, not in a box. */
  function mascot(data) {
    const set = data.site && data.site.mascot;
    const entry = kit.shownHour();
    if (!entry || (set && set.enabled === false)) return null;
    const from = EFW.hourStart(entry.time);
    const danger = EFW.hazardDuring(data.warnings, from, from + HOUR);
    const src = kit.mascotImage(danger ? 'danger' : EFW.band(entry.score).key);
    if (/(^|\/)placeholder\.svg$/.test(src)) return null; // nobody drew this band: no dashed stand-in
    const img = el('img', 'lk-mascot');
    img.alt = '';
    img.src = src;
    return img;
  }

  /* What to bring left the forecast on 2026-12-21 (the owner); bring.js stays
     for the front page. */

  /** "Sunday" with "20 Dec, Day 1" under it. */
  function dayHead(item, roles) {
    const head = el('span', 'lk-day');
    const role = kit.roleLabel(roles.get(item.day.date));
    const date = EFW_I18N.dayStart(item.day.date).toLocaleDateString(EFW_I18N.locale(), { day: 'numeric', month: 'short' });
    head.append(el('b', null, item.names.long), el('small', null, [date, role].filter(Boolean).join(', ')));
    return head;
  }

  /* ---------- the timetable ---------- */

  /** A day's chance of rain, the highest of its parts on show, and its high
      and low, the temperatures at the right end (2026-12-21, the owner). */
  function dayFacts(item, tag, className, rainUnder) {
    const facts = el(tag, className);
    // The day's own parts: the night after it belongs to the next date.
    const own = item.parts.filter((part) => part.key !== 'night');
    const rains = own.map((part) => part.rain).filter(isNum);
    const rain = rains.length ? Math.max.apply(null, rains) : item.day.precipitation_prob;
    const thunder = highest(own.map((part) => part.thunder).concat(item.day.thunder_prob));
    const wet = isNum(rain) ? chances(rain, thunder, 'lk-chances lk-day-rain', true) : null;
    // Said, as the detailed view counts all 24 hours: 2 % here and 24 % there
    // looked like a mistake (2026-12-23).
    if (wet && rains.length) wet.firstChild.prepend(el('span', 'lk-day-when', W('daytime')));
    const hilo = el('span', 'lk-day-temps');
    const high = EFW_I18N.tempShort(item.day.temp_max);
    const low = EFW_I18N.tempShort(item.day.temp_min);
    hilo.title = W('highLow', { high, low });
    hilo.append(el('b', null, high), ` / ${low}`);
    // In a column the rain goes left of the temperatures, in a row under them.
    // An empty line where a day has no chance of rain, so the columns stay level.
    if (!rainUnder) facts.append(wet || el('span'));
    facts.append(hilo);
    const range = spreadOf(item.day, SPREAD_SHOWN);
    if (range) {
      const said = el('span', 'lk-day-spread', W('spread', range));
      said.title = W('spreadTitle', range);
      facts.append(said);
    }
    if (wet && rainUnder) facts.append(wet);
    return facts;
  }

  function table(host, data, days) {
    const roles = kit.eventDays(data);

    const node = el('table', 'lk-table');
    const head = el('tr');
    head.append(el('td'));
    for (const [key] of PARTS()) head.append(thead(partName(key)));
    head.append(thead(`${W('high')}, ${W('low')}`, 'lk-hilo'));
    const body = el('tbody');
    for (const item of days) {
      const row = el('tr');
      const th = el('th');
      th.scope = 'row';
      th.append(dayHead(item, roles));
      row.append(th);
      for (const part of item.parts) {
        const cell = el('td', `lk-part${part.over ? ' is-over' : ''}`);
        cell.title = partSpan(item, part);
        if (part.sky) {
          const in1 = el('div', 'lk-cell');
          const say = el('span', 'lk-say');
          say.append(
            el('span', 'lk-say-head', part.verdict ? part.verdict.headline : ''),
            chances(part.rain, part.thunder, null, true)
          );
          in1.append(
            EFW.paintSky(el('span', 'lk-sky'), part.sky, '', part.dark),
            el('b', 'lk-temp', isNum(part.temp) ? EFW_I18N.tempShort(part.temp) : ''),
            stamp(part.score, part.color),
            say
          );
          cell.append(in1);
        }
        row.append(cell);
      }
      row.append(dayFacts(item, 'td', 'lk-hilo', true));
      body.append(row);
    }
    const thd = el('thead');
    thd.append(head);
    node.append(thd, body);

    host.append(top1(data), summaryBlock(days), node);
    noteFirst(host);
  }

  function thead(words, className) {
    const th = el('th', className, words);
    th.scope = 'col';
    return th;
  }

  /** The hour it is now across the top, the mascot at its end. */
  function top1(data) {
    const head = el('div', 'lk-top');
    head.append(nowBlock(data));
    const who = mascot(data);
    if (who) head.append(who);
    return head;
  }

  /* ---------- the days as columns ---------- */

  /** One part of a day: its name; the temperature, the index and, at the
      right end like the day's high and low, the chance of rain (2026-12-21,
      the owner: "5° (score) [drop] X%"), a thunderstorm's under it when there
      is one; then the sky and its words. */
  function partRow(item, part) {
    const row = el('div', `lk-slot${part.over ? ' is-over' : ''}`);
    const name = el('span', 'lk-slot-name', partName(part.key));
    name.title = partSpan(item, part);
    row.append(name);
    // Always the same four lines, empty where there is nothing, so the parts
    // stand level across the days (evlook.css, subgrid).
    if (!part.sky) {
      row.append(el('span', 'lk-slot-line'), el('span'), el('span', 'lk-slot-storm'), el('span', 'lk-slot-say'));
      return row;
    }
    const line = el('div', 'lk-slot-line');
    line.append(
      el('b', 'lk-temp', isNum(part.temp) ? EFW_I18N.tempShort(part.temp) : ''),
      stamp(part.score, part.color)
    );
    const wet = chance('rain', part.rain, true);
    const say = el('div', 'lk-slot-say');
    say.append(EFW.paintSky(el('span', 'lk-sky'), part.sky, '', part.dark), el('span', null, (part.verdict && part.verdict.headline) || ''));
    // A thunderstorm under the rain, at the same right end.
    const storm = el('span', 'lk-slot-storm');
    const bolt = chance('thunder', part.thunder);
    if (bolt) storm.append(bolt);
    row.append(line, wet || el('span'), storm, say);
    return row;
  }

  function dayColumn(item, roles) {
    const col = el('section', 'lk-col');
    const name = el('h3');
    name.append(dayHead(item, roles));
    const parts = el('div', 'lk-slots');
    for (const part of item.parts) parts.append(partRow(item, part));
    col.append(name, dayFacts(item, 'p', 'lk-col-hilo'), parts);
    return col;
  }

  function dayColumns(data, days) {
    const roles = kit.eventDays(data);
    const row = el('div', 'lk-cols');
    row.style.setProperty('--days', days.length);
    // The day, its high and low, and four lines for each part: the card's own
    // height, so a part more or less never leaves a line outside the box.
    row.style.setProperty('--lk-rows', 2 + 4 * PARTS().length);
    for (const item of days) row.append(dayColumn(item, roles));
    return row;
  }

  /** Now large on the left, the summary in its box under it, the days beside. */
  function board(host, data, days) {
    const side = el('div', 'lk-side');
    const now = nowBlock(data);
    const who = mascot(data);
    if (who) now.append(who);
    side.append(now, summaryBlock(days));
    host.append(side, dayColumns(data, days));
    noteFirst(host);
  }

  /** A sample before its own dates: a line over the forecast that says the
      days are today's weather at the venue (app.js, previewNote). */
  function noteFirst(host) {
    if (kit.note) host.prepend(el('p', 'lk-note', kit.note));
  }

  /* ---------- the meteogram ---------- */

  function chart(host, data, days) {
    const top = el('div', 'lk-top');
    const say = el('div', 'lk-readout');
    say.append(nowBlock(data));
    top.append(say);
    const who = mascot(data);
    if (who) top.append(who);

    const scroller = el('div', 'lk-chart');
    const foot = el('div', 'lk-foot');
    const banded = days.some((item) => item.hours.some((entry) => isNum(entry.temp_from)));
    foot.append(el('p', 'lk-quiet', W('key').replace('. ', banded ? `. ${W('keyBand')} ` : '. ')));
    host.append(top, summaryBlock(days), scroller, foot);
    noteFirst(host);
    drawChart(scroller, say, data, days);
  }

  /** The hours the meteogram shows (2026-12-21): from LEAD hours before now,
      not the whole of a day mostly gone by, to the end of the event and LEAD
      hours past it on a day that is not one of the event's own. */
  const LEAD = 3;
  function chartDays(data, days) {
    const roles = kit.eventDays(data);
    const event = data.event || {};
    const endIso = (event.preview && event.preview.end) || event.end;
    const after = endIso ? new Date(endIso).getTime() + LEAD * HOUR : Infinity;
    const from = EFW.hourStart(Date.now()) - LEAD * HOUR;
    const cut = days.map((item) => {
      const until = roles.has(item.day.date) ? Infinity : after;
      return Object.assign({}, item, {
        hours: item.hours.filter((entry) => {
          const at = EFW.hourStart(entry.time);
          return at >= from && at < until;
        }),
      });
    }).filter((item) => item.hours.length);
    // A con long gone by, or a reading of an old copy: all of it.
    return cut.length ? cut : days;
  }

  function drawChart(scroller, say, data, all) {
    const roles = kit.eventDays(data);
    const days = chartDays(data, all);
    const hours = [].concat.apply([], days.map((item) => item.hours));
    if (!hours.length) return;
    const t0 = EFW.hourStart(hours[0].time);
    const tEnd = EFW.hourStart(hours[hours.length - 1].time) + HOUR;
    const wide = Math.max(scroller.clientWidth, hours.length * 7);
    const phone = scroller.clientWidth < 700;
    // The rest of the window, within reason; a phone gets a fixed height.
    const room = window.innerHeight - scroller.getBoundingClientRect().top - window.scrollY - 110;
    const high = phone ? 380 : Math.max(380, Math.min(620, room));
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

    const pic = svg('svg', { width: wide, height: high, viewBox: `0 0 ${wide} ${high}`, role: 'img', 'aria-label': W('chartLabel') });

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
    days.forEach((item) => {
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
    days.forEach((item) => {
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
    let lastLow = -99; // a low at midnight belongs to both days: written once
    // Is there rain under a label that hangs below the line? Then it goes over it.
    const wetUnder = (i, top) => [i - 1, i, i + 1].some((k) => k >= 0 && k < rainTop.length && rainTop[k] < top + 4);
    days.forEach((item) => {
      const own = item.hours.map((entry, i) => ({ t: entry.temperature, i: i0 + i })).filter((p) => isNum(p.t));
      if (own.length && x(item.hours.length) >= 40) {
        const hi = own.reduce((a, b) => (b.t > a.t ? b : a));
        const lo = own.reduce((a, b) => (b.t < a.t ? b : a));
        const mark = (p, dy, cls) => pic.append(svg('text', {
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
      pic.append(svg('rect', { class: 'lk-c-past', x: 0, y: plotTop - 8, width: x(past), height: high }));
      pic.append(svg('line', { class: 'lk-c-now', x1: x(past), x2: x(past), y1: plotTop - 8, y2: high }));
    }
    const cursor = svg('line', { class: 'lk-c-cursor', y1: plotTop - 8, y2: high, visibility: 'hidden' });
    pic.append(cursor);

    // Pointing at an hour reads it out above; a click keeps it, and the
    // readings under the chart follow (app.js, pickHour). The same click
    // again, or the words "Back to now", let it go.
    const at = (event) => hours[Math.floor((event.clientX - pic.getBoundingClientRect().left) / step)];
    let shown = null;
    const show = (entry, kept) => {
      shown = entry ? entry.time : null;
      cursor.setAttribute('visibility', entry ? 'visible' : 'hidden');
      if (!entry) {
        say.replaceChildren(nowBlock(data));
        return;
      }
      const i = hours.indexOf(entry);
      cursor.setAttribute('x1', x(i) + step / 2);
      cursor.setAttribute('x2', x(i) + step / 2);
      const block = hourBlock(entry, EFW_I18N.dateTime(entry.time, { weekday: 'long' }));
      if (kept) {
        const back = el('button', 'lk-back', W('back'));
        back.type = 'button';
        back.addEventListener('click', () => kit.clearPick());
        block.querySelector('.lk-when').append(' ', back);
      }
      say.replaceChildren(block);
    };
    const keptHour = () => {
      const hour = kit.pickedHour();
      return hour ? hours.find((entry) => entry.time === hour.time) || null : null;
    };
    pic.addEventListener('pointermove', (event) => {
      const entry = at(event);
      if (event.pointerType === 'mouse' && entry && isNum(entry.score) && entry.time !== shown) show(entry, entry === keptHour());
    });
    pic.addEventListener('click', (event) => {
      const entry = at(event);
      if (entry && isNum(entry.score)) kit.pickHour('meteogram', entry.time);
    });
    pic.addEventListener('pointerleave', (event) => {
      if (event.pointerType === 'mouse') show(keptHour(), true);
    });
    kit.registerChart('meteogram', scroller, null, hours);
    sync = () => show(keptHour(), true);
    if (keptHour()) sync();
    scroller.replaceChildren(pic);
  }

  /* ---------- in and out ---------- */

  const LOOKS = { board, table, chart };
  const PHONE = '(max-width: 759px)';
  let sync = null; // brings the meteogram in line with the picked hour

  function current() {
    if (!kit || !kit.easy) return 'chart';
    if (window.matchMedia && matchMedia(PHONE).matches) return 'table';
    // A large screen: the board (settled 2026-12-21, ab.js "ev-desk"; now on
    // top with today wide, and the timetable, went).
    return 'board';
  }

  /** Draw the page's forecast, or take it away when there is none. */
  function render(data, helpers) {
    last = data;
    kit = helpers;
    sync = null;
    const host = document.getElementById('ev-look');
    if (!host) return;
    const on = Boolean((data.daily || []).length);
    host.hidden = !on;
    document.body.classList.toggle('has-look', on);
    host.className = `look is-${current()}`;
    host.replaceChildren();
    if (on) LOOKS[current()](host, data, readDays(data));
  }

  function clear() {
    last = null;
    sync = null;
    const host = document.getElementById('ev-look');
    if (host) host.hidden = true;
    document.body.classList.remove('has-look');
  }

  // The meteogram is drawn for the width it has, and a phone gets another
  // look; a phone's address bar sliding away changes only the height and
  // must not redraw anything.
  let width = window.innerWidth;
  window.addEventListener('resize', () => {
    if (!last || window.innerWidth === width) return;
    width = window.innerWidth;
    requestAnimationFrame(() => {
      const host = document.getElementById('ev-look');
      if (last && (current() === 'chart' || !host.classList.contains(`is-${current()}`))) render(last, kit);
    });
  });

  return { render, clear, sync: () => { if (sync) sync(); } };
})();
