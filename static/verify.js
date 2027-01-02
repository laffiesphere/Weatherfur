/* The verified tick (2026-12-21, app/hub/verify.py).

   A small drawn check mark beside an event's name, in the text's own colour,
   on the event page's title, the front page's rows and its featured card.
   Hover, focus or tap shows what it means and links to the hub's record;
   Escape or a tap elsewhere closes it.

   Where the ticks come from: /api/v1/verified on this site. On the hub that
   is the hub's own records; on any other instance it is what the hub said
   about this very instance's address, and the link goes to the hub's page,
   never to one of this site's own. A rogue copy can draw a tick, but the
   hub's page behind it names the real address.

   The tick is added beside the names the pages already draw (by their
   /e/<slug> links), so overview.js and app.js need nothing of it.

   Also draws the public record page, /verify/<slug> (verify.html).
   Its own English and German words. ES2018. */
(function () {
  'use strict';

  const WORDS = {
    en: {
      label: 'Verified',
      here: 'Verified: run by the con\u2019s own staff. {by} checked on {date} that {domain} points here.',
      there: 'Verified: run by the con\u2019s own staff. {by} checked on {date} that {domain} points to {host}.',
      admin: 'Verified: run by the con\u2019s own staff. {by} confirmed this on {date}.',
      record: 'See the record',
      title: 'Verification',
      isVerified: '{name} is verified',
      notVerified: '{name} is not verified by {by}',
      unknown: '{by} lists no event at /e/{slug}',
      domain: 'Official website',
      method: 'How it was checked',
      first: 'Verified since',
      checked: 'Last checked',
      page: 'Its Weatherfur page',
      wellKnown: 'a file the con put on its website (/.well-known/weatherfur.json)',
      link: 'a link to it on the con\u2019s website',
      byAdmin: 'confirmed with the con by {by}',
      elsewhere: 'If the page that sent you here has another address than {host}, it is not the con\u2019s own.',
      meansYes: 'Verified means {by} checked that the con\u2019s official website points to this Weatherfur page, and checks it again every day.',
      meansNo: 'That does not make it fake: many fan-run pages are not verified. Verified means {by} checked that the con\u2019s official website points to the Weatherfur page.',
      organisers: 'Run a con? How to get the tick',
      loading: 'Reading the record\u2026',
      failed: 'The record could not be read. Try again in a moment.',
    },
    de: {
      label: 'Bestätigt',
      here: 'Bestätigt: betrieben vom Team der Con selbst. {by} hat am {date} geprüft, dass {domain} hierher verweist.',
      there: 'Bestätigt: betrieben vom Team der Con selbst. {by} hat am {date} geprüft, dass {domain} auf {host} verweist.',
      admin: 'Bestätigt: betrieben vom Team der Con selbst. {by} hat das am {date} bestätigt.',
      record: 'Zum Nachweis',
      title: 'Bestätigung',
      isVerified: '{name} ist bestätigt',
      notVerified: '{name} ist von {by} nicht bestätigt',
      unknown: '{by} führt kein Event unter /e/{slug}',
      domain: 'Offizielle Website',
      method: 'Wie geprüft wurde',
      first: 'Bestätigt seit',
      checked: 'Zuletzt geprüft',
      page: 'Die Weatherfur-Seite',
      wellKnown: 'eine Datei auf der Website der Con (/.well-known/weatherfur.json)',
      link: 'ein Link darauf auf der Website der Con',
      byAdmin: 'von {by} mit der Con abgeklärt',
      elsewhere: 'Hat die Seite, von der du kommst, eine andere Adresse als {host}, ist sie nicht die der Con.',
      meansYes: 'Bestätigt heißt: {by} hat geprüft, dass die offizielle Website der Con auf diese Weatherfur-Seite verweist, und prüft das jeden Tag neu.',
      meansNo: 'Das heißt nicht, dass sie gefälscht ist: Viele Fan-Seiten sind nicht bestätigt. Bestätigt heißt: {by} hat geprüft, dass die offizielle Website der Con auf die Weatherfur-Seite verweist.',
      organisers: 'Ihr veranstaltet eine Con? So bekommt ihr den Haken',
      loading: 'Der Nachweis wird gelesen\u2026',
      failed: 'Der Nachweis konnte nicht gelesen werden. Versuch es gleich noch einmal.',
    },
  };

  const lang = () => (window.EFW_I18N && EFW_I18N.getLang() === 'de' ? 'de' : 'en');
  function T(key, values) {
    const text = (WORDS[lang()] || WORDS.en)[key] || WORDS.en[key] || key;
    return text.replace(/\{(\w+)\}/g, (all, name) => (values && values[name] != null ? String(values[name]) : all));
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  /** "21 Dec 2026", a calendar day, never moved by the reader's time zone. */
  function day(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || '')) return '';
    return new Date(`${value}T12:00:00Z`).toLocaleDateString(lang() === 'de' ? 'de-DE' : 'en-GB', {
      day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
    });
  }

  function host(url) {
    try {
      return new URL(url).host;
    } catch (error) {
      return '';
    }
  }

  /** Only http(s) links, and only as text otherwise. */
  function safeHref(url) {
    return /^https:\/\//.test(url || '') || /^\/verify\/[a-z0-9-]+$/.test(url || '') ? url : '';
  }

  /** What the tick says. */
  function meaning(rec) {
    const values = { by: rec.checked_by || 'weatherfur.org', date: day(rec.last_checked || rec.first_verified), domain: rec.domain };
    if (rec.method === 'admin' || !rec.domain) return T('admin', values);
    const where = host(rec.instance_url);
    if (where && where !== location.host) return T('there', Object.assign(values, { host: where }));
    return T('here', values);
  }

  /* ------------------------------------------------------------ the tick */

  const MARK = 'M3.4 10.6c1.2.8 2.4 2.2 3.6 3.9.3.4.6.4.8 0 2-3.7 4.9-7.1 8.8-9.8';
  let made = 0;

  function svgMark() {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', MARK);
    svg.append(path);
    return svg;
  }

  let openOne = null;

  function close(box, focus) {
    if (!box) return;
    box.classList.remove('is-open');
    box.querySelector('.vf-tick').setAttribute('aria-expanded', 'false');
    box.querySelector('.vf-pop').hidden = true;
    if (focus) box.querySelector('.vf-tick').focus();
    if (openOne === box) openOne = null;
  }

  function open(box) {
    if (openOne && openOne !== box) close(openOne);
    const pop = box.querySelector('.vf-pop');
    const words = pop.querySelector('.vf-words');
    words.textContent = meaning(box.vfRecord); // the language may have changed
    pop.querySelector('a').textContent = T('record');
    box.querySelector('.vf-tick').setAttribute('aria-label', T('label'));
    pop.hidden = false;
    pop.style.left = '';
    box.classList.add('is-open');
    box.querySelector('.vf-tick').setAttribute('aria-expanded', 'true');
    box.openedAt = Date.now();
    openOne = box;
    // Kept on the screen on a narrow phone.
    const rect = pop.getBoundingClientRect();
    const over = rect.right - (document.documentElement.clientWidth - 8);
    if (over > 0) pop.style.left = `${-Math.min(over, rect.left - 8)}px`;
  }

  function tick(rec) {
    made += 1;
    const box = el('span', 'vf');
    box.vfRecord = rec;
    const button = el('button', 'vf-tick');
    button.type = 'button';
    button.setAttribute('aria-label', T('label'));
    button.setAttribute('aria-expanded', 'false');
    const id = `vf-pop-${made}`;
    button.setAttribute('aria-describedby', id);
    button.append(svgMark());
    const pop = el('span', 'vf-pop');
    pop.id = id;
    pop.setAttribute('role', 'tooltip');
    pop.hidden = true;
    pop.append(el('span', 'vf-words', meaning(rec)));
    const link = el('a', null, T('record'));
    link.href = safeHref(rec.verify_url) || `/verify/${rec.slug}`;
    pop.append(' ', link);
    box.append(button, pop);

    let leave = 0;
    const isMouse = (event) => !event.pointerType || event.pointerType === 'mouse';
    box.addEventListener('pointerenter', (event) => {
      if (!isMouse(event)) return;
      clearTimeout(leave);
      open(box);
    });
    box.addEventListener('pointerleave', (event) => {
      if (!isMouse(event)) return;
      leave = setTimeout(() => { if (!box.contains(document.activeElement)) close(box); }, 180);
    });
    button.addEventListener('focus', () => open(box));
    box.addEventListener('focusout', (event) => {
      if (!box.contains(event.relatedTarget)) close(box);
    });
    // A tap opens it (the focus may have opened it a moment ago); a second
    // tap closes it. The row's own link underneath never gets the click.
    button.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      if (box.classList.contains('is-open') && Date.now() - (box.openedAt || 0) > 400) close(box);
      else open(box);
    });
    pop.addEventListener('click', (event) => event.stopPropagation());
    return box;
  }

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && openOne) close(openOne, true);
  });
  document.addEventListener('click', (event) => {
    if (openOne && !openOne.contains(event.target)) close(openOne);
  });

  /* ------------------------------------------------------------ where the ticks go */

  let verified = null;
  const JOIN = '\u2060';

  function slugOf(href) {
    const found = /^\/e\/([a-z0-9][a-z0-9-]*)\/?$/.exec(href || '');
    return found ? found[1] : '';
  }

  function decorate() {
    if (!verified) return;
    // The event page: beside its title, outside it (app.js sets the title's text).
    const title = document.getElementById('title');
    const page = /^\/e\/([a-z0-9][a-z0-9-]*)/.exec(location.pathname);
    if (title && page && verified[page[1]] && !(title.nextElementSibling && title.nextElementSibling.classList.contains('vf'))) {
      title.after(tick(verified[page[1]]));
    }
    // The front page: the featured card's name and every row's.
    for (const link of document.querySelectorAll('.feat-title a[href^="/e/"], .ov-row-title a[href^="/e/"]')) {
      const slug = slugOf(link.getAttribute('href'));
      const rec = slug && verified[slug];
      const next = link.nextElementSibling;
      if (next && next.classList.contains('vf')) {
        if (!rec || next.vfRecord.slug !== slug) next.remove();
        else continue;
      }
      if (!rec) continue;
      // The mark stays with the name's last word: in a flex row the name
      // and the mark become one item (the link itself is kept, so the
      // page's own references to it hold), and a word joiner forbids a
      // line break between them.
      const holder = link.parentNode;
      if (!holder.classList.contains('vf-name') && getComputedStyle(holder).display.indexOf('flex') >= 0) {
        const name = el('span', 'vf-name');
        link.before(name);
        name.append(link);
      }
      link.after(JOIN, tick(rec));
    }
  }

  let queued = false;
  function soon() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      decorate();
    });
  }

  function startTicks() {
    fetch('/api/v1/verified')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data || !data.events) return;
        verified = {};
        for (const slug of Object.keys(data.events)) {
          const rec = data.events[slug];
          if (rec && rec.verified === true) verified[slug] = Object.assign({ slug, checked_by: data.checked_by }, rec);
        }
        if (!Object.keys(verified).length) return;
        decorate();
        new MutationObserver(soon).observe(document.body, { childList: true, subtree: true });
      })
      .catch(() => {});
  }

  /* ------------------------------------------------------------ the record page */

  function fact(list, label, value) {
    if (!value) return;
    list.append(el('dt', null, label));
    const dd = el('dd');
    if (value.nodeType) dd.append(value);
    else dd.textContent = value;
    list.append(dd);
  }

  function linkTo(url, text) {
    if (!safeHref(url)) return el('span', null, text || url);
    const a = el('a', null, text || url);
    a.href = url;
    a.rel = 'noopener noreferrer';
    return a;
  }

  let record = null;

  function drawRecord() {
    const host_ = document.getElementById('vf-record');
    document.title = `${T('title')} – Weatherfur`;
    const heading = document.getElementById('vf-title');
    if (heading) heading.textContent = T('title');
    if (!record) return;
    host_.innerHTML = '';
    const by = record.checked_by || 'weatherfur.org';
    const name = record.name || record.slug;
    const head = el('h2', 'vf-head');
    if (record.verified) {
      const mark = el('span', 'vf-big');
      mark.append(svgMark());
      head.append(mark, document.createTextNode(T('isVerified', { name })));
    } else {
      head.textContent = record.listed === false ? T('unknown', { by, slug: record.slug }) : T('notVerified', { name, by });
    }
    host_.append(head);
    if (record.verified) {
      const list = el('dl', 'vf-facts');
      fact(list, T('domain'), record.domain ? linkTo(`https://${record.domain}/`, record.domain) : '');
      fact(list, T('method'), record.method === 'well-known' ? T('wellKnown') : record.method === 'link' ? T('link') : T('byAdmin', { by }));
      fact(list, T('first'), day(record.first_verified));
      fact(list, T('checked'), day(record.last_checked));
      fact(list, T('page'), record.event_url ? linkTo(record.event_url) : '');
      host_.append(list);
      host_.append(el('p', null, T('meansYes', { by })));
      const where = host(record.instance_url);
      if (where) host_.append(el('p', 'vf-warn', T('elsewhere', { host: where })));
    } else {
      host_.append(el('p', null, T('meansNo', { by })));
      if (record.event_url) {
        const line = el('p');
        line.append(linkTo(record.event_url));
        host_.append(line);
      }
    }
    const more = el('p', 'vf-more');
    const guide = el('a', null, T('organisers'));
    guide.href = `/guide#${lang() === 'de' ? 'de-verified' : 'en-verified'}`;
    more.append(guide);
    host_.append(more);
  }

  function startPage() {
    const found = /^\/verify\/([a-z0-9][a-z0-9-]*)\/?$/.exec(location.pathname);
    const box = document.getElementById('vf-record');
    if (!box) return;
    box.textContent = T('loading');
    drawRecord();
    document.addEventListener('fw:lang', drawRecord);
    if (!found) {
      box.textContent = T('failed');
      return;
    }
    fetch(`/api/v1/verify/${found[1]}`)
      .then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      })
      .then((data) => {
        record = data;
        drawRecord();
      })
      .catch(() => {
        box.textContent = T('failed');
      });
  }

  function start() {
    if (document.body.classList.contains('vf-page')) startPage();
    else startTicks();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
