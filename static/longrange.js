/* The long-range card (app/longrange): what can be said about an event's
   days before the hourly forecast reaches them.

   Three tiers, by how far away the event's first day is:

     long_range          up to 14 days: the days past the hourly forecast
     crystal_ball        15-30 days: not a forecast any more, and said so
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
      'lr.title.super_crystal_ball': 'Crystal ball',
      'lr.intro': 'Beyond the hourly forecast. What past years at this place say about these days, nudged by ECMWF’s outlook.',
      'lr.warn.crystal_ball': '{event} is more than two weeks away, too far ahead for a real forecast. This is not one: what the weather does on any one day cannot be told yet, by anyone.',
      'lr.warn.super_crystal_ball': '{event} is more than a month away. This is really not a forecast: at this range it is mostly climate, what this time of year is usually like here, nudged a little by ECMWF’s outlooks.',
      'lr.but.crystal_ball': 'But if you are interested in looking into a crystal ball:',
      'lr.but.super_crystal_ball': 'But if you are interested in looking into a very foggy crystal ball:',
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
      'lr.regimeLead.atlantic_ridge': 'Mostly a ridge over the Atlantic: north-westerly flow, cool and showery in central Europe.',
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
      'lr.methodClimate': 'Each bar pools the days around these dates in {from} to {to} (ERA5 reanalysis), scored with your suit. ECMWF’s outlooks join in from about seven months ahead.',
      'lr.naoMethod': 'The NAO here is a station index: the pressure at the Azores minus Iceland, against 1991 to 2020.',
      'lr.previewAsk': 'Curious what it is like there right now?',
      'lr.previewShow': 'Show today’s weather as a preview',
      'lr.previewBack.crystal_ball': 'Back to the crystal ball',
      'lr.previewBack.super_crystal_ball': 'Back to the crystal ball',
      'lr.previewBack.long_range': 'Back to the outlook',
      'lr.open': 'Open the crystal ball',
      'lr.feat.crystal_ball': 'Too far ahead for a real forecast, so this is not one. But a look into the crystal ball:',
      'lr.feat.super_crystal_ball': 'Far too far ahead for a forecast, so this is really not one. But a look into the crystal ball:',
      'lr.pill': 'Crystal ball',
      'lr.opensShort': 'Forecast opens {date}',
      'lr.featShort': 'Too far ahead for a forecast. Past years here, nudged by ECMWF.',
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
      'lr.detail': 'Week by week',
      'lr.disclaimer': 'Only an approximation: what this week was like here in past years, nudged a little by ECMWF’s outlook. Nowhere near a real forecast.',
      'lr.slotsNote': 'Point at a day or a tile for more.',
      'lr.fsiTypical': 'FSI typical',
      'lr.temp': 'Temperature',
      'lr.rain': 'Precipitation',
      'lr.pressure': 'Pressure',
      'lr.during': 'During the event',
      'lr.index': 'Index',
      'lr.rainRow': 'Rain',
      'lr.tipTitle': 'Only an approximation.',
      'lr.tipText': 'This is what this week was like here in past years, nudged a little by ECMWF’s outlook. Nowhere near a real forecast: the hourly forecast starts in {n} days.',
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
    if (typeof out.temp_max === 'number') row.append(chip(L('lr.max', { t: EFW_I18N.temp(out.temp_max, 0) }), { icon: 'max' }));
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

  function regimesBlock(regimes) {
    const block = el('div', 'lr-regimes');
    const head = el('div', 'lr-block-head');
    head.append(el('b', null, L('lr.regimes')));
    if (regimes.base_time) head.title = L('lr.regimesRun', { date: fmt(regimes.base_time.slice(0, 10), { day: 'numeric', month: 'short' }) });
    block.append(head);
    const order = ['nao_plus', 'nao_minus', 'blocking', 'atlantic_ridge', 'none'];
    const bar = el('span', 'lr-bar lr-regime-bar');
    const legend = el('div', 'lr-legend');
    for (const key of order) {
      const share = (regimes.shares || {})[key] || 0;
      const seg = el('span', `lr-seg is-${key}`);
      seg.style.flexGrow = String(Math.max(share, 0.0001));
      bar.append(seg);
      const item = el('span', `lr-key is-${key}`);
      item.append(el('span', null, L(`lr.regime.${key}`)), el('b', null, `${Math.round(share * 100)}%`));
      legend.append(item);
    }
    bar.setAttribute('role', 'img');
    bar.setAttribute('aria-label', legend.textContent);
    block.append(bar, legend);
    block.append(el('p', 'lr-lead', regimes.clear ? L(`lr.regimeLead.${regimes.leading}`) : L('lr.regimeSplit')));
    return block;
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
    host.classList.remove('is-crystal_ball', 'is-super_crystal_ball', 'is-long_range');
    if (!shows(lr)) return false;
    const tier = lr.tier || 'long_range';
    const crystal = isCrystal(tier);
    host.classList.add(`is-${tier}`);
    const event = opts.event || {};

    const head = el('div', 'lr-head');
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
    if (crystal && opts.detail) host.append(el('p', 'lr-disclaimer', L('lr.disclaimer')));

    if (!lr.available) {
      host.append(el('p', 'lr-intro', L('lr.preparing')));
    } else {
      const weeks = lr.weeks || [];
      if (!(crystal && opts.detail)) host.append(el('p', crystal ? 'lr-but' : 'lr-intro', L(crystal ? `lr.but.${tier}` : 'lr.intro')));
      const list = el('div', 'lr-weeks');
      for (const week of weeks) list.append(weekRow(week, bands || BANDS, crystal));
      host.append(list);
      const more = el('details', 'lr-fold lr-more');
      more.append(el('summary', null, L('lr.more')), sources(weeks));
      const charts = chartLinks(weeks);
      if (charts) more.append(charts);
      host.append(more);

      const context = lr.context || {};
      if (context.regimes || context.nao) {
        const big = el('div', 'lr-big');
        big.append(el('h3', null, L('lr.bigPicture')));
        if (context.regimes) big.append(regimesBlock(context.regimes));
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

  /** Which facts stand in the stack, in order (settled 2026-11-28: the same
      three for the forecast and the crystal ball, no pressure). */
  function factKeys() {
    return ['weather', 'temp', 'rain'];
  }

  /** What the front page needs to draw a con's crystal ball in the forecast's
      layout: the typical FSI, the facts, the band shares, the days. */
  function model(event) {
    const lr = (event && event.long_range) || {};
    const week = (lr.weeks || [])[0];
    if (!week) return { ready: false, preparing: Boolean(lr.preparing) };
    const out = week.outlook || {};
    return {
      ready: true,
      score: typeof out.median === 'number' ? out.median : null,
      label: out.label || '',
      color: out.color || null,
      bandKey: out.band_key || null,
      shares: out.bands || {},
      wetDay: typeof out.p_wet_day === 'number' ? out.p_wet_day : null,
      days: week.days || [],
      years: (lr.climate && lr.climate.years) || null,
      facts: [weatherFact(week, lr.context), tempFact(week), rainFact(week), pressureFact(week, lr.context)],
      tempMax: typeof out.temp_max === 'number' ? out.temp_max : null,
    };
  }

  /* ---------- The con's days, one row each (round 11, 2026-11-28) ----------
     As in the forecast's "During the event" list: the day, the sky, the
     index bar, the chance of rain, the temperatures. The crystal ball has
     one look for the whole week, so every row says the same, hatched; the
     orb stands where the sky would be. Shared markup: .fw-rows (style.css). */
  function rows(m, event, opts) {
    const options = opts || {};
    const list = el('ol', 'fw-rows is-typical');
    const wet = m.wetDay;
    for (const day of m.days) {
      const row = el('li', `fw-row role-${day.role}`);
      const when = el('span', 'fw-row-when');
      when.append(el('b', null, dayName(day.date)), el('small', null, roleLabel(day)));
      const sky = el('span', 'fw-row-sky');
      sky.append(el('span', 'lr-orb-mini'));
      const bar = el('span', 'fw-row-bar is-typical');
      if (m.color) bar.style.setProperty('--c', m.color);
      const rain = el('span', 'fw-row-rain');
      if (typeof wet === 'number') {
        const p = Math.round(wet * 100);
        rain.textContent = `💧 ${p}%`;
        rain.title = L('lr.wetShare', { p });
        if (window.EFW && EFW.rainColor) {
          const tintRain = EFW.rainColor(Math.max(10, p));
          if (tintRain) rain.style.setProperty('--r', tintRain);
        }
        if (p >= 45) rain.classList.add('is-wet');
      }
      const temps = el('span', 'temp-range is-typical');
      temps.append(el('span', 'lo', ''), el('span', 'track'),
        el('span', 'hi', typeof m.tempMax === 'number' ? `~${EFW_I18N.tempShort(m.tempMax)}` : ''));
      if (typeof m.tempMax === 'number') temps.title = L('lr.f.high', { t: EFW_I18N.temp(m.tempMax, 0) });
      row.append(when, sky, bar, rain, temps);
      if (options.tip) options.tip(row, day);
      list.append(row);
    }
    return list;
  }

  /* ---------- The event page's summary (2026-11-24) ----------
     The front page's slots on the Crystal ball tab: the typical FSI, the
     three facts, the countdown, the con's days; hover cards (static/tips.js)
     say what each is and that it is no forecast. */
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
    words.append(el('span', 'fw-gate-text', L('lr.gateText')));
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

  function slots(host, event, bands) {
    lastSlots = [host, event, bands];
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
    head.append(el('span', 'lr-orb-mini'), el('h2', null, L('lr.title.crystal_ball')));
    host.append(head);

    // Round 11 (2026-11-28): the FSI large, the facts stacked in the
    // middle, the con's days as rows beside them (A/B featlayout).
    const now = el('div', 'lr-s-now fw-main has-days');
    const tile = el('div', 'lr-s-tile fw-main-score');
    if (m.color) {
      tile.style.setProperty('--c', m.color);
      tile.style.setProperty('--c-ink', ink(m.color));
    }
    tile.append(
      el('small', null, L('lr.fsiTypical')),
      el('b', null, typeof m.score === 'number' ? m.score.toFixed(1) : '…'),
      el('span', null, m.label)
    );
    tip(tile, null);
    now.append(tile);
    const facts = el('dl', 'lr-s-facts fw-main-facts');
    const names = { weather: 'lr.weather', temp: 'lr.temp', rain: 'lr.rain', pressure: 'lr.pressure' };
    const byKey = {};
    for (const fact of m.facts) byKey[fact.key] = fact;
    for (const key of factKeys(true)) {
      const fact = byKey[key];
      if (!fact) continue;
      const item = el('div', `lr-s-fact is-${key}${fact.tone ? ` tone-${fact.tone}` : ''}`);
      const dd = el('dd');
      dd.append(el('b', null, fact.value));
      if (fact.note) dd.append(el('span', null, fact.note));
      item.append(el('dt', null, L(names[key])), dd);
      facts.append(item);
    }
    now.append(facts);

    const days = el('div', 'lr-s-days fw-main-days');
    const labels = el('div', 'lr-s-label');
    labels.append(el('p', null, L('lr.during')));
    if (m.years) labels.append(el('span', null, L('lr.typicalYears', { from: m.years[0], to: m.years[1] })));
    days.append(labels, rows(m, event, { tip }));
    now.append(days);
    host.append(now);
    host.append(el('p', 'lr-s-note', `${L('lr.disclaimer')} ${L('lr.slotsNote')}`));
    return true;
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
    const verdict = el('b', null, week ? L('lr.typically', { label: (week.outlook || {}).label || '' }) : '…');
    if (week && week.outlook && week.outlook.color) verdict.style.setProperty('--band', week.outlook.color);
    words.append(verdict);
    a.append(words);
    return a;
  }

  return { render, featured, pill, model, rows, factKeys, slots, opensAt, opensLine, countTo, untilText, gate, bandBar, shows, crystalFirst, isCrystal, setBands, ball, L };
})();
