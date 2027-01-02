/* A forecast in a person's own words (app/desk/forecasts.py, 2026-12-26): the
   headline and the text, and under it who wrote it, with their picture, and
   which day it is about (the credit last: 2026-12-27, the owner). Used by the
   event page and, as a preview, by the furcaster desk.

   Long texts show their first lines and open with a tap, so the scores keep
   the first screen. The words are shown as written, in whatever language.
   The faces overlap when several signed it; on the event page they are one
   button that shows their cards (askcard.js). With i18n.js it speaks its
   language. ES2018. */
const FW_FORECAST = (() => {
  'use strict';

  const WORDS = {
    en: { by: 'Forecast by', whole: 'The whole event', more: 'Read more', less: 'Show less', ask: 'Ask us', written: 'written {t}' },
    de: { by: 'Vorhersage von', whole: 'Das ganze Event', more: 'Weiterlesen', less: 'Weniger', ask: 'Frag uns', written: 'geschrieben {t}' },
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

  /** Who says so, with their picture. A contact of the
      event among them is asked here, not named in a line of their own. */
  function who(item, opts) {
    const line = FW_ASK.people(item.authors || [], opts.plain ? null : { contacts: opts.contacts });
    line.classList.add('fcast-who');
    line.prepend(el('span', 'fcast-by', word(opts, 'by')));
    const asked = (opts.contacts || []).some((c) => (item.authors || []).some((a) => a.name === c.name));
    if (asked && !opts.plain) line.append(el('span', 'fcast-ask', word(opts, 'ask')));
    return line;
  }

  /** The day and when it was written. */
  function about(item, o) {
    const parts = [el('span', 'fcast-day', dayName(item.day, o))];
    if (item.updated) parts.push(el('span', 'fcast-when', written(item.updated, o)));
    return parts;
  }

  /** Headline and text of one forecast, into its host; folded unless o.open. */
  function fill(host, item, o) {
    const text = el('p', 'fcast-text', item.text);
    host.append(el('h3', 'fcast-title', item.title), text);
    if (o.open) return;

    const more = el('button', 'fcast-more');
    more.type = 'button';
    const set = (open) => {
      host.classList.toggle('is-folded', !open);
      more.textContent = word(o, open ? 'less' : 'more');
      more.setAttribute('aria-expanded', open ? 'true' : 'false');
    };
    more.addEventListener('click', () => {
      const open = host.classList.contains('is-folded');
      set(open);
      if (o.onToggle) o.onToggle(item, open);
    });
    set(Boolean(o.isOpen && o.isOpen(item)));
    host.append(more);
    // The button only where lines are really hidden; the width decides, so
    // again whenever it changes.
    if (window.ResizeObserver) {
      new ResizeObserver(() => {
        if (host.classList.contains('is-folded')) more.hidden = text.scrollHeight <= text.clientHeight + 1;
      }).observe(text);
    }
  }

  /** One card for the forecasts the same people signed: their names stand
      once, under all of them. */
  function signed(items, o) {
    const node = el('article', 'fcast');
    const credit = el('footer', 'fcast-head fcast-credit');
    credit.append(who(items[0], o));
    if (items.length === 1) {
      fill(node, items[0], o);
      const line = el('p', 'fcast-about');
      line.append(...about(items[0], o));
      credit.append(line);
      node.append(credit);
      return node;
    }
    for (const item of items) {
      const part = el('section', 'fcast-part');
      const line = el('p', 'fcast-head');
      line.append(...about(item, o));
      part.append(line);
      fill(part, item, o);
      node.append(part);
    }
    node.append(credit);
    return node;
  }

  /** opts: lang, plain (no button), contacts (for the cards), open (the whole
      text, no fold), isOpen(item) (unfolded already) and onToggle(item, open),
      to keep it so over a redraw. */
  const card = (item, opts) => signed([item], opts || {});

  /** All forecasts of an event, a card for each set of authors. */
  function cards(list, opts) {
    const groups = new Map();
    for (const item of list) {
      const key = JSON.stringify((item.authors || []).map((a) => a.name).sort());
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    return [...groups.values()].map((items) => signed(items, opts || {}));
  }

  return { card, cards, dayName };
})();
