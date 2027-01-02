/* Weatherfur widget -- the page other sites put in an <iframe>.

   Everything it shows comes from its own address (documented, with a builder,
   on /widget):

     lat, lon     a place; the nearest DWD forecast station is used. Leave out
                  for the venue, where "now" is the station's measurement.
     start, end   a time range (ISO date or date-time, venue time). Without it:
                  the next 24 hours. With it: the range plus `margin` hours
                  either side for travel, the range itself outlined.
     margin       hours either side of the range, 0-12, default 4
     title        your own heading, e.g. the name of the meet-up
     lang         en | de            units   C | F         clock  24 | 12
     theme        dark | light | auto         layout  card | bar
     accent       your brand colour, hex (e8590c or #e8590c): links, the
                  name, the glow in the card's corner
     bg           the card's colour, hex; the text turns dark or light to
                  suit it, whatever `theme` says
     mascot       0 hides it
     layout       card | bar | mini (the score alone, a badge)
     font         site | system | rounded | serif | mono
     size         s | m | l          density  compact | cozy | roomy
     radius       the card's corners, 0-32 px (default 20)
     border       0: no edge and no shadow
     pattern      0: no graph paper and no corner glow
     bg           also "none": no card at all, the host page behind
     hide         any of brand,eyebrow,title,mascot,advice,source,stats,
                  bars,rain,axis,readout,notes,foot (comma-separated)

   Since 2026-11-29 a range the forecast does not reach yet shows the
   crystal ball in Europe (/api/embed `crystal`): what those days are
   typically like at the place, and whether ECMWF leans warmer or colder,
   wetter or drier.

   Self-contained on purpose: no localStorage (a third-party frame often may
   not touch it, and throwing there would take the widget down with it), and
   its own few strings rather than the site's phrase book. Plain ES2018 -- it
   runs on whatever browser the host page's readers have. */

