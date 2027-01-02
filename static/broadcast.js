/* The broadcast banner (2026-12-21, app/hub/broadcast.py).

   One message for everybody, read from /api/broadcast: a thin strip under
   the top bar of every public page (nav.js loads this file) and at the top
   of the info kiosk (display.html). Plain text only: everything goes in as
   text. Dismissed per message (its id, kept in localStorage), except a
   critical one, which stays while it is up. A planned window is told in the
   visitor's own time zone: "Planned maintenance on Tue 22 Dec from 02:00 to
   04:00 CET". English and German. ES2018. */
(function () {
  'use strict';
  if (window.FW_BROADCAST) return;

  const STRINGS = {
    en: {
      planned: 'Planned', plannedMaint: 'Planned maintenance', on: 'on', from: 'from', to: 'to',
      until: 'Until', details: 'Details', close: 'Dismiss this message',
    },
    de: {
      planned: 'Geplant', plannedMaint: 'Geplante Wartung', on: 'am', from: 'von', to: 'bis',
      until: 'Bis', details: 'Mehr dazu', close: 'Diese Meldung ausblenden',
    },
  };
  const STORE = 'fw-broadcast-dismissed';
  const REFRESH_MS = 10 * 60 * 1000;

  const ICONS = {
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.1"/>',
    maintenance: '<path d="M14.5 6.2a4 4 0 0 0-5 5L4.3 16.4a1.6 1.6 0 0 0 2.3 2.3l5.2-5.2a4 4 0 0 0 5-5l-2.4 2.4-2.1-.5-.5-2.1z"/>',
    critical: '<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.6M12 17.1v.1"/>',
  };
  const CLOSE = '<path d="M6 6l12 12M18 6 6 18"/>';

  function lang() {
    try {
      const asked = new URLSearchParams(location.search).get('lang');
      if (document.getElementById('screen') && (asked === 'de' || asked === 'en')) return asked;
      if (window.EFW_I18N && EFW_I18N.getLang) return EFW_I18N.getLang() === 'de' ? 'de' : 'en';
    } catch (error) { /* fall through */ }
    return (document.documentElement.lang || 'en').slice(0, 2) === 'de' ? 'de' : 'en';
  }
  const S = (key) => (STRINGS[lang()] || STRINGS.en)[key];

  function node(tag, className, text) {
    const made = document.createElement(tag);
    if (className) made.className = className;
    if (text !== undefined && text !== null) made.textContent = text;
    return made;
  }
  function icon(svg, className) {
    const box = node('span', className);
    box.setAttribute('aria-hidden', 'true');
    box.innerHTML = `<svg viewBox="0 0 24 24" focusable="false">${svg}</svg>`; // fixed strings above, never data
    return box;
  }

  function dismissed() {
    try {
      const list = JSON.parse(localStorage.getItem(STORE) || '[]');
      return Array.isArray(list) ? list : [];
    } catch (error) {
      return [];
    }
  }
  function dismiss(id) {
    try {
      localStorage.setItem(STORE, JSON.stringify([id].concat(dismissed().filter((x) => x !== id)).slice(0, 20)));
    } catch (error) { /* storage blocked: it comes back next page, harmless */ }
  }

  /* ---------- the window, in the visitor's own time zone ---------- */

  function parts(date, locale) {
    const day = new Intl.DateTimeFormat(locale, { weekday: 'short', day: 'numeric', month: 'short' }).format(date);
    const time = new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit', hour12: false }).format(date);
    const zone = (new Intl.DateTimeFormat(locale, { timeZoneName: 'short' }).formatToParts(date).find((p) => p.type === 'timeZone') || {}).value || '';
    return { day, time, zone: zone ? ` ${zone}` : '', key: `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}` };
  }

  /** "Planned maintenance on Tue 22 Dec from 02:00 to 04:00 CET." or
   *  "Until Tue 22 Dec 04:00 CET."; '' when there is no window. */
  function windowText(msg) {
    const locale = lang() === 'de' ? 'de-DE' : 'en-GB';
    const start = msg.start ? new Date(msg.start) : null;
    const end = msg.end ? new Date(msg.end) : null;
    if ((start && isNaN(start)) || (end && isNaN(end))) return '';
    if (msg.phase === 'planned' && start) {
      const label = msg.level === 'maintenance' ? S('plannedMaint') : S('planned');
      const a = parts(start, locale);
      if (!end) return `${label} ${S('from')} ${a.day} ${a.time}${a.zone}.`;
      const b = parts(end, locale);
      if (a.key === b.key) return `${label} ${S('on')} ${a.day} ${S('from')} ${a.time} ${S('to')} ${b.time}${b.zone}.`;
      return `${label} ${S('from')} ${a.day} ${a.time} ${S('to')} ${b.day} ${b.time}${b.zone}.`;
    }
    if (end) {
      const b = parts(end, locale);
      return `${S('until')} ${b.day} ${b.time}${b.zone}.`;
    }
    return '';
  }

  /* ---------- the strip ---------- */

  let strip = null;
  let current = null;

  function build(msg) {
    const german = lang() === 'de';
    const title = (german && msg.title_de) || msg.title || '';
    const text = (german && msg.text_de) || msg.text || '';
    const level = ['info', 'maintenance', 'critical'].includes(msg.level) ? msg.level : 'info';
    const box = node('div', `fw-broadcast fw-bc-${level}`);
    box.setAttribute('role', level === 'critical' ? 'alert' : 'status');
    box.append(icon(ICONS[level], 'fw-bc-icon'));
    const body = node('div', 'fw-bc-body');
    if (title) body.append(node('b', null, /[.!?:]$/.test(title) || !text ? title : `${title}.`));
    if (text) body.append(document.createTextNode(`${title ? ' ' : ''}${text}`));
    const when = windowText(msg);
    if (when) body.append(document.createTextNode(' '), node('span', 'fw-bc-when', when));
    if (msg.link && /^https:\/\//.test(msg.link) && !document.getElementById('screen')) {
      const link = node('a', null, S('details'));
      link.href = msg.link;
      link.rel = 'noopener noreferrer';
      body.append(document.createTextNode(' '), link);
    }
    box.append(body);
    if (level !== 'critical' && !document.getElementById('screen')) {
      const close = node('button', 'fw-bc-close');
      close.type = 'button';
      close.setAttribute('aria-label', S('close'));
      close.append(icon(CLOSE, ''));
      close.addEventListener('click', () => {
        dismiss(msg.id);
        remove();
      });
      box.append(close);
    }
    return box;
  }

  function remove() {
    if (strip) strip.remove();
    strip = null;
  }

  function place(box) {
    const screen = document.getElementById('screen');
    if (screen) {
      box.classList.add('is-kiosk');
      screen.prepend(box);
      return;
    }
    const bar = document.querySelector('.topbar');
    if (bar) bar.after(box);
    else document.body.prepend(box);
  }

  function show(msg) {
    remove();
    current = msg;
    if (!msg || !msg.id) return;
    if (msg.level !== 'critical' && dismissed().includes(msg.id)) return;
    strip = build(msg);
    place(strip);
  }

  function load() {
    fetch('/api/broadcast', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (data) show(data.message || null); })
      .catch(() => {});
  }

  function start() {
    load();
    setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
    document.addEventListener('fw:lang', () => { if (current) show(current); });
  }
  window.FW_BROADCAST = { reload: load };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
