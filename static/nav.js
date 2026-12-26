/* The one top bar of every page (2026-11-23).

   The user found the bar confusing: every page had its own set of links,
   so what you could reach depended on where you were. Now every page shows
   the same entries in the same order, all of them clickable:

     Events (a menu: all events, then each one) | How it works | Furcasters
     | Climate | For organisers (a menu) | Staff (a menu, home network only)

   Climate (2026-11-28) gets a Climate tab in the event page's tab row, to
   that event's card. It is no longer orange (2026-12-21): the index owns
   its orange (theme.css, colour roles).

   The weather guide left the bar on 2026-11-28 (the user): it is now the
   "Description of the site", the first entry under For organisers.

   Staff holds the admin and the furcaster desk; the server says whether to
   show it (/api/nav, auth.admin_reachable). What a page had of its own stays
   with it: the event page's Forecast, Rain radar and Model maps become a tab
   row under its title (they still carry data-page-link, app.js drives them),
   and links with an id (the furcaster's event) stay
   as extra entries at the end.

   On a phone the entries go into a side panel from the left behind a menu
   button, every group open (picked 2026-11-24: menus per group, drawer
   from the left). ES2018. */
(function () {
  'use strict';

  const STRINGS = {
    en: {
      events: 'Events', allEvents: 'All events', how: 'How it works', guide: 'Description of the site',
      furcasters: 'Furcasters', organisers: 'For organisers', widget: 'Widget for your site',
      api: 'WeatherFur API', display: 'Info kiosk', addEvent: 'Add your event', join: 'Join the project', discord: 'Ideas? Discord', staff: 'Staff',
      admin: 'Admin', desk: 'Furcaster desk', staffNote: 'Only on the home network',
      menu: 'Menu', close: 'Close', live: 'Live now', sample: 'Sample', thisPage: 'This page',
      forecast: 'Forecast', radar: 'Rain radar', maps: 'Model maps',
      conventions: 'Conventions', otherEvents: 'Events', climate: 'Climate',
    },
    de: {
      events: 'Events', allEvents: 'Alle Events', how: 'So funktioniert es', guide: 'Beschreibung der Seite',
      furcasters: 'Furcaster', organisers: 'Für Veranstalter', widget: 'Widget für deine Seite',
      api: 'WeatherFur API', display: 'Info-Kiosk', addEvent: 'Event eintragen', join: 'Beim Projekt mitmachen', discord: 'Ideen? Discord', staff: 'Team',
      admin: 'Admin', desk: 'Furcaster-Pult', staffNote: 'Nur im Heimnetz',
      menu: 'Menü', close: 'Schließen', live: 'Läuft gerade', sample: 'Beispiel', thisPage: 'Diese Seite',
      forecast: 'Vorhersage', radar: 'Regenradar', maps: 'Modellkarten',
      conventions: 'Conventions', otherEvents: 'Events', climate: 'Klima',
    },
  };

  function lang() {
    try {
      if (window.EFW_I18N && EFW_I18N.getLang) return EFW_I18N.getLang() === 'de' ? 'de' : 'en';
    } catch (error) { /* fall through */ }
    return (document.documentElement.lang || 'en').slice(0, 2) === 'de' ? 'de' : 'en';
  }
  const S = (key) => (STRINGS[lang()] || STRINGS.en)[key] || STRINGS.en[key] || key;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  const path = location.pathname.replace(/\/+$/, '') || '/';
  const onHome = path === '/';

  /* ---------- what the bar lists ---------- */

  /** The guide holds both languages; its sections are named en-… / de-…. */
  function guideLang() {
    return lang() === 'de' ? 'de' : 'en';
  }

  function groups(data) {
    const events = (data && data.events) || [];
    const list = [
      {
        key: 'events',
        label: S('events'),
        items: [{ label: S('allEvents'), href: onHome ? '#events' : '/#events', strong: true }].concat(
          byKind(events)
        ),
      },
      // "How it works" lives on the guide only (the front page's part is off
      // since 2026-12-13). Furcasters leads to who they are (/furcasters);
      // how their warnings work stays in the guide, linked from that page.
      { key: 'how', label: S('how'), href: `/guide#${guideLang()}-how`, current: false },
      { key: 'furcasters', label: S('furcasters'), href: '/furcasters', current: path === '/furcasters' },
      { key: 'climate', label: S('climate'), href: '/climate', climate: true, current: path === '/climate' },
      {
        key: 'organisers',
        label: S('organisers'),
        items: [
          { label: S('addEvent'), href: '/add-event', current: path === '/add-event' },
          { label: S('guide'), href: '/guide', current: path === '/guide' },
          { label: S('widget'), href: '/widget', current: path === '/widget' },
          // Gone while the admin has the WeatherFur API off (app/switches.py).
          ...(data && data.api === false ? [] : [{ label: S('api'), href: '/api-docs', current: path === '/api-docs' || path === '/docs' }]),
          { label: S('display'), href: '/display' },
          { label: S('join'), href: onHome ? '#run' : '/#run' },
        ].concat(discordUrl(data) ? [{ label: S('discord'), href: discordUrl(data), external: true }] : []),
      },
    ];
    if (data && data.staff) {
      list.push({
        key: 'staff',
        label: S('staff'),
        staff: true,
        items: [
          { label: S('admin'), href: '/admin', current: path === '/admin' },
          { label: S('desk'), href: '/furcaster', current: path === '/furcaster' },
          { note: S('staffNote') },
        ],
      });
    }
    return list;
  }

  /** Conventions first, then the dances, furwalks and meets, each under
   *  its own small heading and each by date (2026-11-25). */
  function byKind(events) {
    const entry = (e) => ({
      label: e.name,
      href: e.href,
      note: e.live ? S('live') : shortDate(e.start, e.end),
      live: e.live,
      current: path === e.href || path.indexOf(`${e.href}/`) === 0,
    });
    const byDate = (a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : 0);
    const cons = events.filter((e) => e.tier === 'convention').sort(byDate);
    const rest = events.filter((e) => e.tier !== 'convention').sort(byDate);
    let out = [];
    if (cons.length) out = out.concat([{ head: S('conventions') }], cons.map(entry));
    if (rest.length) out = out.concat([{ head: S('otherEvents') }], rest.map(entry));
    return out;
  }

  function shortDate(start, end) {
    try {
      const a = new Date(start);
      const b = new Date(new Date(end).getTime() - 1);
      const loc = lang() === 'de' ? 'de-DE' : 'en-GB';
      const day = { day: 'numeric', month: 'short' };
      if (a.toDateString() === b.toDateString()) return a.toLocaleDateString(loc, day);
      return `${a.toLocaleDateString(loc, { day: 'numeric' })} – ${b.toLocaleDateString(loc, day)}`;
    } catch (error) {
      return '';
    }
  }

  /* ---------- drawing ---------- */

  function link(item, className) {
    if (item.head) return el('p', 'nav-sub', item.head);
    if (!item.href) return el('p', `${className} is-note`, item.note || '');
    const a = el('a', className);
    a.href = item.href;
    const name = el('span', 'nav-name', item.label);
    a.append(name);
    if (item.live) a.prepend(el('i', 'nav-live'));
    if (item.note) a.append(el('span', 'nav-note', item.note));
    if (item.strong) a.classList.add('is-strong');
    if (item.climate) a.classList.add('is-climate');
    if (item.external) {
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
    }
    if (item.current) {
      a.classList.add('active');
      a.setAttribute('aria-current', 'page');
    }
    return a;
  }

  let openMenu = null;
  function closeMenus() {
    if (!openMenu) return;
    openMenu.button.setAttribute('aria-expanded', 'false');
    openMenu.panel.hidden = true;
    openMenu = null;
  }

  function menu(group) {
    const wrap = el('div', `nav-menu${group.staff ? ' is-staff' : ''}`);
    const button = el('button', 'nav-top');
    button.type = 'button';
    button.setAttribute('aria-expanded', 'false');
    button.append(el('span', null, group.label));
    const caret = el('span', 'nav-caret');
    caret.setAttribute('aria-hidden', 'true');
    button.append(caret);
    if (group.items.some((i) => i.current)) button.classList.add('active');
    const panel = el('div', 'nav-panel');
    panel.hidden = true;
    for (const item of group.items) panel.append(link(item, 'nav-item'));
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      const was = openMenu && openMenu.button === button;
      closeMenus();
      if (was) return;
      button.setAttribute('aria-expanded', 'true');
      panel.hidden = false;
      openMenu = { button, panel };
    });
    // A link to a part of this page (All events, #events) leaves the page
    // where it is: the menu closes behind it.
    panel.addEventListener('click', (event) => { if (event.target.closest('a')) closeMenus(); });
    wrap.append(button, panel);
    return wrap;
  }

  /** A group as a heading and its entries: the drawer and the big panel. */
  function column(group) {
    const box = el('section', `nav-group${group.staff ? ' is-staff' : ''}`);
    if (group.items) {
      box.append(el('p', 'nav-group-head', group.label));
      for (const item of group.items) box.append(link(item, 'nav-item'));
    } else {
      const a = link(group, `nav-item is-lone${group.support ? ' is-support' : ''}`);
      if (group.support) {
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
      }
      box.append(a);
    }
    return box;
  }

  function drawer(list, extras) {
    const side = 'left'; // picked 2026-11-24
    const shade = el('div', 'nav-shade');
    shade.hidden = true;
    const box = el('aside', `nav-drawer is-${side}`);
    box.setAttribute('aria-label', S('menu'));
    box.hidden = true;
    const head = el('div', 'nav-drawer-head');
    const brand = document.querySelector('.topbar .brand');
    if (brand) head.append(brand.cloneNode(true));
    const close = el('button', 'nav-close');
    close.type = 'button';
    close.setAttribute('aria-label', S('close'));
    close.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
    head.append(close);
    box.append(head);
    const body = el('nav', 'nav-drawer-body');
    for (const group of list) body.append(column(group));
    // The page's own links, copied fresh on every opening: their scripts
    // may have filled them in since (the furcaster's event, say).
    const own = el('section', 'nav-group');
    const fillOwn = () => {
      own.innerHTML = '';
      const shown = extras.filter((node) => !node.hidden);
      own.hidden = !shown.length;
      if (!shown.length) return;
      own.append(el('p', 'nav-group-head', S('thisPage')));
      for (const node of shown) {
        const copy = node.cloneNode(true);
        copy.removeAttribute('id');
        copy.className = 'nav-item';
        own.append(copy);
      }
    };
    body.append(own);
    box.append(body);
    const open = (yes) => {
      if (yes) fillOwn();
      shade.hidden = !yes;
      box.hidden = !yes;
      document.documentElement.classList.toggle('nav-open', yes);
      toggle.setAttribute('aria-expanded', yes ? 'true' : 'false');
      if (yes) close.focus();
      else toggle.focus();
    };
    const toggle = el('button', 'nav-burger');
    toggle.type = 'button';
    toggle.setAttribute('aria-label', S('menu'));
    toggle.setAttribute('aria-expanded', 'false');
    toggle.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>';
    toggle.addEventListener('click', () => open(true));
    close.addEventListener('click', () => open(false));
    shade.addEventListener('click', () => open(false));
    body.addEventListener('click', (event) => { if (event.target.closest('a')) open(false); });
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !box.hidden) open(false); });
    document.body.append(shade, box);
    return toggle;
  }

  /* ---------- the event page's own tabs ---------- */

  function moveEventTabs(nav) {
    const tabs = Array.prototype.slice.call(nav.querySelectorAll('[data-page-link]'));
    if (!tabs.length) return;
    const row = el('nav', 'site-nav ev-tabs');
    row.setAttribute('aria-label', S('thisPage'));
    for (const tab of tabs) row.append(tab);
    const display = nav.querySelector('#display-link');
    if (display) row.append(display);
    // The event's own climate, on the climate page (2026-11-28).
    const slug = (path.match(/^\/e\/([a-z0-9-]+)/) || [])[1];
    if (slug) {
      const climate = el('a', 'is-climate', S('climate'));
      climate.href = `/climate#${slug}`;
      row.append(climate);
    }
    // Inside the event's header, under its name, in the page's column.
    const tabRow = document.getElementById('ev-tabrow');
    const header = document.querySelector('.ev-header');
    if (tabRow) tabRow.prepend(row);
    else if (header) header.append(row);
    else document.querySelector('.topbar').after(row);
  }

  /* ---------- build ---------- */

  function build(data) {
    const bar = document.querySelector('.topbar .topbar-inner');
    if (!bar || bar.dataset.unified) return;
    bar.dataset.unified = '1';
    const old = bar.querySelector('.site-nav');
    moveEventTabs(old || el('nav'));
    // A page's own links with an id stay (its scripts look them up).
    const extras = old ? Array.prototype.slice.call(old.querySelectorAll('a[id]')).filter((a) => !a.dataset.pageLink && a.id !== 'display-link') : [];
    const list = groups(data);
    const nav = el('nav', 'site-nav nav-unified');
    nav.setAttribute('aria-label', 'Pages');
    for (const group of list) {
      if (group.items) nav.append(menu(group));
      else nav.append(link(group, 'nav-top is-link'));
    }
    for (const node of extras) {
      node.classList.add('nav-top', 'is-link', 'is-own');
      nav.append(node);
    }
    if (old) old.replaceWith(nav);
    else bar.insertBefore(nav, bar.querySelector('.topbar-end'));
    const end = bar.querySelector('.topbar-end') || bar;
    // The same "Support the project!" on every page, where the page has none.
    const tip = data && data.tip_url;
    // A page with its own (the front, the event page) shows it now too, not
    // when its forecast has come: the bar must not change after it is drawn.
    const ownTip = end.querySelector('#tips');
    if (ownTip && tip && /^https?:\/\//.test(tip)) {
      const link = ownTip.querySelector('a');
      if (link && link.getAttribute('href') === '#') link.href = tip;
      ownTip.hidden = false;
    }
    if (tip && /^https?:\/\//.test(tip) && !end.querySelector('.kofi')) {
      const a = el('a', 'kofi press is-kofi');
      a.href = tip;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.innerHTML = '<svg class="kofi-cup" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 6.5h13v6.2a5.3 5.3 0 0 1-5.3 5.3H8.8a5.3 5.3 0 0 1-5.3-5.3Z" fill="#fff"/><path d="M16.5 8.2h1.4a2.9 2.9 0 0 1 0 5.8h-1.6" fill="none" stroke="#fff" stroke-width="2"/><path d="M10 15.2s-3-1.9-3-3.9a1.6 1.6 0 0 1 3-.8 1.6 1.6 0 0 1 3 .8c0 2-3 3.9-3 3.9Z" fill="#ff5e5b"/></svg>';
      a.append(el('span', 'kofi-long', lang() === 'de' ? 'Unterstütze das Projekt!' : 'Support the project!'));
      a.append(el('span', 'kofi-short', lang() === 'de' ? 'Unterstützen' : 'Support'));
      end.prepend(a);
    }
    // In the side panel too: on a narrow phone the bar has no room for it.
    if (tip && /^https?:\/\//.test(tip)) {
      list.push({ key: 'support', label: lang() === 'de' ? 'Unterstütze das Projekt!' : 'Support the project!', href: tip, support: true });
    }
    // Last in the side panel: on a phone the foot of a page is a long way down.
    if (data && data.imprint === true) {
      list.push({ key: 'imprint', label: 'Impressum', href: '/impressum', current: path === '/impressum' });
    }
    // The menu button at the start of the bar, left of the name, on the side
    // its panel opens from (2026-11-30, the user).
    bar.prepend(drawer(list, extras));
    document.documentElement.classList.add('has-unified-nav');
  }

  document.addEventListener('click', (event) => {
    if (openMenu && !openMenu.panel.contains(event.target)) closeMenus();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMenus();
  });

  let lastData = null;
  /** The language changed: the same bar again, in the new words. */
  function rebuild() {
    const bar = document.querySelector('.topbar .topbar-inner');
    if (!bar || !lastData) return;
    const nav = bar.querySelector('.nav-unified');
    const extras = nav ? Array.prototype.slice.call(nav.querySelectorAll('.is-own')) : [];
    const shell = el('nav', 'site-nav');
    for (const node of extras) {
      node.classList.remove('nav-top', 'is-link', 'is-own');
      shell.append(node);
    }
    if (nav) nav.replaceWith(shell);
    for (const node of document.querySelectorAll('.nav-burger, .nav-drawer, .nav-shade')) node.remove();
    delete bar.dataset.unified;
    build(lastData);
  }
  document.addEventListener('click', (event) => {
    if (event.target.closest && event.target.closest('[data-lang]')) setTimeout(rebuild, 50);
  });

  function discordUrl(data) {
    const url = data && data.discord_url;
    return typeof url === 'string' && /^https:\/\//.test(url) ? url : '';
  }

  /* Every page's own Discord links (footers, the organisers band) follow
     site.discord_url; without one they stay hidden. */
  function fillDiscord(data) {
    const url = discordUrl(data);
    for (const node of document.querySelectorAll('[data-discord-wrap]')) node.hidden = !url;
    if (url) for (const a of document.querySelectorAll('a[data-discord]')) a.href = url;
  }

  /* With the WeatherFur API switched off in the admin (2026-12-21, /api/nav
     says api: false), every page's own links to its pages go: a footer
     entry with its list item, a tab, and in running text the link becomes
     its words. /widget stays: the widget is not the API. */
  function hideApi(data) {
    if (!data || data.api !== false) return;
    for (const node of document.querySelectorAll('[data-api-hide]')) node.hidden = true;
    for (const node of document.querySelectorAll('[data-api-off]')) node.textContent = node.dataset.apiOff;
    for (const a of document.querySelectorAll('a[href^="/api-docs"], a[href="/docs"], a[href^="/docs#"]')) {
      const item = a.closest('li');
      if (item && item.textContent.trim() === a.textContent.trim()) item.hidden = true;
      else if (a.closest('p, dd, td')) a.replaceWith(document.createTextNode(a.textContent));
      else a.hidden = true;
    }
  }

  /* No operator's details entered (/api/nav, app/imprint.py): the links to
     the Impressum go. Without an answer they stay: better a page that says
     it is empty than an Impressum nobody finds. */
  function hideImprint(data) {
    if (!data) return;
    for (const node of document.querySelectorAll('[data-imprint-wrap]')) node.hidden = data.imprint !== true;
  }

  /* ---------- the language (2026-11-30) ----------
     Only the flag in use shows; a click on it opens the others as a list
     under it, a click on one of those picks it. The buttons stay the same
     elements in the same group, so every page's own handlers keep working
     (style.css, .lang-drop). First on a phone, then on every width. */
  function langDrop() {
    const box = document.getElementById('lang-switch');
    if (!box || (box.parentNode && box.parentNode.classList.contains('lang-drop'))) return;
    const wrap = el('div', 'lang-drop');
    box.parentNode.insertBefore(wrap, box);
    wrap.append(box);
    const open = (yes) => {
      wrap.classList.toggle('is-open', yes);
      box.setAttribute('aria-expanded', yes ? 'true' : 'false');
    };
    // Capturing on the group: the closed list swallows the tap that opens it.
    box.addEventListener('click', (event) => {
      if (!wrap.classList.contains('is-open')) {
        event.stopPropagation();
        event.preventDefault();
        open(true);
        return;
      }
      setTimeout(() => open(false), 0); // the pick goes through, then it closes
    }, true);
    document.addEventListener('click', (event) => {
      if (wrap.classList.contains('is-open') && !wrap.contains(event.target)) open(false);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && wrap.classList.contains('is-open')) open(false);
    });
  }

  /* The bar is built at once (2026-12-21, the owner: it moved about while
     the page loaded): from the last answer this browser saw, or from
     nothing, and built again only if the server says otherwise. The staff
     menu is never taken from the store; it comes with the answer, at the
     end of the row, where it moves nothing. */
  const CACHE = 'fw.nav';
  function cached() {
    try {
      const data = JSON.parse(localStorage.getItem(CACHE) || 'null');
      return data && Array.isArray(data.events) ? data : null;
    } catch (error) {
      return null;
    }
  }
  function keep(data) {
    try {
      localStorage.setItem(CACHE, JSON.stringify(Object.assign({}, data, { staff: false })));
    } catch (error) { /* private window: built from nothing next time */ }
  }

  /* The bar's real height as --topbar-h on <html> (2026-12-21): the CSS
     used it for scroll-padding, sticky columns and the first screen, but
     only the front page set it, and the guess (3.6rem) was a third of the
     bar. Measured on every page, again whenever the bar changes size. */
  function measureBar() {
    const bar = document.querySelector('.topbar');
    if (!bar) return;
    const set = () => document.documentElement.style.setProperty('--topbar-h', `${Math.round(bar.getBoundingClientRect().height)}px`);
    set();
    if (window.ResizeObserver) new ResizeObserver(set).observe(bar);
    else window.addEventListener('resize', set);
  }

  /* A page with no script of its own for the language (the API pages, the
     widget page, the 404; lang-switch marked data-plain): the flag picks
     it, the words with data-i18n follow, and "fw:lang" tells the page. */
  function plainLang() {
    const box = document.getElementById('lang-switch');
    if (!box || !box.hasAttribute('data-plain') || !window.EFW_I18N) return;
    const mark = () => {
      for (const button of box.querySelectorAll('[data-lang]')) button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
    };
    EFW_I18N.apply();
    mark();
    box.addEventListener('click', (event) => {
      const button = event.target.closest && event.target.closest('[data-lang]');
      if (!button || button.dataset.lang === EFW_I18N.getLang()) return;
      EFW_I18N.setLang(button.dataset.lang);
      EFW_I18N.apply();
      mark();
      document.dispatchEvent(new CustomEvent('fw:lang'));
    });
  }

  /* The broadcast banner (2026-12-21, static/broadcast.js): one strip under
     the bar, for every page that has this bar. */
  function loadBroadcast() {
    if (window.FW_BROADCAST || document.getElementById('fw-bc-script')) return;
    const css = document.createElement('link');
    css.rel = 'stylesheet';
    css.href = '/broadcast.css';
    document.head.append(css);
    const script = document.createElement('script');
    script.id = 'fw-bc-script';
    script.src = '/broadcast.js';
    document.head.append(script);
  }

  function start() {
    loadBroadcast();
    measureBar();
    plainLang();
    langDrop();
    lastData = cached() || { events: [], staff: false };
    build(lastData);
    fetch('/api/nav', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((data) => {
        if (data) {
          keep(data);
          if (JSON.stringify(data) !== JSON.stringify(lastData)) {
            lastData = data;
            rebuild();
          }
        }
        fillDiscord(lastData);
        hideApi(lastData);
        hideImprint(data);
      });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
  window.FW_NAV = { strings: STRINGS };
})();
