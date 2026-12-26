/* The furcasters behind something, and how to ask them (2026-12-26).

     people  their faces, overlapping, and their names; with options it is a
             button that opens the cards
     open    the cards themselves (furcards.js) under "Ask us about it", with
             each one's links and when they are at this event
     duty    the line on the event page: who is there now, or comes next
             (app/duties.py)

   Needs i18n.js only for the cards; the desk uses people alone. ES2018. */
const FW_ASK = (() => {
  'use strict';

  const WORDS = {
    en: { ask: 'Ask us about it', close: 'Close', now: 'Here now', next: 'Here from {t}', until: 'until {t}', and: 'and', there: 'At this event' },
    de: { ask: 'Frag uns dazu', close: 'Schließen', now: 'Gerade hier', next: 'Hier ab {t}', until: 'bis {t}', and: 'und', there: 'Bei diesem Event' },
  };
  const i18n = () => (typeof EFW_I18N === 'undefined' ? null : EFW_I18N);
  const word = (key, t) => (WORDS[i18n() ? i18n().getLang() : 'en'] || WORDS.en)[key].replace('{t}', t || '');

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /** "Laffie, Nightpaw and Rainfox". */
  function namesOf(list) {
    const names = list.map((p) => p.name);
    return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} ${word('and')} ${names[names.length - 1]}`;
  }

  /** A face; without a picture the first letter. */
  function face(person) {
    if (!person.icon) return el('span', 'ask-face is-letter', (person.name || '?').slice(0, 1).toUpperCase());
    const img = el('img', 'ask-face');
    img.src = person.icon;
    img.alt = '';
    return img;
  }

  /** opts null: only to look at. */
  function people(list, opts) {
    const line = el(opts ? 'button' : 'span', 'ask-people');
    const faces = el('span', 'ask-faces');
    faces.setAttribute('aria-hidden', 'true');
    faces.append(...list.map(face));
    line.append(faces, el('b', null, namesOf(list)));
    if (opts) {
      line.type = 'button';
      line.title = word('ask');
      line.setAttribute('aria-haspopup', 'dialog');
      line.addEventListener('click', () => open(list, opts));
    }
    return line;
  }

  /* ---------- times, on the event's clock (i18n.js knows its zone) ---------- */

  const dayOf = (at) => i18n().dateOnly(at, { year: 'numeric' });
  /** With the day, unless it is the same as `near`'s; with the date when a
      weekday alone could be another week's. */
  const long = (at) => i18n().dateTime(at, new Date(at) - Date.now() < 5 * 86400000
    ? { weekday: 'short' } : { weekday: 'short', day: 'numeric', month: 'short' });
  const clock = (at, near) => (dayOf(at) === dayOf(near) ? i18n().time(at) : long(at));

  /** "Sat 10:00 until 18:00, Info desk". */
  function span(d) {
    return `${long(d.start)} ${word('until', clock(d.end, d.start))}${d.place ? `, ${d.place}` : ''}`;
  }

  /* ---------- the cards ---------- */

  let known = null; // the furcasters with a card, fetched once when first asked for
  let dialog = null;

  function one(person, who, duties) {
    const box = el('section', 'ask-one');
    if (who) {
      const place = el('div', 'ask-card');
      place.append(FW_FURCARD.card(Number(who.number) || 1, 1, who));
      box.append(place);
    } else {
      const plain = el('p', 'ask-plain');
      plain.append(face(person), el('b', null, person.name));
      box.append(plain);
    }
    const mine = (duties || []).filter((d) => d.who.some((p) => p.name === person.name));
    if (mine.length) {
      const list = el('ul', 'ask-times');
      for (const d of mine) list.append(el('li', d.active ? 'is-now' : '', d.active
        ? `${word('now')}, ${word('until', clock(d.end, new Date()))}${d.place ? `, ${d.place}` : ''}` : span(d)));
      box.append(el('h3', null, word('there')), list);
    }
    const links = ((who && who.links) || []).filter((link) => /^https?:\/\//.test(link.url || ''));
    if (links.length) {
      const row = el('p', 'ask-links');
      for (const link of links) {
        const a = el('a', 'press is-small', link.label);
        a.href = link.url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        row.append(a);
      }
      box.append(row);
    }
    return box;
  }

  async function open(list, opts) {
    if (!dialog) {
      dialog = el('dialog', 'ask-dialog');
      // A press beside the cards closes it, as Escape does.
      dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });
      document.body.append(dialog);
    }
    if (!known) {
      const found = await FW_FURCARD.load();
      if (found.length) known = found;
    }
    const head = el('header', 'ask-head');
    const title = el('h2', null, word('ask'));
    title.id = 'ask-title';
    const close = el('button', 'press is-small', word('close'));
    close.type = 'button';
    close.addEventListener('click', () => dialog.close());
    head.append(title, close);
    const row = el('div', 'ask-row');
    for (const person of list) row.append(one(person, (known || []).find((w) => w.name === person.name), opts && opts.duties));
    dialog.setAttribute('aria-labelledby', title.id);
    dialog.replaceChildren(head, row);
    FW_FURCARD.foil(row);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }

  /** Everyone there now, else whoever comes next; nothing hides the line. */
  function duty(host, duties) {
    const now = duties.filter((d) => d.active);
    const shown = now.length ? now : duties.slice(0, 1);
    host.hidden = !shown.length;
    host.replaceChildren();
    if (!shown.length) return;
    const list = [];
    for (const d of shown) for (const p of d.who) if (!list.some((q) => q.name === p.name)) list.push(p);
    const said = now.length ? word('now') : word('next', clock(shown[0].start, new Date()));
    // One place and end to tell only when it is one assignment.
    const rest = shown.length > 1 ? '' : [now.length ? word('until', clock(shown[0].end, new Date())) : '', shown[0].place].filter(Boolean).join(', ');
    host.append(el('span', `ask-when${now.length ? ' is-now' : ''}`, said), people(list, { duties }));
    if (rest) host.append(el('span', 'ask-rest', rest));
  }

  return { people, open, duty };
})();
