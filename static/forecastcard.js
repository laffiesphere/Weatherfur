/* A forecast in a person's own words (app/forecasts.py, 2026-12-26): their
   picture and name, which day it is about, the headline and the text. Used
   by the event page and, as a preview, by the furcaster desk.

   Long texts show their first lines and open with a tap, so the scores keep
   the first screen. The words are shown as written, in whatever language.
   Needs no other script: with i18n.js it speaks its language. ES2018. */
const FW_FORECAST = (() => {
  'use strict';

  const WORDS = {
    en: { by: 'Forecast by', whole: 'The whole event', more: 'Read more', less: 'Show less', written: 'written {t}' },
    de: { by: 'Vorhersage von', whole: 'Das ganze Event', more: 'Weiterlesen', less: 'Weniger', written: 'geschrieben {t}' },
  };

  const i18n = () => (typeof EFW_I18N === 'undefined' ? null : EFW_I18N);
  const langOf = (opts) => opts.lang || (i18n() ? i18n().getLang() : 'en');
  const word = (opts, key) => (WORDS[langOf(opts)] || WORDS.en)[key];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /** "Saturday, 2 January": a date of the event, never moved by a time zone. */
  function dayName(day, opts) {
    if (!day) return word(opts, 'whole');
    return new Date(`${day}T12:00:00Z`).toLocaleDateString(langOf(opts) === 'de' ? 'de-DE' : 'en-GB',
      { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
  }

  function written(at, opts) {
    const extra = { weekday: 'short', day: 'numeric', month: 'short' };
    const t = i18n()
      ? i18n().dateTime(at, extra)
      : new Date(at).toLocaleString('en-GB', Object.assign({ hour: '2-digit', minute: '2-digit' }, extra));
    return word(opts, 'written').replace('{t}', t);
  }

  /** Who says so, first and large: it is their forecast. */
  function who(item, opts) {
    const line = el(item.author_page && !opts.plain ? 'a' : 'span', 'fcast-who');
    if (line.tagName === 'A') line.href = item.author_page;
    line.append(el('span', 'fcast-by', word(opts, 'by')));
    if (item.author_icon) {
      const face = el('img', 'fcast-face');
      face.src = item.author_icon;
      face.alt = '';
      line.append(face);
    }
    line.append(el('b', null, item.author || ''));
    return line;
  }

  /** opts: lang, plain (no link), open (the whole text, no fold), isOpen
      (unfolded already) and onToggle(open), to keep it so over a redraw. */
  function card(item, opts) {
    const o = opts || {};
    const node = el('article', 'fcast');
    const head = el('header', 'fcast-head');
    head.append(who(item, o), el('span', 'fcast-day', dayName(item.day, o)));
    if (item.updated) head.append(el('span', 'fcast-when', written(item.updated, o)));
    const text = el('p', 'fcast-text', item.text);
    node.append(head, el('h3', 'fcast-title', item.title), text);
    if (o.open) return node;

    const more = el('button', 'fcast-more');
    more.type = 'button';
    const set = (open) => {
      node.classList.toggle('is-folded', !open);
      more.textContent = word(o, open ? 'less' : 'more');
      more.setAttribute('aria-expanded', open ? 'true' : 'false');
    };
    more.addEventListener('click', () => {
      const open = node.classList.contains('is-folded');
      set(open);
      if (o.onToggle) o.onToggle(open);
    });
    set(Boolean(o.isOpen));
    node.append(more);
    // The button only where lines are really hidden; the width decides, so
    // again whenever it changes.
    if (window.ResizeObserver) {
      new ResizeObserver(() => {
        if (node.classList.contains('is-folded')) more.hidden = text.scrollHeight <= text.clientHeight + 1;
      }).observe(text);
    }
    return node;
  }

  return { card, dayName };
})();
