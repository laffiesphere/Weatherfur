/* The climate diagram (clean round 2026-12-13): a con's place month by
   month, the Walter-Lieth picture taught in German schools.

   The owner asked for it because everyone has seen one: twelve months, the
   mean temperature as a red line, the rain as blue bars, and 10 °C drawn at
   the same height as 20 mm. On that scale a month whose red line runs above
   its bar is a dry month (more water could evaporate than falls), so dry
   months stand out without a word. Above 100 mm the bars are squeezed
   tenfold, as in the textbook, so a monsoon does not push the year off the
   chart; the squeezed part is darker.

   The con's own month(s) get a shaded column. A faint dashed line is the
   same year about 2050 on the path of today's policies (SSP2-4.5) (the country's CMIP6 warming per
   month, added to each month; approximate, and said so).

   Data: /api/climate/normals?event=<slug> (app/climate/normals.py), ERA5
   1991-2020. The first ask for a place starts a one-off fetch; until it is
   there the diagram says so and asks again.

   Use: FW_CLIMDIAGRAM.draw(host, slug) fills ``host`` (any element). Needs
   climdiagram.css. Own strings in English and German; the language and
   the theme come from the page (i18n.js, theme.css). ES2018. */
window.FW_CLIMDIAGRAM = (function () {
  'use strict';

  const STRINGS = {
    en: {
      title: 'The year in {place}',
      head: '{place}, {elevation} m',
      year: '{t} a year on average, {p} of rain',
      temp: 'Temperature',
      rain: 'Rain',
      dry: 'Dry month',
      future: 'About 2050, today\'s policies',
      con: 'Your con',
      period: 'ERA5, {from} to {to}',
      futureNote: 'The dashed line adds the country\'s warming by 2040 to 2059 on the path of today\'s policies (SSP2-4.5; CMIP6, World Bank) to each month: approximate.',
      wait: 'Fetching this place\'s year. That happens once and takes a moment; the diagram draws itself.',
      failed: 'The year for this place could not be fetched right now.',
      label: 'Climate diagram of {place}: monthly mean temperature and rain, {from} to {to}.',
    },
    de: {
      title: 'Das Jahr in {place}',
      head: '{place}, {elevation} m',
      year: 'im Jahr {t} im Mittel, {p} Niederschlag',
      temp: 'Temperatur',
      rain: 'Niederschlag',
      dry: 'Trockener Monat',
      future: 'Etwa 2050, heutige Politik',
      con: 'Deine Con',
      period: 'ERA5, {from} bis {to}',
      futureNote: 'Die gestrichelte Linie addiert die Erwärmung des Landes von 2040 bis 2059 auf dem Pfad der heutigen Politik (SSP2-4.5; CMIP6, Weltbank) zu jedem Monat: ungefähr.',
      wait: 'Das Jahr dieses Orts wird geholt. Das passiert einmal und dauert einen Moment; das Diagramm zeichnet sich dann selbst.',
      failed: 'Das Jahr für diesen Ort lässt sich gerade nicht holen.',
      label: 'Klimadiagramm von {place}: Monatsmittel der Temperatur und Niederschlag, {from} bis {to}.',
    },
  };

  const lang = () => (window.EFW_I18N && EFW_I18N.getLang() === 'de' ? 'de' : 'en');
  function S(key, vars) {
    let text = (STRINGS[lang()] || STRINGS.en)[key] || STRINGS.en[key] || key;
    if (vars) for (const name of Object.keys(vars)) text = text.split(`{${name}}`).join(vars[name]);
    return text;
  }
  const dec = (v, digits) => {
    const text = Number(v).toFixed(digits === undefined ? 1 : digits);
    return lang() === 'de' ? text.replace('.', ',') : text;
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  const NS = 'http://www.w3.org/2000/svg';
  function sv(tag, attrs, text) {
    const node = document.createElementNS(NS, tag);
    if (attrs) for (const key of Object.keys(attrs)) node.setAttribute(key, attrs[key]);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /* ---------- the scale ----------
     Everything is drawn in "temperature units": a degree is one unit, and
     rain is halved (20 mm = 10 units) up to 100 mm; above that a unit is
     20 mm (the textbook's tenfold squeeze of the rain axis). */
  const SQUEEZE_FROM = 100;
  function rainUnits(mm) {
    if (mm <= SQUEEZE_FROM) return mm / 2;
    return SQUEEZE_FROM / 2 + (mm - SQUEEZE_FROM) / 20;
  }

  /** The axis' bottom and top in units, on whole tens. */
  function range(months, future) {
    const temps = months.map((m) => m.t).concat(future || []).filter((v) => v !== null && v !== undefined);
    const rains = months.map((m) => rainUnits(m.p || 0));
    const low = Math.min(0, Math.floor(Math.min(...temps) / 10) * 10);
    const high = Math.max(30, Math.ceil(Math.max(...temps, ...rains) / 10) * 10);
    return [low, high];
  }

  /** Is the month dry: its temperature line above its bar. */
  const isDry = (m) => m.t !== null && m.p !== null && m.t * 2 > m.p;

  const monthLetter = (n) => new Date(2001, n, 15).toLocaleDateString(lang() === 'de' ? 'de-DE' : 'en-GB', { month: 'narrow' });
  const monthName = (n) => new Date(2001, n, 15).toLocaleDateString(lang() === 'de' ? 'de-DE' : 'en-GB', { month: 'long' });

  /** The diagram as an SVG: bars, the line, the con's column, both axes.
   *  Drawn at the width it will be shown at (``width``, in CSS pixels), so
   *  its numbers keep their size on a phone instead of shrinking with it. */
  function chart(body, width) {
    const months = body.months;
    const future = body.future && body.future.warming
      ? months.map((m, n) => (m.t === null ? null : m.t + body.future.warming[n]))
      : null;
    const [low, high] = range(months, future);
    const W = Math.round(Math.min(720, Math.max(300, width || 640)));
    const H = Math.round(W * (W < 480 ? 0.7 : 0.52));
    const L = 34, R = 40, T = 26, B = 26;
    const step = (W - L - R) / 12;
    const X = (n) => L + step * (n + 0.5);
    const Y = (units) => T + ((high - units) / (high - low)) * (H - T - B);
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'cd-svg', role: 'img' });
    svg.setAttribute('aria-label', S('label', { place: body.place, from: body.years[0], to: body.years[1] }));

    // The con's month(s): a shaded column behind everything.
    for (const month of body.event_months || []) {
      svg.append(sv('rect', { x: L + step * (month - 1), y: T, width: step, height: H - T - B, class: 'cd-con' }));
    }
    // Grid every ten units; degrees left, millimetres right.
    for (let u = low; u <= high; u += 10) {
      svg.append(sv('line', { x1: L, x2: W - R, y1: Y(u), y2: Y(u), class: u === 0 ? 'cd-zero' : 'cd-grid' }));
      svg.append(sv('text', { x: L - 6, y: Y(u) + 4, class: 'cd-axis cd-axis-t', 'text-anchor': 'end' }, `${u}`));
      if (u >= 0) {
        const mm = u <= SQUEEZE_FROM / 2 ? u * 2 : SQUEEZE_FROM + (u - SQUEEZE_FROM / 2) * 20;
        svg.append(sv('text', { x: W - R + 6, y: Y(u) + 4, class: 'cd-axis cd-axis-p' }, `${mm}`));
      }
    }
    // The units over the top numbers, clear of them.
    svg.append(sv('text', { x: L - 6, y: T - 14, class: 'cd-axis cd-axis-t', 'text-anchor': 'end' }, '°C'));
    svg.append(sv('text', { x: W - R + 6, y: T - 14, class: 'cd-axis cd-axis-p' }, 'mm'));

    // The bars, and over a dry month's bar the gap up to the line.
    const barW = step * 0.62;
    months.forEach((m, n) => {
      if (m.p === null) return;
      const x = X(n) - barW / 2;
      const top = rainUnits(m.p);
      const base = Math.min(top, SQUEEZE_FROM / 2);
      svg.append(sv('rect', { x, y: Y(base), width: barW, height: Math.max(0, Y(0) - Y(base)), class: 'cd-bar', rx: 2 }));
      if (top > base) svg.append(sv('rect', { x, y: Y(top), width: barW, height: Y(base) - Y(top), class: 'cd-bar is-squeezed', rx: 2 }));
      if (isDry(m)) svg.append(sv('rect', { x, y: Y(m.t), width: barW, height: Math.max(0, Y(top) - Y(m.t)), class: 'cd-dry', rx: 2 }));
      const tip = sv('rect', { x: L + step * n, y: T, width: step, height: H - T - B, class: 'cd-hit' });
      tip.append(sv('title', null, `${monthName(n)}: ${m.t === null ? '-' : `${dec(m.t)} °C`}, ${m.p === null ? '-' : `${dec(m.p, 0)} mm`}`));
      svg.append(tip);
    });

    // The temperature line, and the faint one for about 2050 under it.
    const path = (values) => values.map((v, n) => (v === null ? '' : `${n && values[n - 1] !== null ? 'L' : 'M'}${X(n).toFixed(1)} ${Y(v).toFixed(1)}`)).join('');
    if (future) svg.append(sv('path', { d: path(future), class: 'cd-future' }));
    svg.append(sv('path', { d: path(months.map((m) => m.t)), class: 'cd-temp' }));
    months.forEach((m, n) => { if (m.t !== null) svg.append(sv('circle', { cx: X(n), cy: Y(m.t), r: 3, class: 'cd-dot' })); });

    months.forEach((m, n) => {
      const con = (body.event_months || []).indexOf(n + 1) >= 0;
      svg.append(sv('text', { x: X(n), y: H - 10, class: `cd-month${con ? ' is-con' : ''}`, 'text-anchor': 'middle' }, monthLetter(n)));
    });
    return svg;
  }

  /** The legend under the chart: only what this chart shows. */
  function legend(body) {
    const row = el('p', 'cd-legend');
    const item = (cls, text) => {
      const span = el('span', 'cd-key');
      span.append(el('i', cls), document.createTextNode(text));
      row.append(span);
    };
    item('is-temp', S('temp'));
    item('is-rain', S('rain'));
    if (body.months.some(isDry)) item('is-dry', S('dry'));
    if (body.future) item('is-future', S('future'));
    if ((body.event_months || []).length) item('is-con', S('con'));
    return row;
  }

  /** The textbook header: place and height, the year's mean and total. */
  function header(body) {
    const head = el('div', 'cd-head');
    const place = body.elevation === null || body.elevation === undefined
      ? body.place
      : S('head', { place: body.place, elevation: Math.round(body.elevation) });
    head.append(el('b', 'cd-place', place));
    if (body.t_year !== null && body.p_year !== null) {
      head.append(el('span', 'cd-year', S('year', { t: `${dec(body.t_year)} °C`, p: `${Math.round(body.p_year)} mm` })));
    }
    head.append(el('span', 'cd-period', S('period', { from: body.years[0], to: body.years[1] })));
    return head;
  }

  function figure(body, width) {
    const box = el('figure', 'cd');
    box.append(header(body), chart(body, width), legend(body));
    if (body.future) box.append(el('figcaption', 'cd-note', S('futureNote')));
    return box;
  }

  function waiting(host, text, spin) {
    host.innerHTML = '';
    const box = el('p', 'cd-wait');
    if (spin) box.append(el('span', 'cd-spinner'));
    box.append(document.createTextNode(text));
    host.append(box);
  }

  /** Fills ``host`` with the diagram of an event's place. While the place's
   *  year is being fetched, says so and asks again (every 20 s, ten times).
   *  A newer draw into the same host wins over an older one still waiting. */
  function draw(host, slug, tries) {
    if (!host || !slug) return;
    // The host remembers which place it is for: an answer (or a retry) for
    // a place the reader has since switched away from is dropped.
    if (!tries) {
      host.dataset.cdSlug = slug;
      waiting(host, S('wait'), true);
    } else if (host.dataset.cdSlug !== slug) return;
    fetch(`/api/climate/normals?event=${encodeURIComponent(slug)}`, { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((body) => {
        if (host.dataset.cdSlug !== slug) return;
        if (body && body.available) {
          host.innerHTML = '';
          host.append(figure(body, host.clientWidth));
          return;
        }
        if (body && body.preparing && (tries || 0) < 10) {
          waiting(host, S('wait'), true);
          setTimeout(() => draw(host, slug, (tries || 0) + 1), 20000);
          return;
        }
        waiting(host, S('failed'), false);
      });
  }

  return { draw, figure, strings: STRINGS, S };
})();
