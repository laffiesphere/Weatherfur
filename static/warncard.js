/* One warning, everywhere the same (2026-12-04, the user): the weather it
   warns of as a picture, with a warning sign when there is danger; how long
   it still lasts; the title; what to do; and who says so. Nothing else.

   A warning that has not begun yet is a pre-warning and counts down to its
   start; the furcasters post those at most six hours ahead
   (app/desk/furcasters.py). The minutes run by themselves, and a warning that is
   over leaves the page without a reload.

   Used by the event page, the front page, the kiosk, the widget and the
   furcaster desk. Needs no other script: with i18n.js it speaks its language
   and tells its time, else the options say so. ES2018. */
const FW_WARN = (() => {
  'use strict';

  const WORDS = {
    en: {
      left: '{t} left', starts: 'Advance advisory: starts in {t}', startsOfficial: 'Starts in {t}',
      until: 'until {a}', range: '{a} to {b}', open: 'Until further notice', danger: 'Danger',
      by: 'Furcaster:', official: 'Official warning:', d: 'd', h: 'h', min: 'min',
    },
    de: {
      left: 'noch {t}', starts: 'Vorab-Hinweis: beginnt in {t}', startsOfficial: 'Beginnt in {t}',
      until: 'bis {a}', range: '{a} bis {b}', open: 'Bis auf Weiteres', danger: 'Gefahr',
      by: 'Furcaster:', official: 'Amtliche Warnung:', d: 'T', h: 'Std.', min: 'Min.',
    },
  };

  /* What is warned of -> static/icons/weather. The furcasters' kinds
     (KIND_GROUPS in app/desk/furcasters.py) and DWD's (TYPES in
     app/dwd/warnings.py). */
  const ICONS = {
    thunderstorm: 'thunderstorms-overcast-rain', lightning: 'lightning-bolt', hail: 'hail', tornado: 'tornado',
    rain: 'overcast-rain', heavy_rain: 'extreme-rain', flooding: 'water',
    wind: 'wind', gusts: 'windsock',
    heat: 'thermometer-sun', muggy: 'humidity', sun: 'uv-index',
    cold: 'thermometer-colder', wind_chill: 'wind-snow', frost: 'snowflake', snow: 'overcast-snow', sleet: 'sleet',
    ice: 'thermometer-snow',
    fog: 'fog', smoke: 'smoke', dust: 'dust', pollen: 'pollen', air: 'haze',
    uv: 'uv-index', thaw: 'water', ice_rain: 'sleet', ground_frost: 'snowflake', coast: 'water',
  };
  const SIGN =
    '<svg viewBox="0 0 24 24"><path d="M12 3 1.8 20.6h20.4Z" fill="var(--c)" stroke="#fff" stroke-width="2" stroke-linejoin="round" paint-order="stroke"/>' +
    '<path d="M12 9.2v5.2" stroke="var(--c-ink)" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="17.6" r="1.35" fill="var(--c-ink)"/></svg>';

  const i18n = () => (typeof EFW_I18N === 'undefined' ? null : EFW_I18N);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function word(opts, key, values) {
    const lang = opts.lang || (i18n() ? i18n().getLang() : 'en');
    let text = (WORDS[lang] || WORDS.en)[key];
    for (const name of Object.keys(values || {})) text = text.replace(`{${name}}`, values[name]);
    return text;
  }

  /** "47 min", "2 h 15 min", "1 d 3 h": rounded up, so it never says 0. */
  function span(ms, opts) {
    const minutes = Math.max(1, Math.ceil(ms / 60000));
    const parts = minutes >= 1440
      ? [[Math.floor(minutes / 1440), 'd'], [Math.floor((minutes % 1440) / 60), 'h']]
      : [[Math.floor(minutes / 60), 'h'], [minutes % 60, 'min']];
    return parts.filter((p) => p[0]).map((p) => `${p[0]} ${word(opts, p[1])}`).join(' ');
  }

  /** "16:20", with the weekday unless it is within the next 12 hours. */
  function clock(at, opts) {
    const near = Math.abs(new Date(at).getTime() - Date.now()) < 12 * 3600000;
    const extra = Object.assign(near ? {} : { weekday: 'short' }, opts.zone ? { timeZone: opts.zone } : {});
    if (i18n()) return near ? i18n().time(at, extra) : i18n().dateTime(at, extra);
    const locale = opts.lang === 'de' ? 'de-DE' : 'en-GB';
    return new Date(at).toLocaleString(locale, Object.assign({ hour: '2-digit', minute: '2-digit' }, extra));
  }

  /** Where a warning stands: {over, pre, main, rest}. */
  function state(item, opts) {
    const o = opts || {};
    const now = Date.now();
    const start = item.start ? new Date(item.start).getTime() : 0;
    const end = item.end ? new Date(item.end).getTime() : Infinity;
    const range = () => word(o, 'range', { a: clock(item.start, o), b: clock(item.end, o) });
    if (end <= now) return { over: true, pre: false, main: '', rest: range() };
    if (start > now) {
      return {
        over: false,
        pre: true,
        main: word(o, o.official ? 'startsOfficial' : 'starts', { t: span(start - now, o) }),
        rest: item.end ? range() : clock(item.start, o),
      };
    }
    if (end === Infinity) return { over: false, pre: false, main: word(o, 'open'), rest: '' };
    return { over: false, pre: false, main: word(o, 'left', { t: span(end - now, o) }), rest: word(o, 'until', { a: clock(item.end, o) }) };
  }

  /** The picture, with the warning sign on it when there is danger: at a
      furcaster's yellow and red, never at green. */
  function icon(item, opts) {
    const o = opts || {};
    const calm = item.level === 'green';
    const name = ICONS[item.kind] || (calm ? 'clear-day' : 'overcast');
    const box = el('span', 'wcard-icon');
    const img = el('img');
    img.src = `/icons/weather/${name}.svg`;
    img.alt = '';
    img.draggable = false;
    box.append(img);
    if (o.danger === undefined ? !calm : o.danger) {
      const sign = el('span', 'wcard-sign');
      sign.setAttribute('role', 'img');
      sign.setAttribute('aria-label', word(o, 'danger'));
      sign.innerHTML = SIGN;
      box.append(sign);
    }
    return box;
  }

  /** "Furcaster: (picture) Laffie"; the name leads to their page. */
  function who(item, opts) {
    const o = opts || {};
    const line = el('span', 'wcard-who');
    line.append(el('span', null, word(o, o.official ? 'official' : 'by')));
    const name = el(item.author_page && !o.plain ? 'a' : 'span', 'wcard-name');
    if (name.tagName === 'A') name.href = item.author_page;
    if (item.author_icon) {
      const face = el('img', 'wcard-face');
      face.src = item.author_icon;
      face.alt = '';
      name.append(face);
    }
    name.append(document.createTextNode(item.author || ''));
    line.append(name);
    return line;
  }

  function time(item, opts) {
    const line = el('span', 'wcard-time');
    line.append(el('b'), el('span'));
    const draw = () => {
      const s = state(item, opts);
      line.firstChild.textContent = s.main;
      line.lastChild.textContent = s.rest;
      return s;
    };
    return { line, draw };
  }

  /* Everything on the page that counts down. One that left the page is
     forgotten; one that is over is taken off it. */
  const live = new Set();
  function watch(node, draw) {
    const step = () => {
      const s = draw();
      node.classList.toggle('is-pre', s.pre);
      return s;
    };
    step();
    live.add({ node, step });
    return node;
  }
  function tick() {
    for (const entry of [...live]) {
      const gone = !document.contains(entry.node);
      const over = !gone && entry.step().over && !entry.node.classList.contains('is-kept');
      if (gone || over) live.delete(entry);
      if (over) entry.node.remove();
    }
  }
  setInterval(tick, 15000);

  /** Its colour, and the ink that reads on it. */
  function paint(node, color) {
    const hex = /^#[0-9a-f]{6}$/i.test(color || '') ? color : '#f2b705';
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    node.style.setProperty('--c', hex);
    node.style.setProperty('--c-ink', r * 0.299 + g * 0.587 + b * 0.114 > 150 ? '#1b1f24' : '#fff');
  }

  /**
   * The card. opts: tag, lang, zone, official (DWD's), danger (the sign, by
   * the level when left out), keep (stays when it is over), plain (the name
   * is no link).
   */
  function card(item, opts) {
    const o = opts || {};
    const node = el(o.tag || 'article', `wcard is-${item.level || 'official'}${o.keep ? ' is-kept' : ''}`);
    paint(node, item.color);
    const body = el('span', 'wcard-body');
    const when = time(item, o);
    body.append(when.line, el('b', 'wcard-title', item.title));
    if (item.text) body.append(el('span', 'wcard-text', item.text));
    body.append(who(item, o));
    node.append(icon(item, o), body);
    return watch(node, when.draw);
  }

  /** The same in one line, for the front page and the widget. */
  function line(item, opts) {
    const o = opts || {};
    const node = el('span', `wline is-${item.level || 'official'}`);
    paint(node, item.color);
    const when = time(item, o);
    const words = el('span', 'wline-words');
    words.append(when.line, el('b', 'wcard-title', item.title), who(item, o));
    node.append(icon(item, o), words);
    return watch(node, when.draw);
  }

  return { card, line, icon, who, state, paint };
})();
