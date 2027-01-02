/* The furcasters behind something, and how to ask them (2026-12-26).

     people    their faces, overlapping, and their names; with options it is a
               button that opens the cards
     open      the cards themselves (furcards.js) under "Ask us about it", each
               with the contact they prefer, else all their links
     contacts  the line on the event page: whom to ask (app/desk/contacts.py)

   Needs i18n.js only for the cards; the desk uses people alone. ES2018. */
const FW_ASK = (() => {
  'use strict';

  const WORDS = {
    en: { ask: 'Ask us about it', close: 'Close', and: 'and', line: 'Weather questions? Ask', onsite: 'On site at this event', remote: 'Not on site, but happy to help', via: 'Ask via {t}', copy: 'Copy', copied: 'Copied' },
    de: { ask: 'Frag uns dazu', close: 'Schließen', and: 'und', line: 'Fragen zum Wetter? Frag', onsite: 'Bei diesem Event vor Ort', remote: 'Nicht vor Ort, hilft aber gern', via: 'Über {t} fragen', copy: 'Kopieren', copied: 'Kopiert' },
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

  /* ---------- the cards ---------- */

  let known = null; // the furcasters with a card, fetched once when first asked for
  let dialog = null;

  function link(label, href, className) {
    const a = el('a', className, label);
    a.href = href;
    if (/^https/.test(href)) a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  /** How they like to be asked: a link or an address is a button, a name to
      look for (Discord) can be copied. */
  function preferred(contact) {
    const row = el('p', 'ask-links');
    const to = contact.to;
    if (/^https?:\/\/\S+$/.test(to)) row.append(link(word('via', contact.how), to, 'press is-primary'));
    else if (/^[^\s@/:?&]+@[^\s@/:?&]+\.[^\s@/:?&]+$/.test(to)) row.append(link(word('via', contact.how), `mailto:${to}`, 'press is-primary'));
    else {
      row.append(el('span', 'ask-to', `${contact.how}: `));
      row.lastChild.append(el('b', null, to));
      if (navigator.clipboard) {
        const copy = el('button', 'press is-small', word('copy'));
        copy.type = 'button';
        copy.addEventListener('click', () => navigator.clipboard.writeText(to).then(() => { copy.textContent = word('copied'); }, () => {}));
        row.append(copy);
      }
    }
    return row;
  }

  function one(person, who, contacts) {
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
    const here = (contacts || []).find((c) => c.name === person.name);
    if (here) box.append(el('p', `ask-here${here.onsite ? ' is-onsite' : ''}`, word(here.onsite ? 'onsite' : 'remote')));
    const contact = (who && who.contact) || {};
    const links = ((who && who.links) || []).filter((l) => /^https?:\/\//.test(l.url || ''));
    if (contact.to) box.append(preferred(contact));
    else if (links.length) {
      const row = el('p', 'ask-links');
      row.append(...links.map((l) => link(l.label, l.url, 'press is-small')));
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
    for (const person of list) row.append(one(person, (known || []).find((w) => w.name === person.name), opts && opts.contacts));
    dialog.setAttribute('aria-labelledby', title.id);
    dialog.replaceChildren(head, row);
    FW_FURCARD.foil(row);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }

  /** "Weather questions? Ask Laffie and Nightpaw"; nobody hides the line. */
  function contacts(host, list) {
    host.hidden = !list.length;
    host.replaceChildren();
    if (list.length) host.append(el('span', null, word('line')), people(list, { contacts: list }));
  }

  return { people, open, contacts };
})();
