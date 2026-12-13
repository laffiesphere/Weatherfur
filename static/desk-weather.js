/* The furcaster desk: the weather at the event (part of the desk, see
   desk-core.js).

   What a warning is about, at a glance: the weather now, the next six hours
   (sky, temperature, rain, gusts and the suit score), and any official
   warning in force there. From the event page's own summary (/api/summary),
   for a full suit, fetched again every ten minutes. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const HOURS = 6;
  const REFRESH_MS = 10 * 60000;

  /* The server names the sky with an emoji; the pictures are the same
     Meteocons the event page draws (chart.js SKY, static/icons/weather). */
  const SKY = {
    '☀': 'clear-day', '🌙': 'clear-night', '🌤': 'mostly-clear-day', '⛅': 'partly-cloudy-day',
    '☁': 'overcast', '🌫': 'fog', '🧊': 'sleet', '🌦': 'partly-cloudy-day-rain',
    '🌧': 'overcast-rain', '🌨': 'overcast-snow', '❄': 'snow', '⛈': 'thunderstorms-overcast-rain',
  };

  function sky(weather, className) {
    const w = weather || {};
    const name = SKY[String(w.icon || '').replace(/\uFE0F/g, '')];
    const box = el('span', className);
    if (name) {
      const img = el('img');
      img.src = `/icons/weather/${name}.svg`;
      img.alt = w.text || '';
      img.draggable = false;
      box.append(img);
    } else {
      box.textContent = w.icon || '';
    }
    if (w.text) box.title = w.text;
    return box;
  }

  const num = (v) => typeof v === 'number' && isFinite(v);
  const round = (v) => Math.round(v);

  /** The suit score as a small chip in its band's colour; an arrow when it
      moves half a point or more from now. */
  function scoreChip(score, color, label, change) {
    const chip = el('span', 'dk-score');
    chip.style.setProperty('--c', color || '#8892a0');
    chip.textContent = num(score) ? score.toFixed(1) : '–';
    if (num(change) && Math.abs(change) >= 0.5) {
      chip.append(el('i', change > 0 ? 'is-up' : 'is-down', change > 0 ? '▲' : '▼'));
    }
    const moved = num(change) ? `, ${change > 0 ? '+' : ''}${(Math.round(change * 10) / 10).toFixed(1)} from now` : '';
    chip.title = `Suit score ${chip.firstChild.textContent}${label ? ` (${label})` : ''}${moved}`;
    return chip;
  }

  function rainWords(mm, chance) {
    const bits = [];
    if (num(mm) && mm >= 0.1) bits.push(`${mm < 10 ? mm.toFixed(1) : round(mm)} mm`);
    if (num(chance) && chance >= 5) bits.push(`${round(chance)}%`);
    return bits.join(' ') || '–';
  }

  /* ---------- now ---------- */

  function nowBlock(data) {
    const current = data.current || {};
    const fsi = data.fsi || {};
    const box = el('div', 'dk-now');
    box.append(sky(current.weather, 'dk-now-sky'));
    const words = el('div', 'dk-now-words');
    words.append(el('b', 'dk-now-temp', num(current.temperature) ? `${round(current.temperature)} °C` : '–'));
    if (current.weather && current.weather.text) words.append(el('span', 'dk-now-text', current.weather.text));
    const wind = [];
    if (num(current.wind_speed_kmh)) wind.push(`Wind ${current.wind_direction_name || ''} ${round(current.wind_speed_kmh)} km/h`.replace('  ', ' '));
    if (num(current.wind_gust_kmh)) wind.push(`gusts ${round(current.wind_gust_kmh)} km/h`);
    if (wind.length) words.append(el('span', 'dk-now-wind', wind.join(', ')));
    box.append(words);
    const score = el('div', 'dk-now-score');
    score.append(scoreChip(fsi.score, fsi.color, fsi.label, null), el('span', null, fsi.label || 'Suit score'));
    box.append(score);
    return box;
  }

  /* ---------- the next hours ---------- */

  function hoursTable(data) {
    const fsi = data.fsi || {};
    const thisHour = new Date();
    thisHour.setMinutes(0, 0, 0);
    const next = (data.fsi_series || []).filter((h) => new Date(h.time).getTime() > thisHour.getTime()).slice(0, HOURS);
    const table = el('div', 'dk-hours');
    table.setAttribute('role', 'table');
    table.setAttribute('aria-label', 'The next hours');
    const head = el('div', 'dk-hour is-head');
    head.setAttribute('role', 'row');
    for (const word of ['', '', '°C', 'Rain', 'Gusts', 'Suit']) {
      const cell = el('span', null, word);
      cell.setAttribute('role', 'columnheader');
      head.append(cell);
    }
    table.append(head);
    for (const h of next) {
      const row = el('div', 'dk-hour');
      row.setAttribute('role', 'row');
      const change = num(fsi.score) && num(h.score) ? h.score - fsi.score : null;
      row.append(
        el('b', 'dk-hour-time', h.hour || D.clock.format(new Date(h.time))),
        sky(h.weather, 'dk-hour-sky'),
        el('span', 'dk-hour-temp', num(h.temperature) ? `${round(h.temperature)}°` : '–'),
        el('span', 'dk-hour-rain', rainWords(h.precipitation, h.precipitation_prob)),
        el('span', 'dk-hour-gust', num(h.wind_gust_kmh) ? String(round(h.wind_gust_kmh)) : '–'),
        scoreChip(h.score, h.color, h.label, change)
      );
      for (const cell of row.children) cell.setAttribute('role', 'cell');
      table.append(row);
    }
    return next.length ? table : el('p', 'dk-note', 'No hourly forecast for the next hours.');
  }

  /* ---------- official warnings in force there ---------- */

  function officialList(data) {
    const official = (data.warnings || []).filter((w) => w && (w.event_en || w.event || w.headline));
    if (!official.length) return null;
    const box = el('div', 'dk-official');
    box.append(el('p', 'dk-field-label', 'Official warnings'));
    for (const w of official.slice(0, 3)) {
      const line = el('p', 'dk-official-line');
      const badge = el('span', 'dk-official-badge', w.severity || 'warning');
      badge.style.setProperty('--c', w.color || '#fb8c00');
      line.append(badge, document.createTextNode(` ${w.event_en || w.event || w.headline}`));
      box.append(line);
    }
    if (official.length > 3) box.append(el('p', 'dk-note', `and ${official.length - 3} more`));
    return box;
  }

  /* ---------- load and draw ---------- */

  let timer = null;
  let asked = '';

  async function load(chosen) {
    const host = $('desk-now');
    clearTimeout(timer);
    const slug = chosen ? chosen.slug : '';
    asked = slug;
    $('now-title').textContent = chosen && chosen.city ? `Weather in ${chosen.city}` : 'Weather';
    if (!slug) {
      host.innerHTML = '';
      host.append(el('p', 'dk-note', 'Pick an event to see its weather.'));
      return;
    }
    timer = setTimeout(() => load(D.currentEvent()), REFRESH_MS);
    let data;
    try {
      const response = await fetch(`/api/summary?event=${encodeURIComponent(slug)}&lang=en`, { cache: 'no-store' });
      if (!response.ok) throw new Error(`server ${response.status}`);
      data = await response.json();
    } catch (problem) {
      if (slug !== asked) return;
      host.innerHTML = '';
      host.append(el('p', 'dk-note', `The weather there is not available right now (${problem.message}).`));
      return;
    }
    if (slug !== asked) return; // another event was picked meanwhile
    const current = data.current || {};
    $('now-source').textContent = current.hour ? `${current.source === 'metar' ? 'Measured' : 'At'} ${current.hour}` : '';
    host.innerHTML = '';
    host.append(nowBlock(data), hoursTable(data));
    host.append(el('p', 'dk-note dk-hours-note', 'Gusts in km/h. Suit score for a full suit, ▲ ▼ change from now.'));
    const official = officialList(data);
    if (official) host.append(official);
  }

  D.on('event', load);
})();