(function () {
  'use strict';

  const params = new URLSearchParams(location.search);
  const REFRESH_MS = 10 * 60 * 1000;
  const HOUR_MS = 3600 * 1000;

  const pick = (name, allowed, fallback) => {
    const value = (params.get(name) || '').toLowerCase();
    return allowed.indexOf(value) !== -1 ? value : fallback;
  };
  const browserLang = (navigator.language || 'en').toLowerCase().indexOf('de') === 0 ? 'de' : 'en';
  const LANG = pick('lang', ['en', 'de'], browserLang);
  const UNITS = pick('units', ['c', 'f'], 'c').toUpperCase();
  const CLOCK = pick('clock', ['24', '12'], '24');
  const THEME = pick('theme', ['dark', 'light', 'auto'], 'dark');
  const LAYOUT = pick('layout', ['card', 'bar', 'mini'], 'card');
  const FONT = pick('font', ['site', 'system', 'rounded', 'serif', 'mono'], 'site');
  const SIZE = pick('size', ['s', 'm', 'l'], 'm');
  const DENSITY = pick('density', ['compact', 'cozy', 'roomy'], 'cozy');
  const PARTS = ['brand', 'eyebrow', 'title', 'mascot', 'advice', 'source', 'stats', 'bars', 'rain', 'axis', 'readout', 'notes', 'foot'];
  const HIDE = (params.get('hide') || '').toLowerCase().split(',').map((p) => p.trim()).filter((p) => PARTS.indexOf(p) !== -1);
  const MASCOT = params.get('mascot') !== '0' && HIDE.indexOf('mascot') === -1;
  const TITLE = (params.get('title') || '').trim().slice(0, 80);
  const FRAME_ID = (params.get('id') || '').slice(0, 40);

  const root = document.documentElement;
  root.dataset.theme = THEME;
  root.dataset.layout = LAYOUT;
  root.dataset.font = FONT;
  root.dataset.size = SIZE;
  root.dataset.density = DENSITY;
  if (params.get('border') === '0') root.dataset.flat = '1';
  if (params.get('pattern') === '0') root.dataset.plain = '1';
  for (const part of HIDE) root.classList.add(`hide-${part}`);
  root.lang = LANG;
  {
    const radius = Number(params.get('radius'));
    if (params.get('radius') !== null && isFinite(radius)) root.style.setProperty('--w-radius', `${Math.max(0, Math.min(32, Math.round(radius)))}px`);
  }

  /* ------------------------------------------------------- own colours */

  /* A hex colour from the address, or null: a typo costs the colour, never
     the widget. */
  const hexParam = (name) => {
    const value = (params.get(name) || '').trim().replace(/^#/, '');
    return /^([0-9a-f]{3}|[0-9a-f]{6})$/i.test(value) ? `#${value.toLowerCase()}` : null;
  };
  const ACCENT = hexParam('accent');
  const BG = hexParam('bg');
  // No card at all: the page behind the frame is the ground.
  const NO_BG = (params.get('bg') || '').toLowerCase() === 'none';
  if (NO_BG) root.dataset.nobg = '1';

  function rgb(hex) {
    let digits = hex.slice(1);
    if (digits.length === 3) digits = digits.split('').map((c) => c + c).join('');
    return [0, 2, 4].map((i) => parseInt(digits.slice(i, i + 2), 16));
  }
  function luminance(colour) {
    const [r, g, b] = colour.map((v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  function contrast(a, b) {
    const x = luminance(a);
    const y = luminance(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  }
  const mix = (a, b, share) => a.map((v, i) => Math.round(v * (1 - share) + b[i] * share));
  const css = (colour) => `rgb(${colour.join(' ')})`;

  /* The theme's own card colours (theme.css, embed.css), to measure against
     when only the accent is the host's. */
  const DARK_CARD = [19, 23, 29];
  const LIGHT_CARD = [246, 247, 249];

  /**
   * The host's colours, on top of the theme. A card colour decides light or
   * dark by itself, so the text always reads on it. The accent is kept as
   * given for the glow; where it is text (links, the name), it is mixed
   * towards the ink until it reads (4.5:1) on the card.
   */
  function applyColours() {
    const style = root.style;
    let light;
    let card;
    if (BG) {
      card = rgb(BG);
      light = contrast(card, [0, 0, 0]) >= contrast(card, [255, 255, 255]);
      root.dataset.theme = light ? 'light' : 'dark';
      const toward = light ? [0, 0, 0] : [255, 255, 255];
      style.setProperty('--card-solid', BG);
      style.setProperty('--card', BG);
      style.setProperty('--surface-2', css(mix(card, toward, 0.08)));
      style.setProperty('--glass-edge', css(mix(card, toward, 0.16)));
    } else {
      light =
        THEME === 'light' ||
        (THEME === 'auto' && !!window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches);
      card = light ? LIGHT_CARD : DARK_CARD;
    }
    if (!ACCENT) return;
    const accent = rgb(ACCENT);
    const ink = light ? [0, 0, 0] : [255, 255, 255];
    let share = 0;
    let readable = accent;
    while (contrast(readable, card) < 4.5 && share < 1) {
      share = Math.min(1, share + 0.1);
      readable = mix(accent, ink, share);
    }
    style.setProperty('--tint', ACCENT);
    style.setProperty('--accent', css(readable));
    style.setProperty('--link', css(readable));
    style.setProperty('--accent-ink', contrast(accent, [0, 0, 0]) >= contrast(accent, [255, 255, 255]) ? '#0e1116' : '#ffffff');
  }
  applyColours();
  // "Follow the reader" can change under a running widget.
  if (THEME === 'auto' && !BG && window.matchMedia) {
    const query = matchMedia('(prefers-color-scheme: light)');
    if (query.addEventListener) query.addEventListener('change', applyColours);
  }

  const STRINGS = {
    en: {
      eyebrow: 'Fursuiting index',
      liveTitle: '{place}, next 24 hours',
      rangeTitle: '{span}',
      now: 'Now',
      high: 'High',
      low: 'Low',
      rain: 'Rain',
      index: 'Index',
      measured: 'Measured {time}',
      forecastNow: 'Forecast for {time}',
      average: 'Average over the event, lowest {min} at {time}',
      best: 'Best for suiting: {spans}',
      noGood: 'No good suiting hours in this range.',
      travel: '±{n} h either side for getting there and back',
      pending: 'Too far ahead for a forecast yet. It opens around {date}, {rel}.',
      past: 'This time range is over.',
      partial: 'The forecast reaches {n} of {total} hours so far.',
      inDays: 'in {n} days',
      tomorrow: 'tomorrow',
      soon: 'within hours',
      venueWhere: '{station} station, DWD',
      pointWhere: '{name}, DWD station {id}, {km} km away',
      more: 'Full forecast',
      hint: 'Point at a bar for that hour.',
      hazard: '⚠ {label}',
      calm: '{label}, no danger in suit',
      error: 'Weather unavailable right now.',
      placesLimit: 'No more new places today. Try again tomorrow.',
      noData: 'no forecast',
      placeWhere: '{name}',
      models: 'Forecast: {models}',
      crystal: 'Crystal ball',
      typically: 'Typically {label}',
      of10: 'of 10',
      typicalHigh: 'Usual high',
      typicalLow: 'Usual low',
      ecmwfTemp: 'Temperature',
      ecmwfRain: 'Rain',
      warmer: 'Warmer',
      cooler: 'Colder',
      wetter: 'Wetter',
      drier: 'Drier',
      usual: 'As usual',
      noLean: 'no lean',
      leanBoth: 'ECMWF leans {t} and {r} than usual.',
      leanOne: 'ECMWF leans {x} than usual.',
      leanNone: 'ECMWF sees nothing out of the ordinary.',
      leanClimate: 'Too far even for ECMWF: what these days are usually like.',
      crystalNote: 'An early look, still uncertain: {years} at this place, nudged by ECMWF’s {by}.',
      byEc46: 'extended range',
      bySeas5: 'seasonal forecast',
      byClimate: 'outlooks where they reach',
      warmerT: 'warmer',
      coolerT: 'colder',
      wetterT: 'wetter',
      drierT: 'drier',
      preparing: 'Looking into the crystal ball for this place. Ready in a few minutes.',
      opens: 'Hourly forecast from about {date}.',
      crystalCredit: 'Past years: ERA5. Outlook: ECMWF',
      weekOf: '{from} to {to}',
      outside: 'The crystal ball, what these days are usually like, is only for places in Europe.',
    },
    de: {
      eyebrow: 'Fursuiting-Index',
      liveTitle: '{place}, nächste 24 Stunden',
      rangeTitle: '{span}',
      now: 'Jetzt',
      high: 'Max',
      low: 'Min',
      rain: 'Regen',
      index: 'Index',
      measured: 'Gemessen {time}',
      forecastNow: 'Vorhersage für {time}',
      average: 'Schnitt über das Event, niedrigster {min} um {time}',
      best: 'Am besten zum Suiten: {spans}',
      noGood: 'Keine guten Suiting-Stunden in diesem Zeitraum.',
      travel: '±{n} h davor und danach für An- und Abreise',
      pending: 'Noch zu weit hin für eine Vorhersage. Sie startet etwa am {date}, {rel}.',
      past: 'Dieser Zeitraum ist vorbei.',
      partial: 'Die Vorhersage reicht bisher für {n} von {total} Stunden.',
      inDays: 'in {n} Tagen',
      tomorrow: 'morgen',
      soon: 'in wenigen Stunden',
      venueWhere: 'Station {station}, DWD',
      pointWhere: '{name}, DWD-Station {id}, {km} km entfernt',
      more: 'Ganze Vorhersage',
      hint: 'Zeig auf einen Balken für die Stunde.',
      hazard: '⚠ {label}',
      calm: '{label}, im Suit keine Gefahr',
      error: 'Wetter gerade nicht verfügbar.',
      placesLimit: 'Heute keine weiteren Orte mehr. Morgen wieder.',
      noData: 'keine Vorhersage',
      placeWhere: '{name}',
      models: 'Vorhersage: {models}',
      crystal: 'Kristallkugel',
      typically: 'Meist {label}',
      of10: 'von 10',
      typicalHigh: 'Üblich max',
      typicalLow: 'Üblich min',
      ecmwfTemp: 'Temperatur',
      ecmwfRain: 'Regen',
      warmer: 'Wärmer',
      cooler: 'Kälter',
      wetter: 'Nasser',
      drier: 'Trockener',
      usual: 'Wie üblich',
      noLean: 'keine Tendenz',
      leanBoth: 'ECMWF tendiert zu {t} und {r} als üblich.',
      leanOne: 'ECMWF tendiert zu {x} als üblich.',
      leanNone: 'ECMWF sieht nichts Ungewöhnliches.',
      leanClimate: 'Selbst für ECMWF zu weit: so sind diese Tage hier meistens.',
      crystalNote: 'Ein früher Blick, noch unsicher: {years} an diesem Ort, von ECMWFs {by} etwas verschoben.',
      byEc46: 'Erweiterter Vorhersage',
      bySeas5: 'Jahreszeitenvorhersage',
      byClimate: 'Ausblicken, wo sie reichen',
      warmerT: 'wärmer',
      coolerT: 'kälter',
      wetterT: 'nasser',
      drierT: 'trockener',
      preparing: 'Die Kristallkugel für diesen Ort wird befragt. In ein paar Minuten fertig.',
      opens: 'Stündliche Vorhersage ab etwa {date}.',
      crystalCredit: 'Vergangene Jahre: ERA5. Ausblick: ECMWF',
      weekOf: '{from} bis {to}',
      outside: 'Die Kristallkugel, wie diese Tage hier meistens sind, gibt es nur für Orte in Europa.',
    },
  };

  function T(key, vars) {
    let text = STRINGS[LANG][key] || STRINGS.en[key] || key;
    if (vars) Object.keys(vars).forEach((k) => (text = text.replace(`{${k}}`, vars[k])));
    return text;
  }

  const $ = (id) => document.getElementById(id);
  if ($('w-of10')) $('w-of10').textContent = T('of10');
  const isNum = (v) => typeof v === 'number' && isFinite(v);

  let data = null;
  let zone = 'Europe/Berlin';
  const locale = () => (LANG === 'de' ? 'de-DE' : 'en-GB');

  /* ------------------------------------------------------------ formatting */

  function temp(celsius) {
    if (!isNum(celsius)) return '–';
    const value = UNITS === 'F' ? celsius * 1.8 + 32 : celsius;
    return `${Math.round(value)}°`;
  }

  function clock(iso) {
    return new Date(iso).toLocaleTimeString(locale(), {
      hour: CLOCK === '12' ? 'numeric' : '2-digit',
      minute: '2-digit',
      hour12: CLOCK === '12',
      timeZone: zone,
    });
  }

  function hourOnly(iso) {
    const text = new Date(iso).toLocaleTimeString(LANG === 'de' ? 'de-DE' : CLOCK === '12' ? 'en-US' : 'en-GB', {
      hour: CLOCK === '12' ? 'numeric' : '2-digit',
      hour12: CLOCK === '12',
      timeZone: zone,
    });
    return text.replace(/\s?Uhr$/, '');
  }

  function day(iso, extra) {
    return new Date(iso).toLocaleDateString(locale(), Object.assign({ timeZone: zone }, extra));
  }

  /** Hour of day and calendar day in the venue's zone, whatever the reader's. */
  function local(iso) {
    const parts = {};
    new Intl.DateTimeFormat('en-GB', {
      timeZone: zone,
      hour: '2-digit',
      hourCycle: 'h23',
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    })
      .formatToParts(new Date(iso))
      .forEach((part) => (parts[part.type] = part.value));
    return { hour: Number(parts.hour) % 24, date: `${parts.year}-${parts.month}-${parts.day}` };
  }

  /** "Sat 20 Aug, 14:00–18:00", or across days "Thu 19 Aug – Mon 23 Aug". */
  function spanText(start, end) {
    const endShown = new Date(new Date(end).getTime() - 1).toISOString();
    const a = local(start);
    const b = local(endShown);
    const wholeDays = a.hour === 0 && local(end).hour === 0;
    if (wholeDays) {
      const first = day(start, { weekday: 'short', day: 'numeric', month: 'short' });
      if (a.date === b.date) return first;
      return `${first} – ${day(endShown, { weekday: 'short', day: 'numeric', month: 'short' })}`;
    }
    if (a.date === b.date) {
      return `${day(start, { weekday: 'short', day: 'numeric', month: 'short' })}, ${clock(start)}–${clock(end)}`;
    }
    return `${day(start, { weekday: 'short', day: 'numeric', month: 'short' })} ${clock(start)} – ${day(end, {
      weekday: 'short',
    })} ${clock(end)}`;
  }

  /** A stretch of hours: "14:00–16:00", with weekdays once the window is
      longer than a day or the stretch crosses midnight. */
  function windowText(w) {
    const lastHour = new Date(new Date(w.end).getTime() - 1).toISOString();
    const sameDay = local(w.start).date === local(lastHour).date;
    if (sameDay && !multiDay()) return `${clock(w.start)}–${clock(w.end)}`;
    if (sameDay) return `${day(w.start, { weekday: 'short' })} ${clock(w.start)}–${clock(w.end)}`;
    return `${day(w.start, { weekday: 'short' })} ${clock(w.start)} – ${day(w.end, { weekday: 'short' })} ${clock(w.end)}`;
  }

  const multiDay = () =>
    Boolean(data && data.window && new Date(data.window.to) - new Date(data.window.from) > 30 * HOUR_MS);

  /** A moment, with its weekday when the window spans days. */
  const when = (iso) => (multiDay() ? `${day(iso, { weekday: 'short' })} ${clock(iso)}` : clock(iso));

  /* --------------------------------------------------------------- drawing */

  function setText(id, value) {
    const el = $(id);
    if (el) el.textContent = value || '';
  }

  function renderHeadline() {
    const ranged = data.window.ranged;
    const head = ranged ? data.summary : data.now;
    const valueEl = $('w-value');
    const card = $('w-score');

    // The place is not repeated up here: the footer names the station.
    setText('w-eyebrow', T('eyebrow'));
    setText(
      'w-name',
      TITLE || (ranged ? T('rangeTitle', { span: spanText(data.window.start, data.window.end) }) : T('liveTitle', { place: data.place }))
    );

    if (head) {
      const score = ranged ? head.score_avg : head.score;
      const color = head.color || EFW.scoreColor(score);
      card.style.setProperty('--fsi', color);
      card.style.setProperty('--fsi-ink', EFW.contrastText(color));
      valueEl.textContent = score.toFixed(1);
      card.classList.remove('is-empty');
      setText('w-band', head.band);
      setText('w-dial-band', head.band);
      setText('w-advice', head.advice);
    } else {
      card.style.removeProperty('--fsi');
      valueEl.textContent = '–';
      card.classList.add('is-empty');
      setText('w-band', '');
      setText('w-dial-band', '');
      setText('w-advice', '');
    }

    let source = '';
    if (!ranged && data.now) {
      source = T(data.now.source === 'observed' ? 'measured' : 'forecastNow', { time: clock(data.now.time) });
    } else if (ranged && data.summary) {
      source = T('average', { min: data.summary.score_min.toFixed(1), time: when(data.summary.score_min_at) });
      if (data.window.margin_hours) source += `. ${T('travel', { n: data.window.margin_hours })}`;
    }
    setText('w-source', source);
  }

  /* ------------------------------------------------ the crystal ball

     A range the forecast does not reach yet, in Europe: the week's index
     as past years at the place give it, tilted by ECMWF (the tile), what
     ECMWF leans to (the sentence and two values), the usual high and low,
     and a row per week when there are several. */

  const crystalOn = () => Boolean(data && data.crystal && data.crystal.available && (data.crystal.weeks || []).length);

  function bandFor(score) {
    const list = (data.bands || []).slice().sort((a, b) => b.min - a.min);
    return list.find((b) => score >= b.min) || list[list.length - 1] || null;
  }

  const mean = (values) => {
    const list = values.filter(isNum);
    return list.length ? list.reduce((a, b) => a + b, 0) / list.length : null;
  };

  /** The lean most weeks share, the nearest week's when they split. */
  function lean(weeks, key) {
    const counts = {};
    for (const w of weeks) if (w[key]) counts[w[key]] = (counts[w[key]] || 0) + 1;
    const keys = Object.keys(counts);
    if (!keys.length) return null;
    keys.sort((a, b) => counts[b] - counts[a]);
    return counts[keys[0]] > weeks.length / 2 ? keys[0] : weeks[0][key];
  }

  function delta(k) {
    if (!isNum(k)) return '';
    const v = UNITS === 'F' ? k * 1.8 : k;
    const r = Math.round(v * 10) / 10;
    return `${r > 0 ? '+' : r < 0 ? '−' : '±'}${Math.abs(r).toFixed(1)}°`;
  }

  function shortDate(iso) {
    return new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { day: 'numeric', month: 'short' });
  }

  function renderCrystal() {
    const c = data.crystal;
    const weeks = c.weeks;
    const card = $('w-score');
    setText('w-eyebrow', T('crystal'));
    setText('w-name', TITLE || T('rangeTitle', { span: spanText(data.window.start, data.window.end) }));

    const score = mean(weeks.map((w) => w.outlook.score));
    const band = isNum(score) ? bandFor(score) : null;
    if (isNum(score) && band) {
      card.style.setProperty('--fsi', band.color);
      card.style.setProperty('--fsi-ink', EFW.contrastText(band.color));
      $('w-value').textContent = score.toFixed(1);
      card.classList.remove('is-empty');
      setText('w-band', T('typically', { label: band.label }));
      setText('w-dial-band', T('typically', { label: band.label }));
    } else {
      card.classList.add('is-empty');
      $('w-value').textContent = '–';
    }

    const t = lean(weeks, 'temperature');
    const r = lean(weeks, 'rain');
    const climateOnly = weeks.every((w) => w.basis === 'climate');
    const word = { warmer: T('warmerT'), cooler: T('coolerT'), wetter: T('wetterT'), drier: T('drierT') };
    let advice;
    if (climateOnly) advice = T('leanClimate');
    else if (word[t] && word[r]) advice = T('leanBoth', { t: word[t], r: word[r] });
    else if (word[t] || word[r]) advice = T('leanOne', { x: word[t] || word[r] });
    else advice = T('leanNone');
    setText('w-advice', advice);

    const bases = weeks.map((w) => w.basis || '');
    const by = bases.some((b) => b.indexOf('ec46') === 0) ? T('byEc46') : bases.indexOf('seas5') !== -1 ? T('bySeas5') : T('byClimate');
    const years = c.years && c.years.length === 2 ? `${c.years[0]}–${c.years[1]}` : '';
    setText('w-source', T('crystalNote', { years, by }));

    // Usual high and low, then what ECMWF leans to.
    const host = $('w-stats');
    host.innerHTML = '';
    const hi = mean(weeks.map((w) => w.typical.high_c));
    const lo = mean(weeks.map((w) => w.typical.low_c));
    const k = mean(weeks.map((w) => w.anomaly_k));
    const tWord = climateOnly ? T('noLean') : t === 'warmer' ? T('warmer') : t === 'cooler' ? T('cooler') : T('usual');
    const rWord = climateOnly || !r ? T('noLean') : r === 'wetter' ? T('wetter') : r === 'drier' ? T('drier') : T('usual');
    // No coloured dots by the temperatures (2026-12-21): their lime, amber
    // and magenta, and the orange of "warmer", were the index's colours
    // (theme.css, colour roles). The rain keeps its blue.
    host.append(
      stat(T('typicalHigh'), temp(hi), null, 'hi'),
      stat(T('typicalLow'), temp(lo), null, 'lo'),
      stat(T('ecmwfTemp'), `${tWord}${t === 'warmer' || t === 'cooler' ? ` ${delta(k)}` : ''}`, null, `lean lean-${t || 'none'}`),
      stat(T('ecmwfRain'), rWord, r === 'wetter' ? EFW.rainColor(80) : null, `lean lean-${r || 'none'}`)
    );

    // A row per week when there are several.
    const box = $('w-weeks');
    box.innerHTML = '';
    box.hidden = weeks.length < 2;
    for (const w of weeks) {
      const row = document.createElement('div');
      row.className = 'w-week';
      const when = document.createElement('span');
      when.className = 'w-week-when';
      when.textContent = w.from === w.to ? shortDate(w.from) : T('weekOf', { from: shortDate(w.from), to: shortDate(w.to) });
      const tile = document.createElement('span');
      tile.className = 'w-week-tile';
      const wb = isNum(w.outlook.score) ? bandFor(w.outlook.score) : null;
      if (wb) {
        tile.style.setProperty('--c', wb.color);
        tile.style.setProperty('--c-ink', EFW.contrastText(wb.color));
        tile.textContent = w.outlook.score.toFixed(1);
        tile.title = T('typically', { label: wb.label });
      } else tile.textContent = '–';
      const temps = document.createElement('span');
      temps.className = 'w-week-temps';
      temps.textContent = `${temp(w.outlook.low_c)} / ${temp(w.outlook.high_c)}`;
      const leans = document.createElement('span');
      leans.className = 'w-week-lean';
      const arrow = { warmer: '▲', cooler: '▼' }[w.temperature] || '';
      const drop = (w.rain && word[w.rain]) || '';
      leans.textContent = `${arrow}${arrow && drop ? ' ' : ''}${drop}`;
      leans.title = [w.temperature && word[w.temperature], w.rain && word[w.rain]].filter(Boolean).join(', ');
      row.append(when, tile, temps, leans);
      box.append(row);
    }
  }

  function renderMascot() {
    const box = $('w-mascot');
    const mascot = data.site && data.site.mascot;
    const on = MASCOT && !(mascot && mascot.enabled === false);
    box.hidden = !on;
    if (!on) return;
    const images = (mascot && mascot.images) || {};
    const mood = data.mood || (crystalOn() ? data.crystal.weeks[0].outlook.band_key : null);
    const url = (mood && images[mood]) || '/mascot/placeholder.svg';
    // Nobody drew this band: no dashed stand-in, the corner stays empty.
    if (/(^|\/)placeholder\.svg$/.test(url)) { box.hidden = true; return; }
    const img = $('w-mascot-img');
    if (img.getAttribute('src') !== url) img.src = url;
  }

  function stat(label, value, dot, kind) {
    const li = document.createElement('li');
    if (kind) li.className = kind;
    const k = document.createElement('span');
    k.className = 'k';
    k.textContent = label;
    const v = document.createElement('span');
    v.className = 'v';
    if (dot) {
      const i = document.createElement('i');
      i.style.setProperty('--dot', dot);
      v.append(i);
    }
    v.append(document.createTextNode(value));
    li.append(k, v);
    return li;
  }

  function renderStats() {
    const host = $('w-stats');
    host.innerHTML = '';
    const now = data.now;
    const sum = data.summary;
    const nowTemp = now ? now.temperature_c : null;
    const hi = sum ? sum.temperature_max_c : null;
    const lo = sum ? sum.temperature_min_c : null;
    const rain = sum ? sum.precipitation_probability_max : null;
    const rainText = isNum(rain) ? `${Math.round(rain)} %` : '–';
    const rainDot = isNum(rain) ? EFW.rainColor(Math.max(rain, 20)) : null;
    host.append(
      stat(T('now'), temp(nowTemp), null, 'now'),
      stat(T('high'), temp(hi), null, 'hi'),
      stat(T('low'), temp(lo), null, 'lo'),
      stat(T('rain'), rainText, rainDot, 'rain')
    );
  }

  function renderBars() {
    const hours = data.hours || [];
    const range = data.window.ranged && data.window.margin_hours ? { start: data.window.start, end: data.window.end } : null;
    EFW.renderPill($('w-pill-fsi'), hours, {
      markNow: true,
      range,
      label: T('index'),
    });
    EFW.renderPill($('w-pill-rain'), hours, {
      markNow: true,
      range,
      // Clear at 0 %, so the track under it is plain rather than hatched;
      // an hour the forecast does not reach is tinted instead.
      color: (h) =>
        isNum(h.precipitation_probability)
          ? EFW.rainColor(h.precipitation_probability)
          : 'rgba(143, 118, 244, 0.22)',
      label: T('rain'),
    });
    setText('w-label-fsi', T('index'));
    setText('w-label-rain', T('rain'));
    renderAxis(hours);
  }

  /** Hour marks under the bars, as many as fit; day names across several days. */
  function renderAxis(hours) {
    const axis = $('w-axis');
    axis.innerHTML = '';
    const n = hours.length;
    if (!n) return;
    const width = axis.clientWidth || 300;
    const room = Math.max(2, Math.floor(width / 46));

    const marks = [];
    if (n > 36) {
      // Several days: the start of each day, named.
      hours.forEach((h, i) => {
        if (local(h.time).hour === 0) marks.push({ i, text: day(h.time, { weekday: 'short' }), day: true });
      });
      if (marks.length > room) {
        const every = Math.ceil(marks.length / room);
        for (let k = marks.length - 1; k >= 0; k -= 1) if (k % every) marks.splice(k, 1);
      }
    } else {
      const steps = [1, 2, 3, 4, 6, 12];
      let step = steps[steps.length - 1];
      for (const s of steps) {
        if (n / s <= room) {
          step = s;
          break;
        }
      }
      hours.forEach((h, i) => {
        const at = local(h.time);
        if (at.hour % step === 0) marks.push({ i, text: at.hour === 0 ? day(h.time, { weekday: 'short' }) : hourOnly(h.time), day: at.hour === 0 });
      });
    }
    for (const mark of marks) {
      const span = document.createElement('span');
      const pct = (mark.i / n) * 100;
      span.style.left = `${pct}%`;
      span.textContent = mark.text;
      if (mark.day) span.classList.add('day');
      if (pct < 4) span.classList.add('first');
      if (pct > 94) span.classList.add('last');
      axis.append(span);
    }
  }

  /** The line under the bars: the best stretch, or what is in the way. */
  function defaultReadout() {
    const out = $('w-readout');
    out.innerHTML = '';
    if (data.window.ranged && data.summary) {
      const good = data.summary.good_windows || [];
      out.textContent = good.length ? T('best', { spans: good.map(windowText).join(', ') }) : T('noGood');
      return;
    }
    // Nothing to point at when the forecast does not reach the window yet.
    out.textContent = (data.hours || []).some((h) => isNum(h.score)) ? T('hint') : '';
  }

  function showHour(index) {
    const hours = data.hours || [];
    const h = hours[index];
    const out = $('w-readout');
    for (const id of ['w-pill-fsi', 'w-pill-rain']) {
      const pill = $(id);
      let cursor = pill.querySelector('.w-cursor');
      if (!cursor) {
        cursor = document.createElement('span');
        cursor.className = 'w-cursor';
        pill.append(cursor);
      }
      cursor.style.left = `${((index + 0.5) / hours.length) * 100}%`;
    }
    out.innerHTML = '';
    const when = document.createElement('b');
    when.textContent = `${day(h.time, { weekday: 'short' })} ${clock(h.time)}`;
    out.append(when, document.createTextNode('  '));
    if (!isNum(h.score)) {
      out.append(document.createTextNode(T('noData')));
      return;
    }
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.style.setProperty('--c', h.color || EFW.scoreColor(h.score));
    chip.style.setProperty('--c-ink', EFW.contrastText(h.color || EFW.scoreColor(h.score)));
    chip.textContent = h.score.toFixed(1);
    const rain = isNum(h.precipitation_probability) ? `  ${Math.round(h.precipitation_probability)} %` : '';
    out.append(chip, document.createTextNode(` ${h.band || ''}  `));
    if (h.weather && h.weather.icon) out.append(EFW.paintSky(document.createElement('span'), EFW.daySky(h), '', EFW.isDark(h)), ' ');
    out.append(`${temp(h.temperature_c)}${rain}`);
    if (rain) out.append(EFW.drop());
  }

  function clearHour() {
    for (const cursor of document.querySelectorAll('.w-cursor')) cursor.remove();
    if (data) defaultReadout();
  }

  let focused = -1;
  function wireScrubbing() {
    const bars = $('w-bars');
    bars.tabIndex = 0;
    const indexAt = (event) => {
      const rect = $('w-pill-fsi').getBoundingClientRect();
      const n = (data && data.hours.length) || 0;
      if (!n || !rect.width) return -1;
      const x = Math.max(0, Math.min(rect.width - 0.01, event.clientX - rect.left));
      return Math.floor((x / rect.width) * n);
    };
    const move = (event) => {
      if (!data) return;
      const i = indexAt(event);
      if (i >= 0) {
        focused = i;
        showHour(i);
      }
    };
    bars.addEventListener('pointermove', move);
    bars.addEventListener('pointerdown', move);
    bars.addEventListener('pointerleave', () => {
      focused = -1;
      clearHour();
    });
    bars.addEventListener('keydown', (event) => {
      if (!data || !data.hours.length) return;
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      event.preventDefault();
      const n = data.hours.length;
      focused = focused < 0 ? 0 : (focused + (event.key === 'ArrowRight' ? 1 : -1) + n) % n;
      showHour(focused);
    });
    bars.addEventListener('blur', () => {
      focused = -1;
      clearHour();
    });
  }

  /* What stands in the way, under the bars: the state of the forecast as a
     note, each warning as its own line (or chip, by data-ab-w-warn). */
  function renderMessage() {
    const box = $('w-message');
    box.innerHTML = '';
    const add = (text, kind) => {
      const item = document.createElement('span');
      item.className = `w-msg ${kind}`;
      item.textContent = text;
      box.append(item);
    };
    if (data.status === 'pending' && data.crystal && data.crystal.preparing) {
      add(T('preparing'), 'is-note is-crystal');
    }
    if (data.status === 'pending' && data.crystal && data.crystal.outside) {
      add(T('outside'), 'is-note');
    }
    if (data.status === 'pending' && data.available_from && crystalOn()) {
      add(T('opens', { date: day(data.available_from, { day: 'numeric', month: 'long' }) }), 'is-note');
    } else if (data.status === 'pending' && data.available_from) {
      const days = Math.round((new Date(data.available_from).getTime() - Date.now()) / (24 * HOUR_MS));
      const rel = days > 1 ? T('inDays', { n: days }) : days === 1 ? T('tomorrow') : T('soon');
      add(T('pending', { date: day(data.available_from, { day: 'numeric', month: 'long' }), rel }), 'is-note');
    } else if (data.status === 'past') {
      add(T('past'), 'is-note');
    } else if (data.status === 'partial' && data.summary) {
      add(T('partial', { n: data.summary.hours_covered, total: data.summary.hours_total }), 'is-note');
    }
    for (const warning of data.warnings || []) {
      if (warning.advance) continue;
      const hazard = warning.hazard !== false && warning.kind !== 'fog';
      add(T(hazard ? 'hazard' : 'calm', { label: warning.label }), hazard ? 'is-hazard' : 'is-calm');
    }
    // The con's own weather volunteers, after DWD and with their name.
    for (const item of data.furcaster_warnings || []) {
      const msg = document.createElement('span');
      msg.className = 'w-msg is-furcaster';
      msg.append(FW_WARN.line(item, { lang: LANG, zone, plain: true }));
      box.append(msg);
    }
    box.hidden = !box.childNodes.length;
  }

  function renderFoot() {
    // Where, and what it is made of: the models of the chain (2026-11-29;
    // it used to name one DWD station), or for the crystal ball its sources.
    let where;
    if (crystalOn()) {
      where = `${data.place}. ${T('crystalCredit')}`;
    } else {
      const models = (data.models || []).slice(0, 3).join(', ');
      where = models ? `${data.place}. ${T('models', { models })}` : T('placeWhere', { name: data.place });
    }
    setText('w-where', where);
    const site = (data.site && data.site.public_url) || location.origin;
    const more = $('w-more');
    more.href = site;
    more.textContent = T('more');
    $('w-brand').href = site;
  }

  function render() {
    zone = data.timezone || zone;
    const crystal = crystalOn();
    root.dataset.mode = crystal ? 'crystal' : 'forecast';
    // Nothing to draw yet: no empty bars while the crystal ball is fetched.
    const waiting = Boolean(data.crystal && data.crystal.preparing);
    $('w-bars').hidden = crystal || waiting;
    if (crystal) {
      renderCrystal();
    } else {
      $('w-weeks').hidden = true;
      renderHeadline();
      renderStats();
      renderBars();
    }
    renderMascot();
    renderMessage();
    renderFoot();
    if (crystal) $('w-readout').textContent = '';
    else if (focused >= 0 && focused < data.hours.length) showHour(focused);
    else defaultReadout();
    $('widget').setAttribute('aria-busy', 'false');
    reportHeight();
  }

  function fail(detail) {
    $('widget').setAttribute('aria-busy', 'false');
    setText('w-value', '–');
    setText('w-band', '');
    setText('w-advice', '');
    setText('w-dial-band', '');
    $('w-bars').hidden = true;
    $('w-stats').hidden = true;
    const box = $('w-message');
    box.innerHTML = '';
    const note = document.createElement('span');
    note.className = 'w-msg is-note';
    note.textContent = detail || T('error');
    box.append(note);
    box.hidden = false;
    $('w-mascot').hidden = true;
    reportHeight();
  }

  /* The page around the frame cannot see in here, so the widget says how tall
     it is; a few lines on the host page (see /widget) size the frame
     to fit. Harmless when nobody listens. */
  let lastHeight = 0;
  function reportHeight() {
    const height = Math.ceil(document.documentElement.getBoundingClientRect().height);
    if (!height || height === lastHeight || window.parent === window) return;
    lastHeight = height;
    try {
      window.parent.postMessage({ type: 'efweather:height', height, id: FRAME_ID || null }, '*');
    } catch (error) {
      /* a host that refuses messages loses nothing but auto-height */
    }
  }

  /* ------------------------------------------------------------------ data */

  function query() {
    const out = new URLSearchParams();
    for (const key of ['event', 'lat', 'lon', 'start', 'end', 'margin']) {
      const value = params.get(key);
      if (value) out.set(key, value);
    }
    out.set('lang', LANG);
    return out.toString();
  }

  let soonTimer = null;
  async function load() {
    try {
      const response = await fetch(`/api/embed?${query()}`);
      let body = null;
      try {
        body = await response.json();
      } catch (error) {
        body = null;
      }
      if (!response.ok) {
        // Keep the last good picture through a passing hiccup; only a widget
        // that never had one explains itself.
        // The place limit has its own line, in the widget's own words.
        if (!data) fail(body && body.limit === 'places' ? T('placesLimit') : body && body.detail ? body.detail : T('error'));
        return;
      }
      data = body;
      if (data.bands) EFW.setBands(data.bands);
      $('w-stats').hidden = false;
      render();
      // A new place's crystal ball takes a minute or two: ask again soon.
      clearTimeout(soonTimer);
      if (data.crystal && data.crystal.preparing) soonTimer = setTimeout(load, 30 * 1000);
    } catch (error) {
      if (!data) fail(T('error'));
    }
  }

  let resizeTimer = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (data) render();
      else reportHeight();
    }, 150);
  });
  if (window.ResizeObserver) new ResizeObserver(reportHeight).observe($('widget'));

  setText('w-more', T('more'));
  wireScrubbing();
  load();
  setInterval(() => {
    if (!document.hidden) load();
  }, REFRESH_MS);
})();
