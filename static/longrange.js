/* The long-range card (app/longrange): what can be said about an event's
   days before the hourly forecast reaches them.

   Three tiers, by how far away the event's first day is:

     long_range          up to 14 days: the days past the hourly forecast
     crystal_ball        15-30 days: an early look, still uncertain, and said so
     super_crystal_ball  beyond a month: hardly more than climate

   Never a row per day: nothing on the scale of a day's weather can be told
   this far ahead, so the days are taken a week at a time. Each week is a
   spread: the share of comparable past days, tilted by ECMWF's outlook, in
   each band of the index, beside what is usual. Under it, when ECMWF
   reaches the event, the big picture: weather regimes and the NAO, and
   buttons out to ECMWF's own charts (links only, never shown here).

   Used on the event page (render), and on the front page for the featured
   con (featured) and the list rows (pill).

   Its strings live here until they move into i18n.js: L() asks i18n.js
   first, so moving them needs no change in this file. English only for now;
   German falls back to it (the German pass is a later step). */

window.FW_LONGRANGE = (function () {
  const STRINGS = {
    en: {
      'lr.title.long_range': 'Long-range outlook',
      'lr.title.crystal_ball': 'Crystal ball',
      'lr.title.super_crystal_ball': 'Climate',
      'lr.climateGate': 'It opens once the forecast reaches the first day of the event. An estimate: each new run reaches a little further. Until then, the climate below.',
      'lr.climateNote': 'This far ahead, the best guide is what these days are usually like here.',
      'lr.climateHead': 'How these days are changing',
      'lr.climateMore': 'See the climate',
      'lr.howOften': 'How often, in past years',
      'lr.sum.head': 'In short',
      'lr.sum.score': 'A typical day scores {score} ({label}).',
      'lr.sum.temps': 'It usually gets up to {hi} by day and down to {lo} at night.',
      'lr.sum.rain': 'Expect rain on about {n} of the {days} days.',
      'lr.sum.rainOne': 'It is a one-day event, and {p}% of days like it had rain.',
      'lr.sum.rainFew': 'Most likely none of the {days} days is rainy: rain fell on {p}% of days like these.',
      'lr.sum.lean': 'ECMWF’s outlook leans {lean} than usual.',
      'lr.sum.and': '{a} and {b}',
      'lr.sum.warmer': 'warmer',
      'lr.sum.cooler': 'cooler',
      'lr.sum.wetter': 'wetter',
      'lr.sum.drier': 'drier',
      'lr.sum.noLean': 'ECMWF’s outlook sees nothing unusual.',
      'lr.sum.then': 'In {from} to {to} these days were {d} cooler and scored {score}.',
      'lr.sum.thenSame': 'In {from} to {to} these days scored {score}.',
      'lr.hiLo': 'Usual high by day and low at night',
      'lr.rainDays': 'Rain on {n} of {days} days',
      'lr.ranges': 'What to expect of a day',
      'lr.rangeHigh': 'High by day',
      'lr.rangeLow': 'Low at night',
      'lr.rangeRain': 'Rainy days',
      'lr.rangeNote': 'Eight days in ten were between these.',
      'lr.fromTo': '{a} to {b}',
      'lr.then.title': 'Then, now and by 2050',
      'lr.fact.high': 'High by day',
      'lr.fact.low': 'Low at night',
      'lr.fact.wet': 'Rainy days',
      'lr.fact.hot': 'Days of 30 °C or more',
      'lr.fact.muggy': 'Muggy days',
      'lr.fact.frost': 'Frosty nights',
      'lr.map.high': 'H',
      'lr.map.low': 'L',
      'lr.map.colder': 'colder than usual',
      'lr.map.warmer': 'warmer than usual',
      'lr.map.none': 'no clear pattern: {p}%',
      'lr.rg.intro': 'The weather over the Atlantic likes to settle into one of four patterns for days. Which one it is decides who gets the rain. This is how likely each is during the event, and what it usually brings.',
      'lr.rg.nao_plus': 'Strong westerlies: one Atlantic low after another for the north, calm in the south.',
      'lr.rg.nao_minus': 'Weak westerlies: cold air gets in from the north and east, the lows take the southern way.',
      'lr.rg.blocking': 'A big high over northern Europe stands in the westerlies’ way. The weather hardly changes for days.',
      'lr.rg.atlantic_ridge': 'A high over the Atlantic sends the lows round its north side, and cool air comes down behind them.',
      'lr.eff.warmer': '{d} warmer',
      'lr.eff.colder': '{d} colder',
      'lr.eff.tempSame': 'usual temperatures',
      'lr.eff.muchWetter': 'much wetter',
      'lr.eff.wetter': 'wetter',
      'lr.eff.rainSame': 'usual rain',
      'lr.eff.drier': 'drier',
      'lr.eff.muchDrier': 'much drier',
      'lr.rg.method': 'The maps are the real average weather on the days of each pattern in {from} to {to} (NCEP/NCAR reanalysis), for this half of the year.',
      'lr.qg.title': 'Watch one happen',
      'lr.qg.block': 'Blocking high',
      'lr.qg.westerly': 'Westerlies',
      'lr.qg.day': 'Day {n}',
      'lr.qg.aria': 'A small weather model in motion: highs, lows and isobars over Europe',
      'lr.qg.failed': 'The model did not load',
      'lr.qg.note': 'A small demo model running on your device: a blocking high holds the lows up for about four days, then the westerlies break through.',
      'lr.era.then': 'Back then',
      'lr.era.now': 'Today',
      'lr.era.soon': 'By 2050',
      'lr.intro': 'Beyond the hourly forecast. What past years at this place say about these days, nudged by ECMWF’s outlook.',
      'lr.warn.crystal_ball': '{event} is more than two weeks away: an early look, still uncertain this far ahead.',
      'lr.warn.super_crystal_ball': '{event} is more than a month away: mostly what this time of year is usually like here, nudged a little by ECMWF’s outlooks.',
      'lr.but.crystal_ball': 'A look into the crystal ball:',
      'lr.but.super_crystal_ball': 'A look into a very foggy crystal ball:',
      'lr.opens': 'Forecast opens {date}',
      'lr.preparing': 'Still being prepared. Check back in a few minutes.',
      'lr.likely': 'Likely {label}',
      'lr.typically': 'Typically {label}',
      'lr.usually': 'Average year: {label}',
      'lr.better': 'Better than usual',
      'lr.worse': 'Worse than usual',
      'lr.warmer': 'Warmer than usual',
      'lr.cooler': 'Cooler than usual',
      'lr.tempNormal': 'Usual temperatures',
      'lr.wetter': 'Wetter than usual',
      'lr.drier': 'Drier than usual',
      'lr.rainNormal': 'Usual rain',
      'lr.max': 'Max around {t}',
      'lr.wetDays': 'Rain on {p}% of days',
      'lr.span': '{from} to {to}',
      'lr.basedOn': 'Based on',
      'lr.src.ec46': 'ECMWF extended range',
      'lr.src.seas5': 'ECMWF seasonal outlook',
      'lr.src.climate': 'Past years only',
      'lr.src.week': 'week of {date}',
      'lr.src.noReach': 'no outlook reaches this far yet',
      'lr.lowConfidence': 'low confidence',
      'lr.charts': 'ECMWF’s own charts',
      'lr.chartsNote': 'Opens charts.ecmwf.int in a new tab.',
      'lr.chart.temperature': 'Temperature',
      'lr.chart.pressure': 'Pressure',
      'lr.chart.rain': 'Rain',
      'lr.chart.regimes': 'Weather regimes',
      'lr.chart.teleconnections': 'NAO and friends',
      'lr.bigPicture': 'The big picture',
      'lr.regimes': 'Weather regimes over the North Atlantic and Europe',
      'lr.regimesRun': 'ECMWF run of {date}',
      'lr.regime.nao_plus': 'NAO+',
      'lr.regime.nao_minus': 'NAO−',
      'lr.regime.blocking': 'Blocking',
      'lr.regime.atlantic_ridge': 'Atlantic ridge',
      'lr.regime.none': 'No clear regime',
      'lr.regimeLead.nao_plus': 'Mostly a strong westerly flow: mild, wet and windy in the north-west.',
      'lr.regimeLead.nao_minus': 'Mostly weak westerlies: colder and drier in the north, wetter in the south.',
      'lr.regimeLead.blocking': 'Mostly a blocking high over Scandinavia: settled; cold in winter, hot in summer.',
      'lr.regimeLead.atlantic_ridge': 'Mostly a ridge over the Atlantic: north-westerly flow, cool and often dry in western and central Europe.',
      'lr.regimeSplit': 'No regime stands out yet: the members disagree.',
      'lr.nao': 'North Atlantic Oscillation',
      'lr.nao.positive': 'Positive',
      'lr.nao.negative': 'Negative',
      'lr.nao.neutral': 'Neutral',
      'lr.naoNeg': '{p}% of members negative',
      'lr.naoPos': '{p}% positive',
      'lr.naoSeasonal': 'Seasonal outlook, ensemble mean',
      'lr.naoRange': 'Most members',
      'lr.naoExplain': 'The NAO is the see-saw of air pressure between the Azores high and the Icelandic low. Positive: strong westerlies, mild, wet and windy in north-western Europe. Negative: weak westerlies, so cold and dry air from the north and east gets in more easily, and the storms take a southern track.',
      'lr.naoWiki': 'NAO on Wikipedia',
      'lr.how': 'How this is made',
      'lr.method': 'Each bar pools the days around these dates in {from} to {to} (ERA5 reanalysis), scored with your suit, shifted by ECMWF’s temperature anomaly and weighted by its odds of a wetter week. A shift in the odds, never a day’s weather.',
      'lr.methodClimate': 'Each bar pools the days around these dates in {from} to {to} (ERA5 reanalysis), scored with your suit. ECMWF’s outlook joins in 30 days ahead.',
      'lr.naoMethod': 'The NAO here is a station index: the pressure at the Azores minus Iceland, against 1991 to 2020.',
      'lr.previewAsk': 'Curious what it is like there right now?',
      'lr.previewShow': 'Show today’s weather as a preview',
      'lr.previewBack.crystal_ball': 'Back to the crystal ball',
      'lr.previewBack.super_crystal_ball': 'Back to the crystal ball',
      'lr.previewBack.long_range': 'Back to the outlook',
      'lr.open': 'Open the crystal ball',
      'lr.feat.crystal_ball': 'An early look into the crystal ball, still uncertain this far ahead:',
      'lr.feat.super_crystal_ball': 'A look into a very foggy crystal ball, mostly climate this far ahead:',
      'lr.pill': 'Crystal ball',
      'lr.opensShort': 'Forecast opens {date}',
      'lr.featShort': 'An early look. Still uncertain this far ahead.',
      'lr.today': 'Today’s weather',
      'lr.featTypical': 'TYPICAL FSI',
      'lr.featHigh': 'typical high',
      'lr.featWeek': 'The con’s week in past years',
      'lr.more': 'Sources and ECMWF’s charts',
      'lr.naoWhat': 'What is the NAO?',
      'lr.f.asPast': 'As in past years',
      'lr.f.nearUsual': 'Near usual',
      'lr.f.warmer.likely': 'Likely warmer than usual',
      'lr.f.warmer.lean': 'Leaning warmer than usual',
      'lr.f.cooler.likely': 'Likely cooler than usual',
      'lr.f.cooler.lean': 'Leaning cooler than usual',
      'lr.f.wetter.likely': 'Likely wetter than usual',
      'lr.f.wetter.lean': 'Leaning wetter than usual',
      'lr.f.drier.likely': 'Likely drier than usual',
      'lr.f.drier.lean': 'Leaning drier than usual',
      'lr.f.pressLow': 'Typically lower than usual',
      'lr.f.pressHigh': 'Typically higher than usual',
      'lr.f.wxUnsettled': 'More unsettled than usual',
      'lr.f.wxSettled': 'More settled than usual',
      'lr.f.wxUsual': 'The usual mix',
      'lr.weather': 'Weather',
      'lr.wetShare': '{p}% of days wet',
      'lr.weekOne': 'Event week',
      'lr.weekN': 'Week {n}',
      'lr.weeksWhy': 'An early look, a week at a time. Still uncertain this far ahead.',
      'lr.weatherOutlook': 'Weather outlook',
      'lr.f.roughNote': 'An early look at the week, still uncertain',
      'lr.opensIn': 'Hourly forecast opens in {t}',
      'lr.opensShortIn': 'Opens in {t}',
      'lr.opensSoon': 'Hourly forecast opens any moment now',
      'lr.opensShortSoon': 'Opens any moment',
      'lr.untilHourly': 'until the hourly forecast',
      'lr.bareTime': '{t}',
      'lr.gateTitle': 'The hourly forecast is not open yet',
      'lr.gateText': 'It opens once the forecast reaches the first day of the event. An estimate: each new run reaches a little further. Until then, the crystal ball below.',
      'lr.u.d': '{n} days',
      'lr.u.d1': '1 day',
      'lr.u.h': '{n} h',
      'lr.u.m': '{n} min',
      'lr.u.s': '{n} s',
      'lr.f.noOutlook': 'No outlook yet',
      'lr.f.high': 'highs around {t}',
      'lr.f.wetDays': 'rain on {p}% of days',
      'lr.countdown': 'Hourly forecast starts in {n} days',
      'lr.countdownOne': 'Hourly forecast starts tomorrow',
      'lr.countdownBig': 'days until the hourly forecast',
      'lr.legend': 'Crystal ball',
      'lr.legendOutlook': 'Rough weekly outlook (2 to 4 weeks ahead)',
      'lr.detail': 'Week by week',
      'lr.disclaimer': 'An early look. Still uncertain this far ahead.',
      'lr.slotsNote': 'Point at a day or a tile for more.',
      'lr.fsiTypical': 'FSI typical',
      'lr.fsi': 'FSI',
      'lr.about': '≈{n}',
      'lr.fold.more': 'More detail',
      'lr.fold.moreHint': 'how often each score came up in past years',
      'lr.fold.moreHintFull': 'how often each score came up, a usual day, week by week',
      'lr.fold.moreHintClimate': 'how these days are changing',
      'lr.fold.moreHintClimateFull': 'how these days are changing, a usual day',
      'lr.fold.thenHint': 'in numbers, and the year here at a glance',
      'lr.fold.bigHint': 'the weather patterns over the Atlantic',
      'lr.fold.bigHintFull': 'the weather patterns over the Atlantic, and the NAO',
      'lr.fold.howHint': 'where the numbers come from, and when the hourly forecast opens',
      'lr.opensWhy': 'The hourly forecast opens once it reaches the first day of the event. The date is an estimate: each new run reaches a little further.',
      'lr.temp': 'Temperature',
      'lr.rain': 'Precipitation',
      'lr.pressure': 'Pressure',
      'lr.during': 'During the event',
      'lr.index': 'Index',
      'lr.rainRow': 'Rain',
      'lr.tipTitle': 'Still uncertain.',
      'lr.tipText': 'The hourly forecast starts in {n} days.',
      'lr.status': 'Crystal ball',
      'lr.typicalYears': 'typical, {from} to {to}',
    },
  };

  const WIKI = {
    en: 'https://en.wikipedia.org/wiki/North_Atlantic_oscillation',
    de: 'https://de.wikipedia.org/wiki/Nordatlantische_Oszillation',
  };
  const CHARTS = 'https://charts.ecmwf.int/products/';
  const CHART_SETS = {
    ec46: [
      ['temperature', 'extended-anomaly-2t'],
      ['pressure', 'extended-anomaly-mslp'],
      ['rain', 'extended-anomaly-tp'],
      ['regimes', 'extended-regime-probabilities'],
    ],
    seas5: [
      ['temperature', 'seasonal_system5_standard_2mtm'],
      ['pressure', 'seasonal_system5_standard_mslp'],
      ['rain', 'seasonal_system5_standard_rain'],
      ['teleconnections', 'seasonal_system5_climagrams_teleconnection'],
    ],
  };

  /* Small line icons, drawn in the text colour. */
  const ICONS = {
    thermo: '<path d="M14 14.8V5a2 2 0 1 0-4 0v9.8a4 4 0 1 0 4 0z"/>',
    drop: '<path d="M12 3.5s6 6.4 6 10.8a6 6 0 0 1-12 0c0-4.4 6-10.8 6-10.8z"/>',
    up: '<path d="M12 19V6M6.5 11.5 12 6l5.5 5.5"/>',
    down: '<path d="M12 5v13M6.5 12.5 12 18l5.5-5.5"/>',
    max: '<path d="M4 17l5-6 4 3 7-8M15 6h5v5"/>',
    cal: '<rect x="4" y="5.5" width="16" height="14" rx="2"/><path d="M4 10h16M9 3.5v4M15 3.5v4"/>',
    arrow: '<path d="M5 12h14M13.5 6.5 19 12l-5.5 5.5"/>',
    ext: '<path d="M14 5h5v5M19 5l-8 8M18 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4"/>',
    book: '<path d="M5 4.5h9a3 3 0 0 1 3 3V20H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h9"/>',
  };

  function L(key, vars) {
    const shared = EFW_I18N.T(key, vars);
    if (shared !== key) return shared;
    const table = STRINGS[EFW_I18N.getLang()] || STRINGS.en;
    let value = table[key];
    if (value === undefined) value = STRINGS.en[key];
    if (value === undefined) return key;
    if (vars) for (const k of Object.keys(vars)) value = value.replace(`{${k}}`, vars[k]);
    return value;
  }

  function el(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined && content !== null) node.textContent = content;
    return node;
  }

  function icon(name) {
    const span = el('span', 'lr-icon');
    span.setAttribute('aria-hidden', 'true');
    span.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[name] || ''}</svg>`;
    return span;
  }

  /** A pill: an icon (optional) and its words. tone tints it. */
  function chip(text, opts) {
    opts = opts || {};
    const node = el('span', `lr-chip${opts.className ? ` ${opts.className}` : ''}`);
    if (opts.tone) node.dataset.tone = opts.tone;
    if (opts.icon) node.append(icon(opts.icon));
    node.append(el('span', null, text));
    return node;
  }

  function outLink(text, href, iconName) {
    const a = el('a', 'press is-small lr-out');
    a.href = href;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.append(el('span', null, text), icon(iconName || 'ext'));
    return a;
  }

  const fmt = (iso, opts) => EFW_I18N.dayStart(iso).toLocaleDateString(EFW_I18N.locale(), opts);
  const shortDate = (iso) => fmt(iso, { weekday: 'short', day: 'numeric', month: 'short' });
  const dayMonth = (iso) => fmt(iso, { day: 'numeric', month: 'short' });

  function roleLabel(day) {
    if (!day) return '';
    if (day.role === 'arrival') return EFW_I18N.T('role.arrival');
    if (day.role === 'departure') return EFW_I18N.T('role.departure');
    if (day.role === 'day' && day.number) return EFW_I18N.T('role.day', { n: day.number });
    return '';
  }

  function isCrystal(tier) {
    return tier === 'crystal_ball' || tier === 'super_crystal_ball';
  }

  /** More than 30 days ahead there is only climate, no outlook (the user's
      rule, 2026-12-04): orange, and nothing nudged by a model. */
  function isClimate(event) {
    return Boolean(event && event.long_range && event.long_range.tier === 'super_crystal_ball');
  }

  /** What the weeks say: the outlook, or the climate alone that far ahead. */
  function typical(event, week) {
    return (isClimate(event) && week.climate) || week.outlook || {};
  }

  function shows(lr) {
    return Boolean(lr && (lr.available || lr.preparing));
  }

  /** Whether an event's page (and its front-page entry) should open on the
      crystal ball: its real dates are far, and it is either locked or a
      sample standing in today's weather. */
  function crystalFirst(event) {
    const lr = event && event.long_range;
    return shows(lr) && isCrystal(lr.tier) && (event.status === 'locked' || Boolean(event.preview));
  }

  let BANDS = [];
  function setBands(bands) {
    if (bands && bands.length) BANDS = bands;
  }

  const ink = (color) => (window.EFW && EFW.contrastText ? EFW.contrastText(color) : '#111');

  /* A crystal ball, drawn here so it needs no file. The super one is
     foggier and has a spark or two. */
  let ballCount = 0;
  function ball(tier) {
    ballCount += 1;
    const id = `lrg-${ballCount}`;
    const extra = tier === 'super_crystal_ball'
      ? '<path class="lr-mist is-2" d="M15 22c5 4 10-3 16 0s11 4 18-1"/>'
        + '<path class="lr-spark" d="M47 6l1.2 3 3 1.2-3 1.2L47 14.4l-1.2-3-3-1.2 3-1.2z"/>'
        + '<path class="lr-spark is-2" d="M10 40l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>'
      : '';
    return '<svg class="lr-ball" viewBox="0 0 64 64" aria-hidden="true">'
      + `<defs><radialGradient id="${id}" cx="36%" cy="30%" r="75%">`
      + '<stop offset="0" stop-color="#f5f0ff"/><stop offset=".38" stop-color="#a78bfa"/>'
      + '<stop offset=".8" stop-color="#4c1d95"/><stop offset="1" stop-color="#1e1b4b"/></radialGradient></defs>'
      + `<circle class="lr-orb" cx="32" cy="28" r="22" fill="url(#${id})"/>`
      + '<path class="lr-mist" d="M13 32c6-5 12 3 19-1s12-4 19 1"/>'
      + extra
      + '<ellipse cx="24" cy="18" rx="6" ry="3.3" fill="#fff" opacity=".55" transform="rotate(-32 24 18)"/>'
      + '<path d="M19 49h26l-3.5-5.5h-19z" fill="#7c3aed"/>'
      + '<rect x="14" y="49" width="36" height="6.5" rx="3.2" fill="#5b21b6"/>'
      + '</svg>';
  }

  /** The band shares as one stacked bar, best band first. */
  function bandBar(shares, bands) {
    const bar = el('span', 'lr-bar');
    const parts = [];
    for (const band of bands) {
      const share = shares[band.key] || 0;
      if (share <= 0) continue;
      const seg = el('span', 'lr-seg');
      seg.style.flexGrow = String(share);
      seg.style.background = band.color;
      bar.append(seg);
      parts.push(`${band.label} ${Math.round(share * 100)}%`);
    }
    bar.title = parts.join(', ');
    bar.setAttribute('role', 'img');
    bar.setAttribute('aria-label', bar.title);
    return bar;
  }

  /** Two dates with an arrow between, or one. */
  function dateSpan(from, to) {
    const span = el('span', 'lr-dates');
    span.append(el('b', 'lr-date', shortDate(from)));
    if (to && to !== from) span.append(icon('arrow'), el('b', 'lr-date', shortDate(to)));
    return span;
  }

  /** The verdict and what is behind it, as pills. */
  function verdictRow(week, crystal) {
    const out = week.outlook || {};
    const usual = week.climate || {};
    const row = el('div', 'lr-verdicts');
    const main = el('span', 'lr-verdict', L(crystal ? 'lr.typically' : 'lr.likely', { label: out.label || '' }));
    if (out.color) {
      main.style.setProperty('--band', out.color);
      main.style.setProperty('--band-ink', ink(out.color));
    }
    row.append(main);
    if (usual.band_key && usual.band_key !== out.band_key) main.title = L('lr.usually', { label: usual.label });
    if (typeof week.shift === 'number' && week.basis !== 'climate') {
      if (week.shift >= 0.3) row.append(chip(L('lr.better'), { icon: 'up', tone: 'good' }));
      else if (week.shift <= -0.3) row.append(chip(L('lr.worse'), { icon: 'down', tone: 'bad' }));
    }
    return row;
  }

  function factChips(week) {
    const out = week.outlook || {};
    const tend = week.tendency || {};
    const row = el('div', 'lr-chips');
    if (tend.temperature) {
      const key = { warmer: 'lr.warmer', cooler: 'lr.cooler' }[tend.temperature] || 'lr.tempNormal';
      row.append(chip(L(key), { icon: 'thermo', tone: { warmer: 'warm', cooler: 'cool' }[tend.temperature] }));
    }
    if (tend.rain) {
      const key = { wetter: 'lr.wetter', drier: 'lr.drier' }[tend.rain] || 'lr.rainNormal';
      row.append(chip(L(key), { icon: 'drop', tone: { wetter: 'wet', drier: 'dry' }[tend.rain] }));
    }
    if (typeof out.temp_max === 'number') row.append(chip(L('lr.max', { t: EFW_I18N.temp(typeof out.high === 'number' ? out.high : out.temp_max, 0) }), { icon: 'max' }));
    if (typeof out.p_wet_day === 'number') row.title = L('lr.wetDays', { p: Math.round(out.p_wet_day * 100) });
    return row;
  }

  function weekRow(week, bands, crystal) {
    const row = el('div', `lr-week is-${week.basis}`);
    const days = week.days || [];
    const when = el('div', 'lr-when');
    when.append(dateSpan(week.from, week.to));
    const a = roleLabel(days[0]);
    const b = roleLabel(days[days.length - 1]);
    if (a) when.append(el('small', null, a === b || days.length < 2 ? a : L('lr.span', { from: a, to: b })));
    row.append(when);
    const what = el('div', 'lr-what');
    const line = verdictRow(week, crystal);
    for (const node of Array.prototype.slice.call(factChips(week).childNodes)) line.append(node);
    what.append(bandBar((week.outlook || {}).bands || {}, bands), line);
    row.append(what);
    return row;
  }

  /** Which forecast the weeks lean on, as source pills. */
  function sources(weeks) {
    const box = el('div', 'lr-sources');
    box.append(el('span', 'lr-label', L('lr.basedOn')));
    const seen = {};
    const add = (key, name, detail, low) => {
      if (seen[key]) return;
      seen[key] = true;
      const pill = el('span', 'lr-source');
      pill.append(el('b', null, name));
      if (detail) pill.append(el('span', null, detail));
      if (low) pill.append(el('em', null, L('lr.lowConfidence')));
      box.append(pill);
    };
    for (const week of weeks) {
      const far = (week.bases || []).indexOf('ec46_far') !== -1;
      for (const start of week.ec46_weeks || []) {
        add(`ec46:${start}`, L('lr.src.ec46'), L('lr.src.week', { date: fmt(start, { day: 'numeric', month: 'short' }) }), far);
      }
      for (const month of week.seas5_months || []) {
        add(`seas5:${month}`, L('lr.src.seas5'), fmt(`${month}-15`, { month: 'long', year: 'numeric' }), true);
      }
      if (!(week.ec46_weeks || []).length && !(week.seas5_months || []).length) {
        add('climate', L('lr.src.climate'), L('lr.src.noReach'), false);
      }
    }
    return box;
  }

  /** Buttons out to ECMWF's charts for the outlooks these weeks use. */
  function chartLinks(weeks) {
    const sets = [];
    for (const week of weeks) {
      if ((week.ec46_weeks || []).length && sets.indexOf('ec46') === -1) sets.push('ec46');
      if ((week.seas5_months || []).length && sets.indexOf('seas5') === -1) sets.push('seas5');
    }
    if (!sets.length) return null;
    const box = el('div', 'lr-charts');
    box.append(el('span', 'lr-label', L('lr.charts')));
    const row = el('div', 'lr-buttons');
    for (const set of sets) {
      for (const pair of CHART_SETS[set]) {
        const link = outLink(L(`lr.chart.${pair[0]}`), CHARTS + pair[1]);
        if (sets.length > 1) link.prepend(el('small', null, set === 'ec46' ? 'EC46' : 'SEAS5'));
        row.append(link);
      }
    }
    box.append(row, el('small', 'lr-note', L('lr.chartsNote')));
    return box;
  }

  /** The weather regimes as small maps (static/regimes.js, 2026-12-04). */
  function regimesBlock(regimes, event, easy) {
    const block = el('div', 'lr-regimes');
    const head = el('div', 'lr-block-head');
    head.append(el('b', null, L('lr.regimes')));
    if (regimes.base_time) head.title = L('lr.regimesRun', { date: fmt(regimes.base_time.slice(0, 10), { day: 'numeric', month: 'short' }) });
    block.append(head, el('p', 'lr-explain', L('lr.rg.intro')));
    block.append(el('p', 'lr-lead', regimes.clear ? L(`lr.regimeLead.${regimes.leading}`) : L('lr.regimeSplit')));
    if (window.FW_REGIMES) {
      const maps = el('div', 'rg');
      block.append(maps);
      FW_REGIMES.maps(maps, regimes, event);
      if (!easy) {
        block.append(el('p', 'lr-note', L('lr.rg.method', { from: 1991, to: 2020 })));
        const motion = el('div', 'rg-motion-box');
        block.append(el('b', 'rg-motion-head', L('lr.qg.title')), motion);
        FW_REGIMES.motion(motion);
      }
    }
    return block;
  }

  /** Far ahead there is only climate, so the detail is the climate's. Since
      2026-12-21 it lives in the summary's closed folds (slots: "Then, now
      and by 2050", "How this is made"), so the card under it stays empty
      and hidden. */
  function climateDetail(host) {
    host.innerHTML = '';
    host.classList.remove('is-crystal_ball', 'is-long_range', 'is-super_crystal_ball', 'is-climate');
    return false;
  }

  /** The same days then, now and by 2050, as a table. */
  function eraTable(table, event, suit) {
    erasOf(event, suit).then((periods) => {
      const shown = periods.filter((p) => p.facts);
      if (shown.length < 2) {
        table.remove();
        return;
      }
      const share = (v) => `${Math.round(v * 100)}%`;
      const rows = [
        ['high', (f) => EFW_I18N.temp(f.tmax_mean, 0)], ['low', (f) => EFW_I18N.temp(f.tmin_mean, 0)],
        ['wet', (f) => share(f.wet_days)], ['hot', (f) => share(f.hot_days)],
        ['muggy', (f) => share(f.muggy_days)], ['frost', (f) => share(f.frost_days)],
      ];
      const t = el('table');
      const top = el('tr');
      top.append(el('td'));
      for (const p of shown) {
        const cell = el('th', null, L(`lr.era.${p.key}`));
        cell.append(el('small', null, `${p.years[0]}–${p.years[1]}`));
        top.append(cell);
      }
      t.append(top);
      for (const [key, value] of rows) {
        // A row of nothing but zeros says nothing (frost in August).
        if (['hot', 'muggy', 'frost'].indexOf(key) !== -1 && shown.every((p) => value(p.facts) === '0%')) continue;
        const row = el('tr');
        row.append(el('th', null, L(`lr.fact.${key}`)));
        for (const p of shown) row.append(el('td', null, value(p.facts)));
        t.append(row);
      }
      table.append(t);
    });
  }

  /** The NAO as a gauge from -2 to +2: where the members' mean sits, and
      the range of most members; a few words on what it is, and a link. */
  function naoBlock(nao) {
    const block = el('div', 'lr-nao');
    const value = (nao.index > 0 ? '+' : nao.index < 0 ? '−' : '') + Math.abs(nao.index).toFixed(1);
    const head = el('div', 'lr-block-head');
    head.append(el('b', null, L('lr.nao')));
    head.append(chip(`${L(`lr.nao.${nao.phase}`)} ${value}`, { className: `is-nao is-${nao.phase}` }));
    block.append(head);

    const pos = (v) => `${((Math.max(-2, Math.min(2, v)) + 2) / 4) * 100}%`;
    const gauge = el('div', 'lr-gauge');
    gauge.setAttribute('role', 'img');
    gauge.setAttribute('aria-label', `${L('lr.nao')}: ${value}`);
    gauge.append(el('span', 'lr-gauge-track'), el('span', 'lr-gauge-zero'));
    if (typeof nao.p10 === 'number' && typeof nao.p90 === 'number') {
      const range = el('span', 'lr-gauge-range');
      range.style.left = pos(nao.p10);
      range.style.right = `calc(100% - ${pos(nao.p90)})`;
      range.title = L('lr.naoRange');
      gauge.append(range);
    }
    const mark = el('span', 'lr-gauge-mark');
    mark.style.left = pos(nao.index);
    gauge.append(mark);
    const ends = el('div', 'lr-gauge-ends');
    ends.append(el('span', null, `${L('lr.nao.negative')} −2`), el('span', null, '0'), el('span', null, `+2 ${L('lr.nao.positive')}`));
    block.append(gauge, ends);

    if (nao.basis === 'ec46') {
      gauge.title = `${L('lr.naoNeg', { p: Math.round((nao.p_negative || 0) * 100) })}, ${L('lr.naoPos', { p: Math.round((nao.p_positive || 0) * 100) })}`;
    }
    const what = el('details', 'lr-fold');
    what.append(el('summary', null, L('lr.naoWhat')), el('p', 'lr-explain', L('lr.naoExplain')));
    const row = el('div', 'lr-buttons');
    row.append(outLink(L('lr.naoWiki'), WIKI[EFW_I18N.getLang()] || WIKI.en));
    what.append(row);
    block.append(what);
    return block;
  }

  function opensChip(event) {
    if (!event.opens_at) return null;
    const date = new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' }));
    return chip(L('lr.opens', { date }), { icon: 'cal', className: 'lr-opens' });
  }

  /** Draw ``lr`` (an event's long_range) into ``host``.

      opts.event      the event, for the crystal ball's warning
      opts.onPreview  if given, a button that shows today's weather as a
                      preview instead (a sample whose real dates are far)

      Returns whether there was anything to show. */
  function render(host, lr, bands, opts) {
    opts = opts || {};
    setBands(bands);
    host.innerHTML = '';
    host.classList.remove('is-crystal_ball', 'is-super_crystal_ball', 'is-long_range', 'is-climate');
    if (!shows(lr)) return false;
    const tier = lr.tier || 'long_range';
    const crystal = isCrystal(tier);
    host.classList.add(`is-${tier}`);
    const event = opts.event || {};

    const head = el('div', 'lr-head');
    if (opts.detail) {
      // The detail under the summary (the weeks, the sources, the big
      // picture) moved into the summary's closed folds on 2026-12-21 (slots),
      // so this card stays empty and hidden.
      host.classList.remove(`is-${tier}`);
      return false;
    }
    if (crystal && !opts.detail) head.insertAdjacentHTML('afterbegin', ball(tier));
    const titles = el('div', 'lr-titles');
    // Under the summary card (slots) this is the detail: the weeks, the
    // sources, the big picture (2026-11-24).
    titles.append(el('h2', null, crystal && opts.detail ? L('lr.detail') : L(`lr.title.${tier}`)));
    if (crystal && event.opens_at && !opts.detail) {
      const date = new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' }));
      titles.append(el('small', 'lr-opens-text', L('lr.opens', { date })));
    }
    head.append(titles);
    host.append(head);

    if (crystal && !opts.detail) host.append(el('p', 'lr-warn', L(`lr.warn.${tier}`, { event: event.short_name || event.name || '' })));
    // Under the summary (slots) the uncertainty is said once, in its note;
    // the detail below it does not say it again (2026-12-13).

    if (!lr.available) {
      host.append(el('p', 'lr-intro', L('lr.preparing')));
    } else {
      const weeks = lr.weeks || [];
      if (!(crystal && opts.detail)) host.append(el('p', crystal ? 'lr-but' : 'lr-intro', L(crystal ? `lr.but.${tier}` : 'lr.intro')));
      const list = el('div', 'lr-weeks');
      for (const week of weeks) list.append(weekRow(week, bands || BANDS, crystal));
      host.append(list);
      const more = el('div', 'lr-more');
      more.append(sources(weeks));
      const charts = chartLinks(weeks);
      if (charts) more.append(charts);
      host.append(more);

      const context = lr.context || {};
      if (context.regimes || context.nao) {
        const big = el('div', 'lr-big');
        big.append(el('h3', null, L('lr.bigPicture')));
        if (context.regimes) big.append(regimesBlock(context.regimes, event, false));
        if (context.nao) big.append(naoBlock(context.nao));
        host.append(big);
      }

      const climate = lr.climate || {};
      const onlyClimate = weeks.every((w) => w.basis === 'climate');
      const how = el('details', 'lr-how');
      how.append(el('summary', null, L('lr.how')));
      if (climate.years) {
        how.append(el('p', null, L(onlyClimate ? 'lr.methodClimate' : 'lr.method', { from: climate.years[0], to: climate.years[1] })));
      }
      if (context.nao) how.append(el('p', null, L('lr.naoMethod')));
      const credits = (lr.credits || []).slice();
      if (context.regimes) credits.push('Weather regimes: ECMWF, CC BY 4.0');
      if (credits.length) {
        const list2 = el('ul', 'lr-credits');
        for (const credit of credits) list2.append(el('li', null, credit));
        how.append(list2);
      }
      host.append(how);
    }

    if (opts.onPreview) host.append(previewRow(opts.onPreview));
    return true;
  }

  function previewRow(onPreview) {
    const row = el('div', 'lr-preview');
    row.append(el('span', null, L('lr.previewAsk')));
    const button = el('button', 'press', L('lr.previewShow'));
    button.type = 'button';
    button.addEventListener('click', onPreview);
    row.append(button);
    return row;
  }

  /** The front page's featured con, crystal ball first, laid out like the
      forecast beside it (2026-11-21): a score tile with the typical FSI, the
      orb where the sky would be with the typical high, the side saying what
      this is, and the con's week as one wide bar where the hours would be.
      Only the violet orb and the tile's edge tell it apart. */
  function featured(event, bands, opts) {
    opts = opts || {};
    setBands(bands);
    const lr = event.long_range || {};
    const tier = lr.tier || 'crystal_ball';
    const week = (lr.weeks || [])[0];
    const out = (week && week.outlook) || {};
    const frag = document.createDocumentFragment();

    const row = el('div', `feat-now lr-feat is-${tier}`);
    const tile = el('div', 'feat-score lr-feat-score');
    if (week && out.color) {
      tile.style.setProperty('--c', out.color);
      tile.style.setProperty('--c-ink', ink(out.color));
    }
    tile.append(
      el('small', null, L('lr.featTypical')),
      el('b', null, week && typeof out.median === 'number' ? out.median.toFixed(1) : '…'),
      el('span', null, week ? out.label || '' : '')
    );
    const sky = el('div', 'feat-sky');
    const orb = el('span', 'feat-icon lr-feat-orb');
    orb.append(el('span', 'lr-orb-mini'));
    sky.append(
      orb,
      el('span', 'feat-temp', week && typeof out.temp_max === 'number' ? EFW_I18N.temp(out.temp_max, 0) : '…'),
      el('span', 'feat-cond', L('lr.featHigh'))
    );
    row.append(tile, sky);

    const side = el('div', 'feat-side');
    side.append(el('p', 'feat-caption lr-feat-caption', L(`lr.title.${tier}`)));
    side.append(el('p', 'lr-feat-text', L('lr.featShort')));
    if (week) {
      const tend = week.tendency || {};
      const chips = el('div', 'lr-chips');
      if (tend.temperature && tend.temperature !== 'normal') {
        chips.append(chip(L(tend.temperature === 'warmer' ? 'lr.warmer' : 'lr.cooler'), { icon: 'thermo', tone: tend.temperature === 'warmer' ? 'warm' : 'cool' }));
      }
      if (tend.rain && tend.rain !== 'normal') {
        chips.append(chip(L(tend.rain === 'wetter' ? 'lr.wetter' : 'lr.drier'), { icon: 'drop', tone: tend.rain === 'wetter' ? 'wet' : 'dry' }));
      }
      if (chips.childNodes.length) side.append(chips);
    }
    if (opts.onPreview) {
      const button = el('button', 'press is-small', L('lr.today'));
      button.type = 'button';
      button.addEventListener('click', opts.onPreview);
      side.append(button);
    }
    row.append(side);
    frag.append(row);

    const days = el('div', 'feat-days lr-feat-days');
    let label = L('lr.featWeek');
    if (event.opens_at) {
      const date = new Date(event.opens_at).toLocaleDateString(EFW_I18N.locale(), EFW_I18N.zoned({ day: 'numeric', month: 'short', year: 'numeric' }));
      label = `${label}. ${L('lr.opensShort', { date })}`;
    }
    days.append(el('p', 'feat-label', label));
    if (week) {
      const shares = out.bands || {};
      const bar = bandBar(shares, bands || BANDS);
      bar.classList.add('lr-feat-bar');
      // The bigger shares carry their number, like the hours carry a colour.
      Array.prototype.forEach.call(bar.children, (seg, i) => {
        const band = (bands || BANDS).filter((b) => (shares[b.key] || 0) > 0)[i];
        const share = band ? shares[band.key] : 0;
        if (share >= 0.12) {
          seg.textContent = `${Math.round(share * 100)}%`;
          seg.style.color = ink(band.color);
        }
      });
      days.append(bar);
    } else {
      days.append(el('p', 'lr-intro', L('lr.preparing')));
    }
    frag.append(days);
    return frag;
  }

  /* ---------- Round 8 (2026-11-23): the crystal ball in the forecast's slots ----------
     The front page shows the same things in the same places for a forecast
     and for the crystal ball: the FSI tile, three facts (Temperature,
     Precipitation, Pressure), a status line, the con's days. model() turns
     the week into those, in plain weather words that say how sure they are:
     "likely" from a 70 % chance on, "leaning" below. */
  const LIKELY_P = 0.7;

  function leaning(p, lowSide) {
    if (typeof p !== 'number') return 'lean';
    const sure = lowSide ? 1 - p : p;
    return sure >= LIKELY_P ? 'likely' : 'lean';
  }

  function tempFact(week) {
    const out = week.outlook || {};
    const tend = week.tendency || {};
    const an = week.anomaly || {};
    let value;
    if (!tend.temperature) value = L('lr.f.asPast');
    else if (tend.temperature === 'warmer') value = L(`lr.f.warmer.${leaning(an.p_warmer)}`);
    else if (tend.temperature === 'cooler') value = L(`lr.f.cooler.${leaning(an.p_warmer, true)}`);
    else value = L('lr.f.nearUsual');
    const note = typeof out.temp_max === 'number' ? L('lr.f.high', { t: EFW_I18N.temp(out.temp_max, 0) }) : '';
    return { key: 'temp', value, note, tone: tend.temperature === 'warmer' ? 'warm' : tend.temperature === 'cooler' ? 'cool' : '' };
  }

  function rainFact(week) {
    const out = week.outlook || {};
    const tend = week.tendency || {};
    const an = week.anomaly || {};
    let value;
    if (!tend.rain) value = L('lr.f.asPast');
    else if (tend.rain === 'wetter') value = L(`lr.f.wetter.${leaning(an.p_wetter)}`);
    else if (tend.rain === 'drier') value = L(`lr.f.drier.${leaning(an.p_wetter, true)}`);
    else value = L('lr.f.nearUsual');
    const note = typeof out.p_wet_day === 'number' ? L('lr.f.wetDays', { p: Math.round(out.p_wet_day * 100) }) : '';
    return { key: 'rain', value, note, tone: tend.rain === 'wetter' ? 'wet' : tend.rain === 'drier' ? 'dry' : '' };
  }

  /* Pressure: the outlook's mean sea-level anomaly. Two hPa either way is a
     signal for a week's mean this far out; below that it is noise. */
  function pressureFact(week, context) {
    const an = week.anomaly || {};
    const hpa = an.pressure_hpa;
    let value = L('lr.f.noOutlook');
    let tone = '';
    if (typeof hpa === 'number') {
      if (hpa <= -2) { value = L('lr.f.pressLow'); tone = 'low'; }
      else if (hpa >= 2) { value = L('lr.f.pressHigh'); tone = 'high'; }
      else value = L('lr.f.nearUsual');
    }
    const bits = [];
    if (typeof hpa === 'number') bits.push(`${hpa > 0 ? '+' : hpa < 0 ? '−' : '±'}${Math.abs(hpa).toFixed(1)} hPa`);
    const nao = context && context.nao;
    if (nao && typeof nao.index === 'number') bits.push(`NAO ${nao.index > 0 ? '+' : nao.index < 0 ? '−' : ''}${Math.abs(nao.index).toFixed(1)}`);
    return { key: 'pressure', value, note: bits.join(', '), tone };
  }

  /* Round 11 (2026-11-28): the forecast's first slot is the kind of
     weather; the crystal ball's is the pressure anomaly read the same way.
     Lower than usual: more lows passing, unsettled. Higher: settled. */
  function weatherFact(week, context) {
    const p = pressureFact(week, context);
    let value = p.value;
    if (p.tone === 'low') value = L('lr.f.wxUnsettled');
    else if (p.tone === 'high') value = L('lr.f.wxSettled');
    else if (typeof (week.anomaly || {}).pressure_hpa === 'number') value = L('lr.f.wxUsual');
    return { key: 'weather', value, note: p.note, tone: p.tone ? `wx-${p.tone}` : '' };
  }

  /** What the front page needs to draw a con's crystal ball in the forecast's
      layout: the typical FSI, the facts, the band shares, the days. */
  function model(event) {
    const lr = (event && event.long_range) || {};
    const first = (lr.weeks || [])[0];
    if (!first) return { ready: false, preparing: Boolean(lr.preparing) };
    const climate = isClimate(event);
    const out = typical(event, first);
    const week = climate ? { outlook: out, days: first.days } : first;
    return {
      ready: true,
      climate,
      score: typeof out.median === 'number' ? out.median : null,
      label: out.label || '',
      color: out.color || null,
      bandKey: out.band_key || null,
      shares: out.bands || {},
      wetDay: typeof out.p_wet_day === 'number' ? out.p_wet_day : null,
      days: week.days || [],
      years: (lr.climate && lr.climate.years) || null,
      facts: climate
        ? [tempFact(week), rainFact(week)]
        : [weatherFact(week, lr.context), tempFact(week), rainFact(week), pressureFact(week, lr.context)],
      tempMax: typeof out.temp_max === 'number' ? out.temp_max : null,
      // The whole day's, night included; the scored hours' where there are none.
      high: typeof out.high === 'number' ? out.high : out.temp_max,
      low: typeof out.low === 'number' ? out.low : out.temp_min,
      highRange: out.high_range || null,
      lowRange: out.low_range || null,
      conDays: Math.max(1, (lr.weeks || []).reduce((n, w) => n + (w.days || []).filter((d) => d.role === 'day').length, 0)),
      tendency: climate ? {} : first.tendency || {},
    };
  }

  /* ---------- The weather and the panel beside the score (2026-12-04) ----------
     The same three things as a forecast's "now": a picture, the temperature,
     the rain with its drop; here for what these days are usually like. */
  function skyOf(m, event, suit) {
    if (m.climate && event) {
      const first = skyOf(m);
      erasOf(event, suit).then((periods) => first.replaceWith(skyOf(climateNumbers(m, periods))));
      return first;
    }
    const box = el('div', 'fw-main-facts fw-sky is-typical');
    const picture = el('span', 'fw-sky-icon');
    if (m.climate) {
      const img = el('img', 'sky-img');
      img.src = '/icons/drawn/thermometer.svg';
      img.alt = '';
      picture.append(img);
    } else {
      picture.append(el('span', 'lr-orb-mini'));
    }
    const temp = el('b', 'fw-sky-temp');
    if (typeof m.high === 'number' && typeof m.low === 'number') {
      temp.append(document.createTextNode(`${EFW_I18N.tempShort(m.high)} `), el('span', 'fw-sky-low', EFW_I18N.tempShort(m.low)));
      temp.title = L('lr.hiLo');
    } else {
      temp.textContent = '…';
    }
    const rain = el('span', 'fw-sky-rain');
    if (typeof m.wetDay === 'number') {
      const p = Math.round(m.wetDay * 100);
      rain.append(
        document.createTextNode(m.conDays > 1 ? L('lr.rainDays', { n: wetDays(m), days: m.conDays }) : `${p}%`),
        EFW.drop()
      );
      rain.title = L('lr.f.wetDays', { p });
    }
    box.append(picture, temp, rain);
    return box;
  }

  const wetDays = (m) => Math.round(m.wetDay * m.conDays);

  /** The climate's numbers as the climate view has them, so the tile, the
      words and the table beside them agree. */
  function climateNumbers(m, periods) {
    const now = periods.find((p) => p.key === 'now' && p.facts);
    return now ? Object.assign({}, m, { high: now.facts.tmax_mean, low: now.facts.tmin_mean, wetDay: now.facts.wet_days }) : m;
  }

  /** The outlook in a few plain sentences: the temperatures, how many of
      the con's days are rainy, and which way ECMWF leans. The score is the
      tile right under it, so it is not said twice (2026-12-21: the first
      view short, the owner asked for less reading). */
  function summary(event, m, suit) {
    const box = el('div', 'lr-sum');
    const text = el('p');
    box.append(el('b', null, L('lr.sum.head')), text);
    text.textContent = sentences(m, true).join(' ');
    if (m.climate) {
      erasOf(event, suit).then((periods) => {
        text.textContent = sentences(climateNumbers(m, periods), true).join(' ');
      });
    }
    return box;
  }

  /** How the same days were back then, in a sentence (the climate's). */
  function thenLine(periods) {
    const then = periods.find((p) => p.key === 'then');
    const now = periods.find((p) => p.key === 'now');
    if (!(then && now && then.facts && now.facts)) return '';
    const d = (now.facts.tmax_mean - then.facts.tmax_mean) * (EFW_I18N.getUnit() === 'F' ? 1.8 : 1);
    return L(d >= 0.5 ? 'lr.sum.then' : 'lr.sum.thenSame', {
      from: then.years[0], to: then.years[1], d: `${d.toFixed(1)}°`, score: Number(then.stats.median).toFixed(1),
    });
  }

  function sentences(m, noScore) {
    const say = [];
    const degrees = (t) => EFW_I18N.temp(t, 0).replace(' ', '\u00a0');
    if (typeof m.score === 'number' && !noScore) say.push(L('lr.sum.score', { score: m.score.toFixed(1), label: m.label }));
    if (typeof m.high === 'number' && typeof m.low === 'number') say.push(L('lr.sum.temps', { hi: degrees(m.high), lo: degrees(m.low) }));
    if (typeof m.wetDay === 'number') {
      const p = Math.round(m.wetDay * 100);
      if (m.conDays === 1) say.push(L('lr.sum.rainOne', { p }));
      else if (!wetDays(m)) say.push(L('lr.sum.rainFew', { p, days: m.conDays }));
      else say.push(L('lr.sum.rain', { n: wetDays(m), days: m.conDays }));
    }
    const lean = [m.tendency.temperature, m.tendency.rain].filter((k) => k && k !== 'normal').map((k) => L(`lr.sum.${k}`));
    if (lean.length) say.push(L('lr.sum.lean', { lean: lean.length > 1 ? L('lr.sum.and', { a: lean[0], b: lean[1] }) : lean[0] }));
    else if (m.tendency.temperature) say.push(L('lr.sum.noLean'));
    return say;
  }

  /** How a day can turn out: the usual range of the high and the low. */
  function ranges(m) {
    if (!m.highRange || !m.lowRange) return null;
    const box = el('div', 'lr-ranges');
    const line = (name, value) => {
      const item = el('div');
      item.append(el('dt', null, name), el('dd', null, value));
      return item;
    };
    const span = (r) => L('lr.fromTo', { a: EFW_I18N.tempShort(r[0]), b: EFW_I18N.tempShort(r[1]) });
    const list = el('dl');
    list.append(line(L('lr.rangeHigh'), span(m.highRange)), line(L('lr.rangeLow'), span(m.lowRange)));
    // The climate has its rainy days in the table below.
    if (typeof m.wetDay === 'number' && !m.climate) list.append(line(L('lr.rangeRain'), `${Math.round(m.wetDay * 100)}%`));
    box.append(el('h3', null, L('lr.ranges')), list, el('p', 'lr-note', L('lr.rangeNote')));
    return box;
  }

  /** How often past years had each band: a bar each, filling the panel. */
  function bandRows(shares) {
    const list = el('ol', 'fw-odds');
    const most = Math.max(0.01, ...BANDS.map((band) => shares[band.key] || 0));
    for (const band of BANDS) {
      const share = shares[band.key] || 0;
      const row = el('li', 'fw-odd');
      const track = el('span', 'fw-odd-track');
      const fill = el('i');
      fill.style.width = `${(share / most) * 100}%`;
      fill.style.background = band.color;
      track.append(fill);
      row.append(el('b', null, band.label), track, el('span', 'fw-odd-share', `${Math.round(share * 100)}%`));
      list.append(row);
    }
    return list;
  }

  /** The same days then, now and in a warmer climate: score, bands, high. */
  function eraRows(periods, m) {
    const list = el('ol', 'fw-odds is-eras');
    for (const period of periods) {
      // Today's row is the same days as the tile beside it, so the same numbers.
      const today = period.key === 'now' && typeof m.score === 'number';
      const stats = today ? { median: m.score, label: m.label, color: m.color, bands: m.shares } : period.stats || {};
      const row = el('li', `fw-era is-${period.key}`);
      const when = el('span', 'fw-era-when');
      when.append(el('b', null, L(`lr.era.${period.key}`)), el('small', null, `${period.years[0]}–${period.years[1]}`));
      const score = el('b', 'fw-era-score', Number(stats.median).toFixed(1));
      score.title = L('lr.typically', { label: stats.label || '' });
      if (stats.color) {
        score.style.setProperty('--c', stats.color);
        score.style.setProperty('--c-ink', ink(stats.color));
      }
      const high = dig(period, 'facts', 'tmax_mean');
      const low = dig(period, 'facts', 'tmin_mean');
      const temps = el('span', 'fw-era-temp', typeof high === 'number' ? EFW_I18N.tempShort(high) : '');
      if (typeof low === 'number') temps.append(el('small', null, EFW_I18N.tempShort(low)));
      temps.title = L('lr.hiLo');
      row.append(when, score, bandBar(stats.bands || {}, BANDS), temps);
      list.append(row);
    }
    return list;
  }

  const dig = (node, a, b) => (node && node[a] ? node[a][b] : undefined);
  const eras = {}; // the climate of an event for an outfit, asked for once

  function erasOf(event, suit) {
    const key = `${event.slug}|${suit || ''}|${EFW_I18N.getLang()}`;
    if (!eras[key]) {
      const q = `event=${encodeURIComponent(event.slug)}&lang=${EFW_I18N.getLang()}${suit ? `&suit=${encodeURIComponent(suit)}` : ''}`;
      eras[key] = fetch(`/api/climate?${q}`)
        .then((response) => (response.ok ? response.json() : null))
        .then((body) => ((body && body.periods) || []).filter((p) => p.stats && typeof p.stats.median === 'number'))
        .catch(() => { delete eras[key]; return []; });
    }
    return eras[key];
  }

  /** What stands beside the score where a forecast has its days. Far ahead
      the climate, in orange; nearer, how often each band came up. */
  function panel(event, m, suit) {
    const box = el('div', `fw-panel${m.climate ? ' is-climate' : ''}`);
    const head = el('div', 'fw-panel-head');
    const title = el('p', null, L(m.climate ? 'lr.climateHead' : 'lr.howOften'));
    head.append(title);
    if (m.years) head.append(el('span', null, `${m.years[0]}–${m.years[1]}`));
    let list = bandRows(m.shares);
    box.append(head, list);
    if (m.climate) {
      title.textContent = L('lr.howOften');
      erasOf(event, suit).then((periods) => {
        if (periods.length < 2) return; // no such data here: how often stays
        const next = eraRows(periods, m);
        list.replaceWith(next);
        list = next;
        head.textContent = '';
        head.append(el('p', null, L('lr.climateHead')));
      });
    }
    return box;
  }

  /* ---------- The event page's summary (2026-11-24) ----------
     The front page's slots on the Crystal ball tab: the typical FSI, the
     three facts, the countdown, the con's days; hover cards (static/tips.js)
     say what each is and when the hourly forecast starts. */
  function dayName(iso, extra) {
    return EFW_I18N.dayStart(iso).toLocaleDateString(EFW_I18N.locale(), Object.assign({ weekday: 'short' }, extra || {}));
  }

  function daysUntil(iso) {
    return Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86400000));
  }

  /* ---------- When the hourly forecast opens (2026-11-28) ----------
     The server's estimate (events.hourly_at: when the forecast reaches the
     first own day), else the day the event's window opens. Counted down
     live in the two largest units there are: "10 days 14 h", "5 h 12 min",
     "12 min 30 s", "45 s". Every [data-until] on the page ticks each second. */
  function opensAt(event) {
    if (!event) return null;
    if (event.hourly_at) return event.hourly_at;
    // Without an estimate, only a window still to open counts.
    return event.opens_at && Date.parse(event.opens_at) > Date.now() ? event.opens_at : null;
  }

  function untilText(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const d = Math.floor(total / 86400);
    const h = Math.floor((total % 86400) / 3600);
    const m = Math.floor((total % 3600) / 60);
    const sec = total % 60;
    const U = (key, n) => L(key === 'd' && n === 1 ? 'lr.u.d1' : `lr.u.${key}`, { n });
    if (d) return h ? `${U('d', d)} ${U('h', h)}` : U('d', d);
    if (h) return m ? `${U('h', h)} ${U('m', m)}` : U('h', h);
    if (m) return `${U('m', m)} ${U('s', sec)}`;
    return U('s', sec);
  }

  function tickOne(node) {
    const ms = Date.parse(node.dataset.until) - Date.now();
    if (ms > 0) node.textContent = L(node.dataset.untilKey || 'lr.opensIn', { t: untilText(ms) });
    else node.textContent = L(node.dataset.untilSoon || 'lr.opensSoon');
  }

  let ticker = null;
  function tickAll() {
    const nodes = document.querySelectorAll('[data-until]');
    nodes.forEach(tickOne);
    if (!nodes.length) { clearInterval(ticker); ticker = null; }
  }

  /** Make a node count down to iso; key holds {t}. */
  function countTo(node, iso, key, soonKey) {
    if (!iso) return node;
    node.dataset.until = iso;
    if (key) node.dataset.untilKey = key;
    if (soonKey) node.dataset.untilSoon = soonKey;
    node.title = new Date(iso).toLocaleString(EFW_I18N.locale(), EFW_I18N.zoned({ weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }));
    tickOne(node);
    if (!ticker) ticker = setInterval(tickAll, 1000);
    return node;
  }

  /** "Hourly forecast opens in 10 days 14 h", with a clock, as a chip. */
  function opensLine(event, className) {
    const line = el('p', `fw-opens ${className || ''}`);
    line.append(el('span', 'fw-opens-clock'));
    line.append(countTo(el('span', 'fw-opens-text'), opensAt(event), 'lr.opensIn', 'lr.opensSoon'));
    return line;
  }

  /** The banner on the event page while the forecast is closed. */
  function gate(event) {
    const box = el('div', 'fw-gate');
    box.setAttribute('role', 'status');
    box.append(el('span', 'fw-opens-clock is-big'));
    const words = el('div', 'fw-gate-words');
    words.append(el('b', 'fw-gate-title', L('lr.gateTitle')));
    words.append(countTo(el('span', 'fw-gate-count'), opensAt(event), 'lr.opensIn', 'lr.opensSoon'));
    // Why it opens when it does is in "How this is made" (2026-12-21, the
    // owner: no explanation nobody asked for up front).
    box.append(words);
    return box;
  }

  function slotTip(m, event, day) {
    return () => {
      const frag = document.createDocumentFragment();
      if (day) {
        const head = el('p', 'day-tip-head');
        head.append(el('b', null, dayName(day.date, { day: 'numeric', month: 'short' })), document.createTextNode(` ${roleLabel(day)}`));
        frag.append(head);
      }
      const verdict = el('p', 'day-tip-verdict');
      if (typeof m.score === 'number') {
        const chipNode = el('span', 'day-tip-score', m.score.toFixed(1));
        if (m.color) {
          chipNode.style.setProperty('--c', m.color);
          chipNode.style.setProperty('--c-ink', ink(m.color));
        }
        verdict.append(chipNode);
      }
      verdict.append(el('b', null, L('lr.typically', { label: m.label })));
      frag.append(verdict);
      const list = el('dl', 'day-tip-list');
      const names = { weather: 'lr.weather', temp: 'lr.temp', rain: 'lr.rain', pressure: 'lr.pressure' };
      for (const fact of m.facts) {
        list.append(el('dt', null, L(names[fact.key])), el('dd', null, fact.note ? `${fact.value}, ${fact.note}` : fact.value));
      }
      frag.append(list);
      const warn = el('p', 'day-tip-warn');
      warn.append(el('b', null, L('lr.tipTitle')), document.createTextNode(` ${L('lr.tipText', { n: opensAt(event) ? daysUntil(opensAt(event)) : '?' })}`));
      frag.append(warn);
      return frag;
    };
  }

  // Redrawn when a variant is switched on the test site.
  let lastSlots = null;
  if (window.FW_AB) FW_AB.onChange(() => { if (lastSlots && !lastSlots[0].hidden) slots.apply(null, lastSlots); });

  function slots(host, event, bands, opts) {
    const options = opts || {};
    lastSlots = [host, event, bands, opts];
    setBands(bands);
    host.innerHTML = '';
    const m = model(event);
    if (!m.ready) {
      host.append(el('p', 'lr-intro', L(m.preparing ? 'lr.preparing' : 'lr.f.noOutlook')));
      return true;
    }
    const tip = (node, day) => { if (window.FW_TIPS) FW_TIPS.set(node, slotTip(m, event, day)); };

    // The forecast is not open yet: say so first, with the countdown.
    if (opensAt(event)) host.append(gate(event));
    const head = el('div', 'lr-s-head');
    if (!m.climate) head.append(el('span', 'lr-orb-mini'));
    head.append(el('h2', null, L(m.climate ? 'lr.title.super_crystal_ball' : 'lr.title.crystal_ball')));
    host.classList.toggle('is-climate', m.climate);
    if (m.climate && event.slug) {
      const more = el('a', 'press is-small is-primary is-climate', L('lr.climateMore'));
      more.href = `/climate#${event.slug}`;
      head.append(more);
    }
    host.append(head);

    const suit = window.FW_SUIT ? FW_SUIT.token(FW_SUIT.get()) : '';
    host.append(summary(event, m, suit));

    // The answer: the words above, the score and the usual day here. The
    // "around" sign says it is a typical value, not a forecast (the owner's
    // pick for the front page's board, 2026-12-21).
    const now = el('div', 'lr-s-now fw-main');
    const tile = el('div', 'lr-s-tile fw-main-score');
    if (m.color) {
      tile.style.setProperty('--c', m.color);
      tile.style.setProperty('--c-ink', ink(m.color));
    }
    tile.append(
      el('small', null, L('lr.fsi')),
      el('b', null, typeof m.score === 'number' ? L('lr.about', { n: m.score.toFixed(1) }) : '…'),
      el('span', null, m.label)
    );
    tile.title = L('lr.fsiTypical');
    tip(tile, null);
    now.append(tile);
    now.append(skyOf(m, event, suit));
    host.append(now);
    host.append(el('p', 'lr-s-note', L(m.climate ? 'lr.climateNote' : 'lr.disclaimer')));

    // Everything else waits behind a closed line for whoever wants it
    // (2026-12-21, the owner: "too much info dropping, too much unasked
    // explanation; offer it, but only to who searches for it"). Nothing is
    // drawn or fetched for a fold until it is opened.
    const lr = event.long_range || {};
    const context = lr.context || {};
    const folds = el('div', 'lr-drawers');
    folds.append(moreFold(event, m, suit, options.easy));
    if (m.climate && !options.easy && event.slug) folds.append(thenFold(event, suit));
    if (!m.climate && lr.available && (context.regimes || (context.nao && !options.easy))) {
      folds.append(bigFold(context, event, options.easy));
    }
    folds.append(howFold(event, m));
    host.append(folds);
    return true;
  }

  /** A closed line that opens onto more: its name, a few words on what is
      inside, and the inside drawn the first time it opens. */
  // Which folds the reader opened: the tab is drawn again now and then (a
  // suit, a refresh), and an open fold must not snap shut under them.
  const openDrawers = {};

  function drawer(name, hint, fill, key) {
    const box = el('details', 'lr-drawer');
    const head = el('summary');
    head.append(el('b', null, name));
    if (hint) head.append(el('span', null, hint));
    const body = el('div', 'lr-drawer-body');
    box.append(head, body);
    let filled = false;
    const show = () => {
      if (filled) return;
      filled = true;
      fill(body);
    };
    box.addEventListener('toggle', () => {
      if (key) openDrawers[key] = box.open;
      if (box.open) show();
    });
    if (key && openDrawers[key]) {
      box.open = true;
      show();
    }
    return box;
  }

  /** More detail: how often each band came up (far ahead, how these days
      are changing), and in the detailed view a usual day and the weeks. */
  function moreFold(event, m, suit, easy) {
    const hint = m.climate
      ? (easy ? 'lr.fold.moreHintClimate' : 'lr.fold.moreHintClimateFull')
      : (easy ? 'lr.fold.moreHint' : 'lr.fold.moreHintFull');
    return drawer(L('lr.fold.more'), L(hint), (body) => {
      if (m.climate) {
        const lead = el('p', 'lr-drawer-lead');
        body.append(lead);
        erasOf(event, suit).then((periods) => {
          const line = thenLine(periods);
          if (line) lead.textContent = line;
          else lead.remove();
        });
      }
      body.append(panel(event, m, suit));
      if (easy) return;
      const usual = ranges(m);
      if (usual) body.append(usual);
      const weeks = ((event.long_range || {}).weeks) || [];
      if (!m.climate && weeks.length) {
        const list = el('div', 'lr-weeks');
        for (const week of weeks) list.append(weekRow(week, BANDS, true));
        body.append(el('h3', null, L('lr.detail')), list);
      }
    }, `${event.slug}|more`);
  }

  /** Far ahead, in the detailed view: the same days then, now and by 2050,
      and the year at the con's place as a climate diagram. */
  function thenFold(event, suit) {
    return drawer(L('lr.then.title'), L('lr.fold.thenHint'), (body) => {
      const table = el('div', 'lr-eras');
      body.append(table);
      eraTable(table, event, suit);
      if (window.FW_CLIMDIAGRAM) {
        const diagram = el('div', 'lr-climdiagram');
        body.append(diagram);
        FW_CLIMDIAGRAM.draw(diagram, event.slug);
      }
    }, `${event.slug}|then`);
  }

  /** The big picture: the weather regimes as maps, and in the detailed view
      how they were made, a small model to watch and the NAO. */
  function bigFold(context, event, easy) {
    return drawer(L('lr.bigPicture'), L(easy || !context.nao ? 'lr.fold.bigHint' : 'lr.fold.bigHintFull'), (body) => {
      if (context.regimes) body.append(regimesBlock(context.regimes, event, easy));
      if (context.nao && !easy) body.append(naoBlock(context.nao));
    }, `${event.slug}|big`);
  }

  /** How this is made: when the hourly forecast opens and why, the method,
      what it is based on, ECMWF's own charts, the credits. */
  function howFold(event, m) {
    return drawer(L('lr.how'), L('lr.fold.howHint'), (body) => {
      const lr = event.long_range || {};
      const weeks = lr.weeks || [];
      const context = lr.context || {};
      const climate = lr.climate || {};
      if (opensAt(event)) body.append(el('p', null, L('lr.opensWhy')));
      const onlyClimate = m.climate || weeks.every((w) => w.basis === 'climate');
      if (climate.years) {
        body.append(el('p', null, L(onlyClimate ? 'lr.methodClimate' : 'lr.method', { from: climate.years[0], to: climate.years[1] })));
      }
      if (!m.climate) {
        if (context.nao) body.append(el('p', null, L('lr.naoMethod')));
        if (weeks.length) body.append(sources(weeks));
        const charts = chartLinks(weeks);
        if (charts) body.append(charts);
      }
      const credits = (lr.credits || []).filter((c) => !m.climate || c.indexOf('SEAS5') === -1);
      if (!m.climate && context.regimes) credits.push('Weather regimes: ECMWF, CC BY 4.0');
      if (credits.length) {
        const list = el('ul', 'lr-credits');
        for (const credit of credits) list.append(el('li', null, credit));
        body.append(list);
      }
    }, `${event.slug}|how`);
  }

  /** A list row's crystal ball: a small orb and the week's verdict. */
  function pill(event, href) {
    const lr = event.long_range || {};
    const week = (lr.weeks || [])[0];
    const a = el('a', `lr-pill is-${lr.tier || 'crystal_ball'}`);
    a.href = href || `/e/${event.slug}`;
    a.append(el('span', 'lr-orb-mini'));
    const words = el('span', 'lr-pill-words');
    words.append(el('small', null, L(`lr.title.${lr.tier || 'crystal_ball'}`)));
    const said = week ? typical(event, week) : {};
    const verdict = el('b', null, week ? L('lr.typically', { label: said.label || '' }) : '…');
    if (said.color) verdict.style.setProperty('--band', said.color);
    words.append(verdict);
    a.append(words);
    return a;
  }

  return { render, climateDetail, featured, pill, model, skyOf, panel, isClimate, slots, opensAt, opensLine, countTo, untilText, gate, bandBar, shows, crystalFirst, isCrystal, setBands, ball, L };
})();
