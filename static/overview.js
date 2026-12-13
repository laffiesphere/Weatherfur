/* Weatherfur front page.

   First screen: what the project is, the biggest current convention's weather,
   and the partners who trust it. Below (round 5, 2026-11-20): how the score
   works (the FSI ring and the suit figure), the fourteen days ahead as a line
   drawn by scrolling, the furcasters, and the events beside a still map. A
   rail in the bottom-left corner says which part is on screen.

   Reads /api/events (app/events.py), which scores everything on the server.
   The suit picker itself lives on each event's page; the front page uses
   whatever the visitor last picked there (FW_SUIT), a full suit by default,
   and only shows an example of what the picker does.

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

(function () {
  const $ = (id) => document.getElementById(id);
  const T = (key, vars) => EFW_I18N.T(key, vars);
  const REFRESH_MS = 10 * 60 * 1000;
  const DAY_MS = 24 * 3600 * 1000;
  const EXAMPLE = ['fullsuit', 'partial', 'none'];

  let latest = null;
  let lastLoadAt = 0;
  let trustKey = '';

  /* ------------------------------------------------------------ helpers */

  function el(tag, className, textValue) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (textValue !== undefined && textValue !== null) node.textContent = textValue;
    return node;
  }

  /** A link that only ever goes to an http(s) address, opened beside the site. */
  function external(href, label, className) {
    const link = el('a', className, label);
    if (/^https?:\/\//.test(href || '')) link.href = href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return link;
  }

  const locale = () => EFW_I18N.locale();

  function dayLabel(iso, extra) {
    return EFW_I18N.dayStart(iso).toLocaleDateString(locale(), Object.assign({ weekday: 'short' }, extra || {}));
  }

  /** "18 – 21 Aug 2027", "Sat 14 Nov, 13:00 – 17:00". */
  function when(event) {
    const dates = event.dates || [];
    if (event.all_day && dates.length) {
      const first = EFW_I18N.dayStart(dates[0]);
      const last = EFW_I18N.dayStart(dates[dates.length - 1]);
      const full = { day: 'numeric', month: 'short', year: 'numeric' };
      if (dates.length === 1) return first.toLocaleDateString(locale(), Object.assign({ weekday: 'short' }, full));
      const sameMonth = first.getMonth() === last.getMonth() && first.getFullYear() === last.getFullYear();
      const head = first.toLocaleDateString(locale(), sameMonth ? { day: 'numeric' } : { day: 'numeric', month: 'short' });
      return `${head} – ${last.toLocaleDateString(locale(), full)}`;
    }
    const start = new Date(event.start);
    const end = new Date(event.end);
    const day = start.toLocaleDateString(locale(), { weekday: 'short', day: 'numeric', month: 'short' });
    return `${day}, ${EFW_I18N.time(start)} – ${EFW_I18N.time(end)}`;
  }

  function opensOn(event) {
    return new Date(event.opens_at).toLocaleDateString(locale(), { day: 'numeric', month: 'short', year: 'numeric' });
  }

  function daysUntil(iso) {
    return Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / DAY_MS));
  }

  function placeLine(event) {
    const loc = event.location || {};
    return [loc.name, loc.city].filter(Boolean).join(', ');
  }

  function pageLink(event) {
    return event.page || `/e/${event.slug}`;
  }

  function tint(node, color) {
    node.style.setProperty('--c', color);
    node.style.setProperty('--c-ink', EFW.contrastText(color));
  }

  function roleName(day) {
    if (day.role === 'arrival') return T('role.arrival');
    if (day.role === 'departure') return T('role.departure');
    return T('role.day', { n: day.number });
  }

  /** Colour one day's box by its index, or mark it over or long-range. */
  function paintBox(box, day) {
    const summary = day.summary;
    if (day.source === 'past') {
      // Over: a plain grey box, the same size as the others.
      box.classList.add('is-past');
      box.textContent = '';
      return T('status.dayPast');
    }
    if (day.source === 'longrange' || !summary) {
      box.classList.add('is-longrange');
      box.textContent = '…';
      return T('status.longrangeShort');
    }
    tint(box, summary.color);
    box.textContent = Number(summary.score).toFixed(1);
    const temps = typeof summary.temp_max === 'number'
      ? `, ${EFW_I18N.tempShort(summary.temp_min)}/${EFW_I18N.tempShort(summary.temp_max)}`
      : '';
    return `${summary.label}${temps}`;
  }

  /** The day's chance of rain: its wettest hour, as on the event page. */
  function rainLine(day) {
    const p = day.summary && day.summary.precipitation_prob;
    const line = el('span', 'ov-day-rain');
    if (typeof p === 'number' && day.source !== 'past') {
      line.textContent = `💧${Math.round(p)}%`;
      line.title = T('ov.rainTitle', { p: Math.round(p) });
      if (p >= 50) line.classList.add('is-wet');
    }
    return line;
  }

  /** One small box per day, coloured by its index, its chance of rain under it. */
  function dayStrip(event) {
    const today = event.status === 'live' ? todayIn(event.timezone) : null;
    const strip = el('ol', 'ov-days');
    strip.setAttribute('aria-label', T('ev.daysHeading'));
    for (const day of event.days || []) {
      const item = el('li', `ov-day role-${day.role}${today && day.date === today ? ' is-today' : ''}`);
      const box = el('span', 'ov-day-box');
      const detail = paintBox(box, day);
      item.title = `${roleName(day)}, ${dayLabel(day.date, { day: 'numeric', month: 'short' })}: ${detail}`;
      // The day's weather icon, shown only by the ab "dayface" icon variant.
      const icon = el('span', 'ov-day-icon', day.source === 'forecast' && day.icon ? day.icon : '');
      icon.setAttribute('aria-hidden', 'true');
      item.append(el('span', 'ov-day-name', dayLabel(day.date)), icon, box, rainLine(day));
      setTip(item, forecastTip(day));
      strip.append(item);
    }
    return strip;
  }

  function statusLine(event) {
    const line = el('p', `ov-status status-${event.status}`);
    const words = {
      locked: () => T('status.locked', { date: opensOn(event) }),
      longrange: () => T('status.longrange'),
      partial: () => T('status.partial'),
      live: () => T('status.live'),
      unavailable: () => T('status.unavailable'),
    }[event.status];
    if (words) line.textContent = words();
    else line.hidden = true;
    return line;
  }

  /** An event the hub lists from another instance (phase 3): whose it is,
      and, when the hub has not read that instance for a while, since when. */
  function viaLine(event) {
    const r = event.remote;
    const line = el('span', 'ov-via', T('ov.via', { name: r.instance }));
    if (r.stale && r.checked) {
      const date = new Date(r.checked).toLocaleDateString(locale(), { day: 'numeric', month: 'short' });
      line.textContent = T('ov.viaStale', { name: r.instance, date });
    }
    line.title = T('ov.viaNote');
    return line;
  }

  /** Only what the name cannot say: that it is on now, a preview, or a sample. */
  function badges(event) {
    const row = el('span', 'ov-badges');
    const crystal = window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event);
    if (event.preview && !crystal) {
      const preview = el('span', 'ov-badge is-preview', T('ov.preview'));
      preview.title = T('ov.previewNote', { date: opensOn(event) });
      row.append(preview);
    } else if (event.status === 'live' && !crystal) {
      // Happening now: a pulsing dot and how far along it is (picked 2026-11-23).
      const live = el('span', 'ov-live');
      live.title = T('status.live');
      live.append(el('i', 'ov-live-dot'), document.createTextNode(liveInfo(event).text));
      row.append(live);
    }
    if (event.sample) {
      const sample = el('span', 'ov-badge is-sample', T('ov.sample'));
      sample.title = T('ov.sampleNote');
      row.append(sample);
    }
    return row;
  }


  /* ------------------------------------------------------------ featured */

  /**
   * The featured convention, laid out across the card (2026-11-20: it was
   * all on the left): who and when with the way to the forecast on the same
   * line; the score, the sky and what to bring side by side; the con's days
   * stretched over the whole width.
   */
  /* Whether the featured con shows today's weather as a preview rather than
     its crystal ball. Off on every load: the crystal ball first. */
  let featPreviewShown = false;

  /* ---------- The featured card turns through the events (2026-11-21) ----------
     data.rotation: the featured con first, then the other conventions and
     events. Every FEAT_TURN_MS the card moves on: both slides share one grid
     cell in .feat-stage, the old one sliding out to the left while the new
     one slides in from the right at the same time, both fading. A bar on
     top holds the arrows and a dot per event (the current one fills over
     the ten seconds). It holds still while pointed at or focused, in a hidden
     tab, while a preview is open, and swaps without moving for anyone who
     asks for reduced motion. The card only ever grows, so the hero does not
     jump every ten seconds. */
  const FEAT_TURN_MS = 16000; // picked 2026-11-23
  function turnMs() {
    return FEAT_TURN_MS;
  }

  const FEAT_SLIDE_MS = 520;
  const feat = { index: 0, timer: null, data: null, hold: false, redraw: null };
  // A short event's hourly chart measures the card: drawn again on a resize.
  let featResize = null;
  window.addEventListener('resize', () => {
    clearTimeout(featResize);
    featResize = setTimeout(() => { if (feat.redraw) feat.redraw(); }, 150);
  });

  function featBlocks(data) {
    const known = (data.events || []).map((e) => e.slug);
    const list = (data.rotation || []).filter((b) => known.indexOf(b.slug) !== -1);
    return list.length ? list : (data.featured ? [data.featured] : []);
  }

  /** `keep`: more of the same arrived (the fast load's next event, or the
      full list after it): the slide on show stays, only the dots change. */
  function renderFeatured(data, keep) {
    const before = feat.data ? featBlocks(feat.data) : [];
    const current = before[feat.index] && before[feat.index].slug;
    feat.data = data;
    const list = featBlocks(data);
    const at = current ? list.findIndex((b) => b.slug === current) : -1;
    feat.index = at >= 0 ? at : feat.index < list.length ? feat.index : 0;
    const card = $('featured');
    if (keep && at >= 0 && card && card.querySelector('.feat-slide')) {
      featNav(card, list);
      scheduleFeatured();
      return;
    }
    showFeatured(0);
  }

  /* ---------- The card, fast (2026-11-30) ----------
     /api/events scores every event before it answers, seconds on a cold
     server. The card first asks for its order (/api/featured, nothing
     scored), then for each event on its own (/api/featured/{slug}), and
     shows whichever answers first; the others join the turn as they come.
     The full list, loading meanwhile, takes over when it is in. */
  const FEAT_MAX = 6; // app/events.py, ROTATION_MAX
  let fullSeen = false;

  async function loadFast() {
    const lang = EFW_I18N.getLang();
    const suit = encodeURIComponent(FW_SUIT.token(FW_SUIT.get()));
    let head = null;
    try {
      const response = await fetch(`/api/featured?lang=${lang}&suit=${suit}`);
      if (response.ok) head = await response.json();
    } catch (error) { /* the full list still comes */ }
    if (latest || !head || !head.order || !head.order.length) return;
    if (head.bands) EFW.setBands(head.bands);
    if (head.bands && window.FW_LONGRANGE) FW_LONGRANGE.setBands(head.bands);
    const slots = head.order.map(() => null);
    const infos = {};
    const one = (slug, i) => fetch(`/api/featured/${encodeURIComponent(slug)}?lang=${lang}&suit=${suit}`)
      .then((response) => (response.ok ? response.json() : null))
      .then((answer) => {
        if (latest || !answer || !answer.block) return;
        slots[i] = answer.block;
        infos[slug] = answer.event;
        const rotation = slots.filter(Boolean).slice(0, FEAT_MAX);
        renderFeatured({
          events: Object.keys(infos).map((key) => infos[key]),
          rotation,
          featured: rotation[0],
          profile: head.profile,
        }, Boolean(feat.data));
      })
      .catch(() => {});
    // The featured con alone first: on a cold server everything at once
    // made every answer wait for the others. Then the rest, side by side.
    await one(head.order[0], 0);
    head.order.slice(1).forEach((slug, i) => { one(slug, i + 1); });
  }

  /** Draw the current block; dir -1/1 slides, 0 swaps in place. */
  function showFeatured(dir) {
    const data = feat.data;
    const card = $('featured');
    if (!data || !card) return;
    const list = featBlocks(data);
    const slide = el('div', 'feat-slide');
    fillFeatured(slide, card, data, list[feat.index]);
    featNav(card, list);
    mountSlide(card, slide, dir);
    const event = (data.events || []).find((e) => list[feat.index] && e.slug === list[feat.index].slug);
    turnBrand((event && event.wordmark) || 'fur', dir);
    feat.redraw = slide.afterMount || null;
    if (feat.redraw) feat.redraw();
    scheduleFeatured();
  }

  /** The name in the top bar rolls over to the card's event: up for the
      next one, down for the one before. */
  function turnBrand(word, dir) {
    const host = document.querySelector('.topbar .brand-turn');
    if (!host || host.lastElementChild.textContent === word) return;
    const olds = Array.prototype.slice.call(host.children);
    const next = el('span', '', word);
    host.style.setProperty('--dir', dir < 0 ? '-1' : '1');
    host.append(next);
    // As wide as the widest so far, so the menu beside it stays put.
    host.style.minWidth = `${host.offsetWidth}px`;
    if (still()) {
      olds.forEach((o) => o.remove());
      return;
    }
    olds.slice(0, -1).forEach((o) => o.remove());
    olds[olds.length - 1].className = 'is-leaving';
    next.className = 'is-entering';
    setTimeout(() => { olds[olds.length - 1].remove(); }, FEAT_SLIDE_MS);
  }

  function goFeatured(index, dir) {
    const list = featBlocks(feat.data || {});
    if (list.length < 2) return;
    featPreviewShown = false;
    feat.index = (index + list.length) % list.length;
    showFeatured(dir);
  }

  function scheduleFeatured() {
    clearTimeout(feat.timer);
    const list = featBlocks(feat.data || {});
    const card = $('featured');
    const held = feat.hold || featPreviewShown || document.hidden;
    if (card) card.classList.toggle('is-held', held);
    if (card) card.classList.toggle('is-manual', !turnMs());
    if (list.length < 2 || held || !turnMs()) return;
    feat.timer = setTimeout(() => goFeatured(feat.index + 1, 1), turnMs());
  }

  function featStage(card) {
    let stage = card.querySelector('.feat-stage');
    if (!stage) {
      // Whatever stood in the card before the first slide (the loading
      // skeleton) goes; from then on only the bar and the stage live in it.
      for (const child of Array.prototype.slice.call(card.children)) {
        if (!child.classList.contains('feat-nav')) child.remove();
      }
      stage = el('div', 'feat-stage');
      card.append(stage);
    }
    return stage;
  }

  function mountSlide(card, slide, dir) {
    const stage = featStage(card);
    const olds = Array.prototype.slice.call(stage.querySelectorAll('.feat-slide'));
    const grow = () => {
      const h = stage.offsetHeight;
      if (h > (parseFloat(stage.style.minHeight) || 0)) stage.style.minHeight = `${h}px`;
    };
    if (!olds.length || !dir || still()) {
      olds.forEach((o) => o.remove());
      stage.append(slide);
      grow();
      return;
    }
    // Any slide still leaving from a quick double click goes at once.
    olds.slice(0, -1).forEach((o) => o.remove());
    const old = olds[olds.length - 1];
    stage.style.setProperty('--dir', String(dir));
    slide.classList.add('is-entering');
    stage.append(slide);
    grow();
    old.setAttribute('aria-hidden', 'true');
    void slide.offsetWidth; // start from the entering place
    old.classList.add('is-leaving');
    slide.classList.remove('is-entering');
    setTimeout(() => { old.remove(); grow(); }, FEAT_SLIDE_MS + 40);
  }

  function featNav(card, list) {
    let nav = card.querySelector('.feat-nav');
    if (!nav) {
      nav = el('div', 'feat-nav');
      nav.setAttribute('role', 'group');
      const prev = el('button', 'feat-arrow is-prev');
      prev.type = 'button';
      prev.setAttribute('aria-label', T('home.prevEvent'));
      prev.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>';
      prev.addEventListener('click', () => goFeatured(feat.index - 1, -1));
      const next = el('button', 'feat-arrow is-next');
      next.type = 'button';
      next.setAttribute('aria-label', T('home.nextEvent'));
      next.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
      next.addEventListener('click', () => goFeatured(feat.index + 1, 1));
      nav.append(prev, el('div', 'feat-dots'), next);
      card.prepend(nav);
      card.addEventListener('mouseenter', () => { feat.hold = true; scheduleFeatured(); });
      card.addEventListener('mouseleave', () => { feat.hold = false; scheduleFeatured(); });
      card.addEventListener('focusin', () => { feat.hold = true; scheduleFeatured(); });
      card.addEventListener('focusout', () => { feat.hold = false; scheduleFeatured(); });
      document.addEventListener('visibilitychange', scheduleFeatured);
      // A swipe sideways turns the card too, as the arrows do (2026-11-30).
      let touch = null;
      card.addEventListener('touchstart', (event) => {
        const t = event.touches[0];
        touch = event.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null;
      }, { passive: true });
      card.addEventListener('touchend', (event) => {
        if (!touch || nav.hidden) return;
        const t = event.changedTouches[0];
        const dx = t.clientX - touch.x;
        const dy = t.clientY - touch.y;
        touch = null;
        if (Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
        goFeatured(feat.index + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
      }, { passive: true });
    }
    nav.hidden = list.length < 2;
    const dots = nav.querySelector('.feat-dots');
    dots.innerHTML = '';
    list.forEach((block, i) => {
      const event = (feat.data.events || []).find((e) => e.slug === block.slug) || {};
      const dot = el('button', `feat-dot${i === feat.index ? ' is-on' : ''}`);
      dot.type = 'button';
      dot.setAttribute('aria-label', event.name || block.slug);
      dot.title = event.short_name || event.name || '';
      if (i === feat.index) {
        dot.setAttribute('aria-current', 'true');
        dot.style.setProperty('--ms', `${turnMs() || FEAT_TURN_MS}ms`);
      }
      dot.addEventListener('click', () => { if (i !== feat.index) goFeatured(i, i > feat.index ? 1 : -1); });
      dots.append(dot);
    });
  }

  function fillFeatured(host, card, data, block) {
    const event = block && (data.events || []).find((e) => e.slug === block.slug);
    card.hidden = !event;
    if (!event) return;
    card.dataset.status = event.status;

    // Who and when, and the one way on.
    const head = el('div', 'feat-head');
    const logo = iconLink(event, 'feat-logo');
    const who = el('div', 'feat-who');
    const title = el('h2', 'feat-title');
    const link = el('a', null, event.name);
    link.href = pageLink(event);
    title.append(link);
    if (event.sample) title.append(el('span', 'ov-badge is-sample', T('ov.sample')));
    const meta = el('p', 'ov-meta');
    meta.append(el('span', null, when(event)));
    if (event.tbc) meta.append(el('span', 'ov-tbc', T('ov.tbc')));
    if (event.remote) meta.append(viaLine(event));
    meta.append(el('span', null, placeLine(event)));
    who.append(title, meta);

    // Round 8 (2026-11-23): the forecast and the crystal ball fill the same
    // slots, under the same names, so the eye finds everything where it was.
    // Round 11 (2026-11-28): the FSI large, Weather / Temperature /
    // Precipitation stacked in the middle, the con's days as rows like the
    // event page's "During the event"; no lines between the parts. Only the
    // values and a violet touch (the tile's edge, the button) tell the
    // crystal ball apart.
    const crystal = Boolean(window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event)) && !featPreviewShown;
    if (crystal) card.dataset.crystal = 'true';
    else delete card.dataset.crystal;
    const lr = crystal ? FW_LONGRANGE.model(event) : null;
    const now = crystal ? null : block.now;
    // More than 30 days ahead: only the climate, in its orange (2026-12-04).
    const climate = crystal && FW_LONGRANGE.isClimate(event);
    if (climate) card.dataset.climate = 'true';
    else delete card.dataset.climate;

    // The way on, and beside it the sample's swap to today's weather.
    const actions = el('div', 'feat-actions');
    if (window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event) && event.preview) {
      const swap = el('button', 'press is-small feat-swap',
        crystal ? FW_LONGRANGE.L('lr.today') : FW_LONGRANGE.L('lr.previewBack.crystal_ball'));
      swap.type = 'button';
      swap.addEventListener('click', () => { featPreviewShown = !crystal; showFeatured(0); });
      actions.append(swap);
    }
    const go = el('a', `press is-primary is-small feat-go${climate ? ' is-climate' : crystal ? ' is-crystal' : ''}`,
      `${climate ? FW_LONGRANGE.L('lr.climateMore') : T('home.fullForecast')} →`);
    go.href = climate && !event.remote ? `/climate#${event.slug}` : pageLink(event);
    actions.append(go);
    // When the hourly forecast opens sits under the button that leads to it
    // (2026-11-30, branch ui), not down among the days.
    const btns = el('div', 'feat-btns');
    while (actions.firstChild) btns.append(actions.firstChild);
    actions.append(btns);
    const opensIso = window.FW_LONGRANGE ? FW_LONGRANGE.opensAt(event) : null;
    if (opensIso && (crystal || event.hourly_at || event.status === 'locked')) {
      actions.append(FW_LONGRANGE.opensLine(event, 'is-head'));
    } else if (event.status === 'locked') {
      actions.append(countdown(event, 'feat-count'));
    }
    head.append(logo, who, actions);
    host.append(head);

    const row = el('div', 'feat-main fw-main');
    if (crystal) {
      row.append(fsiTile(T('home.fsiTypical'), lr.score, lr.label, lr.color, true), lr.ready ? FW_LONGRANGE.skyOf(lr, event, FW_SUIT.token(FW_SUIT.get())) : nowSky(null));
    } else if (now) {
      row.append(fsiTile(T('home.fsiNow'), now.score, now.label, now.color, false), nowSky(now));
    } else {
      row.append(fsiTile(T('home.fsiNow'), null, '', null, false), nowSky(null));
    }

    const side = el('div', 'feat-side');
    if (crystal) {
      if (lr.ready) side.append(el('p', 'feat-caption feat-status is-crystal', FW_LONGRANGE.L(climate ? 'lr.climateNote' : 'lr.weeksWhy')));
    } else if (now) {
      side.append(el('p', 'feat-caption feat-status', T(now.observed ? 'home.nowMeasured' : 'home.nowForecast', {
        place: (event.location && event.location.city) || '',
        time: timeAt(event, now.time),
      })));
    }
    if (!crystal && (event.days || []).length) {
      const bring = el('p', 'bring');
      FW_BRING.render(bring, event.days, Boolean(data.profile && data.profile.suited), { short: true });
      side.append(bring);
    }
    const hazards = (block.warnings || []).filter((w) => w.hazard);
    if (hazards.length) {
      const warn = el('p', 'feat-warn');
      const badge = el('span', 'wbadge');
      badge.style.setProperty('--level', hazards[0].color || '#fb8c00');
      badge.style.setProperty('--level-ink', EFW.contrastText(hazards[0].color || '#fb8c00'));
      badge.textContent = T(`sev.${hazards[0].severity || 'minor'}`);
      warn.append(badge, document.createTextNode(` ${hazards[0].label}`));
      side.append(warn);
    }
    // A furcaster's warning (app/furcasters.py): theirs, with their name.
    const fromCasters = block.furcaster_warnings || [];
    if (fromCasters.length) {
      const first = fromCasters[0];
      const line = el('p', 'feat-warn feat-fc');
      const badge = el('span', 'fc-badge', T('fc.badge'));
      badge.style.setProperty('--c', first.color || '#f0a830');
      line.append(badge, document.createTextNode(` ${first.title} (${first.author})`));
      if (fromCasters.length > 1) line.append(el('span', 'fc-more', `+${fromCasters.length - 1}`));
      side.append(line);
    }
    // The status and what to do on a line of their own at the foot.
    side.classList.add('is-foot');

    // The con's days, under the same heading either way, beside the facts.
    const days = el('div', 'feat-days fw-main-days');
    const labelRow = el('div', 'feat-label-row');
    const label = !crystal && event.preview
      ? T('home.previewDays', { place: (event.location && event.location.city) || '' })
      : T('ev.daysHeading');
    labelRow.append(el('p', 'feat-label', label));
    if (!crystal) days.append(labelRow); // the crystal ball's panel has its own
    // Open, but the forecast does not reach the event yet (2026-11-28): say
    // when it will, where its hours will be.
    if (crystal) {
      if (!lr.ready) days.append(el('p', 'feat-wait', FW_LONGRANGE.L('lr.preparing')));
      else {
        const panel = FW_LONGRANGE.panel(event, lr, FW_SUIT.token(FW_SUIT.get()));
        setTip(panel, crystalTip(event, lr, null));
        days.append(panel);
      }
      row.append(days);
    } else if ((block.event_hours || []).some((h) => typeof h.score === 'number')) {
      // A one- or two-day event (2026-11-28): its hours as the event page's
      // bars rather than a row or two. Drawn once the slide is in the page:
      // the chart measures itself.
      const strip = el('div', 'timeline feat-timeline');
      strip.setAttribute('role', 'group');
      strip.setAttribute('aria-label', T('ev.daysHeading'));
      const hours = block.event_hours;
      host.afterMount = () => EFW.renderStrip(strip, hours, {
        labelEvery: hours.length > 30 ? 6 : hours.length > 14 ? 3 : 2,
        markNow: true,
        emptyLabel: T('days.noData'),
        // The block's warnings carry their name as label (app/events.py).
        warnings: EFW.warningRanges((block.warnings || []).map((w) => Object.assign({ event: w.label }, w))),
        icons: 'svg',
        tempLine: true,
        formatTemp: (t) => EFW_I18N.tempShort(t),
      });
      days.append(strip);
      row.append(days);
    } else if ((event.days || []).length) {
      // Clean round (2026-12-13): the con's days as a compact timeline;
      // the old rows stay as the "rows" variant (ab.js, front-days).
      const look = ab('front-days', 'tiles');
      if (look === 'rows') days.append(featRows(event, block.day_hours));
      else {
        labelRow.remove();
        days.append(conDays(event, look));
      }
      row.append(days);
    }
    row.classList.toggle('has-days', row.contains(days));
    host.append(row, side);
  }

  /* ---------- The con at a glance (clean round, 2026-12-13) ----------
     One small tile per con day: weekday, sky, high/low and how friendly
     the day is to a suit (the day's index as a coloured chip). Today is
     lit. Before the con a short count leads in, so the eye reads "this
     many days, then these". Two looks for the A/B: 'tiles' and 'bar'. */
  function conDays(event, look) {
    const today = todayIn(event.timezone);
    const all = event.days || [];
    const wrap = el('div', `con-days is-${look}`);
    wrap.setAttribute('role', 'group');
    wrap.setAttribute('aria-label', T('ev.daysHeading'));
    const lead = leadIn(all, today);
    if (lead) wrap.append(lead);
    const list = el('ol', 'con-days-list');
    for (const day of all) list.append(conDay(day, today, look));
    wrap.append(list);
    return wrap;
  }

  /** "in 12 days" before the first day; nothing once the con has begun. */
  function leadIn(days, today) {
    const first = days[0];
    if (!first || first.date <= today) return null;
    const n = Math.round((Date.parse(first.date) - Date.parse(today)) / DAY_MS);
    return el('p', 'con-days-lead', n === 1 ? T('home.startsTomorrow') : T('home.startsIn', { n }));
  }

  /** One day: a tile (or a bar segment with its label under it). */
  function conDay(day, today, look) {
    const sm = day.summary;
    // Only a real forecast gets numbers; a day too far ahead or over stays blank.
    const live = day.source === 'forecast' && sm && typeof sm.score === 'number';
    const item = el('li', `con-day role-${day.role}`);
    if (day.date === today) item.classList.add('is-today');
    if (day.date < today) item.classList.add('is-over');
    if (!live) item.classList.add('is-blank');
    const name = day.date === today ? T('days.today') : dayLabel(day.date);
    const sky = EFW.paintSky(el('span', 'con-day-sky'), live && day.icon ? day.icon : '');
    sky.setAttribute('aria-hidden', 'true');
    const temps = el('span', 'con-day-temp');
    if (live && typeof sm.temp_max === 'number') {
      temps.append(el('b', null, EFW_I18N.tempShort(sm.temp_max)), el('small', null, EFW_I18N.tempShort(sm.temp_min)));
    }
    const suit = el('span', 'con-day-suit', live ? Number(sm.score).toFixed(1) : '–');
    if (live && sm.color) {
      suit.style.setProperty('--c', sm.color);
      suit.style.setProperty('--c-ink', EFW.contrastText(sm.color));
    }
    if (look === 'bar') item.append(suit, el('span', 'con-day-name', name), sky, temps);
    else item.append(el('span', 'con-day-name', name), sky, temps, suit);
    item.title = `${roleName(day)}, ${dayLabel(day.date, { day: 'numeric', month: 'short' })}${live ? `: ${sm.label}` : ''}`;
    setTip(item, forecastTip(day));
    return item;
  }

  function daysToShow(event, today) {
    // Days that are over only take up room; four rows still fill the card.
    const days = event.days || [];
    if (!today) return days;
    const over = days.filter((day) => day.date < today).length;
    return days.slice(Math.min(over, Math.max(0, days.length - 4)));
  }

  /**
   * The featured con's days as rows (round 11, 2026-11-28), as in the event
   * page's "During the event": the day, its sky, its hours as the index bar,
   * the day's chance of rain, low and high on one scale for the whole con.
   * A day the forecast does not reach, or one that is over, keeps a plain bar.
   */
  function featRows(event, dayHours) {
    const byDate = {};
    for (const day of dayHours || []) byDate[day.date] = day.hours;
    const today = event.status === 'live' ? todayIn(event.timezone) : null;
    const list = el('ol', 'fw-rows');
    list.setAttribute('aria-label', T('ev.daysHeading'));
    const temps = [];
    for (const day of event.days || []) {
      const sm = day.summary;
      if (sm && day.source === 'forecast' && typeof sm.temp_min === 'number') temps.push(sm.temp_min, sm.temp_max);
    }
    const scale = temps.length
      ? { lo: Math.floor(Math.min.apply(null, temps)), hi: Math.ceil(Math.max.apply(null, temps)) }
      : null;
    if (scale && scale.hi <= scale.lo) scale.hi = scale.lo + 1;
    for (const day of daysToShow(event, today)) {
      const row = el('li', `fw-row role-${day.role}${today && day.date === today ? ' is-today' : ''}`);
      const when = el('span', 'fw-row-when');
      when.append(el('b', null, dayLabel(day.date)), el('small', null, roleName(day)));
      const hours = byDate[day.date];
      const scored = (hours || []).some((h) => typeof h.score === 'number');
      const sm = day.summary;
      const live = day.source === 'forecast' && sm;
      const sky = EFW.paintSky(el('span', 'fw-row-sky'), live && day.icon ? day.icon : '');
      sky.setAttribute('aria-hidden', 'true');
      let bar;
      let detail;
      if (scored && live) {
        bar = el('span', 'fw-row-bar');
        EFW.renderPill(bar, hours, { markNow: true, label: T('days.pillLabel', { day: dayLabel(day.date) }) });
        detail = sm.label;
      } else {
        bar = el('span', 'fw-row-bar ov-day-box');
        detail = paintBox(bar, day);
        bar.textContent = '';
      }
      const rain = el('span', 'fw-row-rain');
      const p = sm && sm.precipitation_prob;
      if (live && typeof p === 'number') {
        rain.textContent = `💧 ${Math.round(p)}%`;
        rain.title = T('ov.rainTitle', { p: Math.round(p) });
        const tintRain = EFW.rainColor(p);
        if (tintRain) rain.style.setProperty('--r', tintRain);
        if (p >= 45) rain.classList.add('is-wet');
      }
      row.append(when, sky, bar, rain, tempRange(live ? sm : null, scale));
      row.title = `${roleName(day)}, ${dayLabel(day.date, { day: 'numeric', month: 'short' })}: ${detail}`;
      setTip(row, forecastTip(day));
      list.append(row);
    }
    return list;
  }

  /** Low and high as a bar on the con's shared scale, as on the event page. */
  function tempRange(summary, scale) {
    const wrap = el('span', 'temp-range');
    const ok = summary && typeof summary.temp_min === 'number' && typeof summary.temp_max === 'number';
    wrap.append(el('span', 'lo', ok ? EFW_I18N.tempShort(summary.temp_min) : ''));
    const track = el('span', 'track');
    if (ok && scale) {
      const at = (v) => ((v - scale.lo) / (scale.hi - scale.lo)) * 100;
      const fill = el('i');
      fill.style.left = `${at(summary.temp_min)}%`;
      fill.style.width = `${Math.max(4, at(summary.temp_max) - at(summary.temp_min))}%`;
      fill.style.background = `linear-gradient(90deg, ${EFW.tempColor(summary.temp_min)}, ${EFW.tempColor(summary.temp_max)})`;
      track.append(fill);
    }
    wrap.append(track, el('span', 'hi', ok ? EFW_I18N.tempShort(summary.temp_max) : ''));
    return wrap;
  }

  /* ---------- Round 8 helpers: the featured card's slots ---------- */

  /** The A/B choice for a key, or the given default outside the test site. */
  function ab(key, fallback) {
    return (window.FW_AB && FW_AB.get(key)) || fallback;
  }

  /** The FSI tile: a soft tint of the band's colour (picked 2026-11-23). */
  function fsiTile(head, score, label, color, typical) {
    const tile = el('div', `feat-score is-soft fw-main-score${typical ? ' is-typical' : ''}`);
    if (color) tint(tile, color);
    else tile.classList.add('is-empty');
    tile.append(
      el('small', 'feat-score-head', head),
      el('b', 'feat-score-num', typeof score === 'number' ? Number(score).toFixed(1) : '…'),
      el('span', 'feat-score-label', label || '')
    );
    return tile;
  }

  const FACT_NAMES = { weather: 'home.factWeather', temp: 'home.factTemp', rain: 'home.factRain', pressure: 'home.factPressure' };

  /** A time on the event's own clock: "now in Rosemont" is Rosemont's hour. */
  function timeAt(event, iso) {
    EFW_I18N.setZone(event.timezone || '');
    const out = EFW_I18N.time(iso);
    EFW_I18N.setZone('');
    return out;
  }

  /** The hour we are in (2026-12-04, the user: no boxes, no labels): the sky
      as one big icon, the temperature, the chance of rain with a drop as its
      unit. The words are kept for screen readers and as the tooltip. */
  function nowSky(now) {
    const weather = (now && now.weather) || {};
    const p = now ? now.precipitation_prob : null;
    const box = el('div', 'fw-main-facts fw-sky');
    const icon = EFW.paintSky(el('span', 'fw-sky-icon'), weather.icon, weather.text || T('home.factWeather'));
    const temp = el('b', 'fw-sky-temp', now && typeof now.temperature === 'number' ? EFW_I18N.temp(now.temperature, 0) : '…');
    const rain = el('span', 'fw-sky-rain');
    if (now && now.observed) {
      // A measurement says what fell, a forecast what is likely.
      if (typeof now.precipitation === 'number') {
        rain.append(document.createTextNode(EFW_I18N.rain(now.precipitation)), el('span', 'fw-drop', '💧'));
        rain.title = T('now.fell', { mm: EFW_I18N.rain(now.precipitation) });
      }
    } else if (typeof p === 'number') {
      const drop = el('span', 'fw-drop', '💧');
      drop.setAttribute('aria-hidden', 'true');
      rain.append(document.createTextNode(`${Math.round(p)}%`), drop);
      rain.title = T('home.rainChance', { p: Math.round(p) });
      rain.setAttribute('aria-label', `${T('home.factRain')}: ${rain.title}`);
      rain.setAttribute('role', 'img');
    }
    box.append(icon, temp, rain);
    return box;
  }

  /** "Hourly forecast starts in 79 days": a line on the featured card, a big
      number in the list (picked 2026-11-23). */
  function countdown(event, className) {
    // 2026-11-28: to when the forecast really reaches the event (the
    // server's estimate), live, in the two largest units there are.
    const LR = window.FW_LONGRANGE;
    const at = LR ? LR.opensAt(event) : null;
    if (!LR || !at) {
      const n = daysUntil(event.opens_at);
      return el('p', `lr-count ${className || ''}`, T('status.locked', { date: opensOn(event) }) || String(n));
    }
    if (className !== 'feat-count') {
      const big = el('p', `lr-count-big ${className || ''}`);
      big.append(LR.countTo(el('b'), at, 'lr.bareTime', 'lr.opensShortSoon'), el('span', null, LR.L('lr.untilHourly')));
      return big;
    }
    return LR.opensLine(event, `lr-count ${className}`);
  }

  /* ------------------------------------------------------------ trusted by */

  /** The partners as a moving strip. The list is laid out twice in one track
      that slides by exactly one copy and starts over, so it never jumps.
      After the partners, two open places (2026-11-21): "Your convention?"
      and "Your furmeet?", which lead to joining the project. */
  function renderTrust(list) {
    const track = $('trust-track');
    trustList = list;
    const swipe = onPhone();
    const key = JSON.stringify([EFW_I18N.getLang(), swipe, list.map((p) => [p.name, p.logo])]);
    if (key === trustKey) return; // a refresh with the same partners: keep the motion going
    trustKey = key;
    track.innerHTML = '';
    // A few partners stand still, once each: a strip of the same name over
    // and over reads as filler. From four on they move. On a phone they
    // always run in one row (2026-11-30): stacked, three logos took a screen.
    const still = list.length < 4 && !swipe;
    track.classList.toggle('is-still', still);
    track.classList.toggle('is-swipe', swipe);
    // Enough copies that one copy is wider than any screen, then the whole set
    // once more for the seamless loop. The open places come once per copy.
    const copies = still ? 1 : Math.max(1, Math.ceil(12 / list.length));
    const one = [];
    for (let i = 0; i < copies; i += 1) one.push.apply(one, list);
    one.push({ open: 'home.trustYourCon' }, { open: 'home.trustYourMeet' });
    (still ? [0] : [0, 1]).forEach((round) => {
      for (const partner of one) {
        const item = el('li', `trust-item${partner.open ? ' is-open' : ''}`);
        if (round) item.setAttribute('aria-hidden', 'true');
        if (partner.open) {
          const inner = el('a', 'trust-link', '');
          inner.href = '#run';
          inner.title = T('home.trustJoin');
          if (round) inner.tabIndex = -1;
          inner.append(el('span', 'trust-logo trust-plus', '+'), el('span', 'trust-name', T(partner.open)));
          inner.addEventListener('click', openJoin);
          item.append(inner);
          track.append(item);
          continue;
        }
        // To the weather of their next event, not away from the site.
        const inner = el(partner.page ? 'a' : 'span', 'trust-link');
        if (partner.page) inner.href = partner.page;
        if (round) inner.tabIndex = -1;
        const logo = el('img', 'trust-logo');
        logo.src = partner.logo || '/partners/placeholder.svg';
        logo.alt = '';
        logo.loading = 'lazy';
        inner.append(logo, el('span', 'trust-name', partner.name));
        item.append(inner);
        track.append(item);
      }
    });
    track.style.setProperty('--trust-duration', `${Math.max(24, one.length * 4)}s`);
  }

  /* On a phone the strip is a row to swipe through that drifts on slowly by
     itself (2026-11-30): the viewport scrolls instead of the track sliding,
     so a finger can take it; let go, it waits a moment, then drifts on.
     Past one copy it starts over, unseen, like the sliding strip. */
  const PHONE = '(max-width: 759px)';
  const onPhone = () => Boolean(window.matchMedia && matchMedia(PHONE).matches);
  let trustList = [];
  const TRUST_DRIFT = 22; // px a second: slow, so the names can be read
  const drift = { on: false, frame: null, pos: 0, t: 0, until: 0, touch: false };

  function driftTick(now) {
    drift.frame = null;
    const view = $('trust-viewport');
    const track = $('trust-track');
    if (!drift.on || !track.classList.contains('is-swipe')) {
      drift.t = 0;
      return;
    }
    const dt = drift.t ? Math.min(0.1, (now - drift.t) / 1000) : 0;
    drift.t = now;
    const half = track.scrollWidth / 2;
    if (!drift.touch && now > drift.until && half > view.clientWidth) {
      // Kept as a fraction here: scrollLeft rounds, and a slow drift would stall.
      drift.pos += dt * TRUST_DRIFT;
      if (drift.pos >= half) drift.pos -= half;
      view.scrollLeft = drift.pos;
    }
    drift.frame = requestAnimationFrame(driftTick);
  }

  function initTrustDrift() {
    const view = $('trust-viewport');
    if (!view) return;
    const run = () => {
      if (!drift.frame && drift.on && !still()) drift.frame = requestAnimationFrame(driftTick);
    };
    view.addEventListener('touchstart', () => { drift.touch = true; }, { passive: true });
    const release = () => {
      drift.touch = false;
      drift.until = performance.now() + 2500; // the fling settles first
    };
    view.addEventListener('touchend', release, { passive: true });
    view.addEventListener('touchcancel', release, { passive: true });
    // A finger's scroll (or its fling) moves the drift along, and wraps.
    view.addEventListener('scroll', () => {
      if (!drift.touch && performance.now() > drift.until) return; // our own step
      const half = $('trust-track').scrollWidth / 2;
      if (still() || half <= view.clientWidth) return;
      if (view.scrollLeft >= half) view.scrollLeft -= half;
      else if (view.scrollLeft <= 0) view.scrollLeft += half;
      drift.pos = view.scrollLeft;
    }, { passive: true });
    if (window.IntersectionObserver) {
      new IntersectionObserver((entries) => {
        for (const entry of entries) drift.on = entry.isIntersecting;
        run();
      }).observe(view);
    } else {
      drift.on = true;
      run();
    }
    // Turning a tablet, or a window narrowed: the strip changes kind.
    if (window.matchMedia) {
      const query = matchMedia(PHONE);
      const redo = () => { if (trustList.length) renderTrust(trustList); run(); };
      if (query.addEventListener) query.addEventListener('change', redo);
      else if (query.addListener) query.addListener(redo);
    }
  }

  /** An open place in "Trusted by" leads to the run part, its join panel
      unfolded. The link itself does the scrolling. */
  function openJoin() {
    const toggle = $('run-join-toggle');
    if (toggle && toggle.getAttribute('aria-expanded') !== 'true') toggle.click();
  }

  /* ------------------------------------------------------------ how it works */

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const still = () => Boolean(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);

  function svgEl(tag, attrs) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const key of Object.keys(attrs || {})) node.setAttribute(key, attrs[key]);
    return node;
  }

  /** The band a score falls in, from the server's scale. */
  function bandOf(score, bands) {
    const list = (bands || []).slice().sort((x, y) => y.min - x.min);
    return list.find((band) => score >= band.min) || list[list.length - 1] || null;
  }

  /** Count a number from `from` to `to` in `ms`, calling `paint` each frame. */
  function countTo(from, to, ms, paint) {
    if (still() || ms <= 0) {
      paint(to, 1);
      return () => {};
    }
    const t0 = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const k = Math.min(1, (now - t0) / ms);
      const eased = 1 - Math.pow(1 - k, 3);
      paint(from + (to - from) * eased, k);
      if (k < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }

  /* ---------- 1: the Fursuiting Score ---------- */

  /* The ring is the same geometry as the weights on the event page
     (app.js, PIE), larger: the gap is the page showing through. */
  const RING = { cx: 60, r: 46, width: 15, gap: 2.2, step: 420 };
  const fsi = { weights: [], target: null, bands: [], timers: [], stopCount: null, shown: null };

  function renderScale(bands) {
    const bar = $('fsi-scale-bar');
    const names = $('how-bands');
    if (!bar || !names) return;
    for (const seg of bar.querySelectorAll('.fsi-scale-seg')) seg.remove();
    names.innerHTML = '';
    const asc = (bands || []).slice().sort((x, y) => x.min - y.min);
    const columns = [];
    asc.forEach((band, i) => {
      const top = i + 1 < asc.length ? asc[i + 1].min : 10;
      const share = Math.max(0.1, top - band.min);
      columns.push(`${share}fr`);
      const seg = el('i', 'fsi-scale-seg');
      seg.style.flex = String(share);
      seg.style.background = band.color;
      bar.insertBefore(seg, $('fsi-scale-mark'));
      const name = el('li');
      name.append(el('b', null, Number.isInteger(band.min) ? String(band.min) : band.min.toFixed(1)), el('span', null, band.label));
      names.append(name);
    });
    names.style.gridTemplateColumns = columns.join(' ');
  }

  function renderFsi(data) {
    const segs = $('fsi-ring-segs');
    const legend = $('fsi-weights');
    if (!segs || !legend) return;
    fsi.bands = data.bands || [];
    fsi.weights = (data.weights || []).filter((w) => w.weight > 0);
    const block = data.featured;
    const event = block && (data.events || []).find((e) => e.slug === block.slug);
    // The outfit picked above (by_suit, for the con's days), else the score
    // right now for the visitor's own outfit.
    const bySuit = block && block.by_suit && block.by_suit.suits;
    fsi.target = (bySuit && bySuit[suitDemo.key]) || (block && block.now) || null;
    renderScale(fsi.bands);

    // "More about the score": the guide's part on the index, in the page's language.
    const more = $('fsi-more');
    if (more) more.href = `/guide#${EFW_I18N.getLang() === 'de' ? 'de' : 'en'}-index`;

    // Rebuild the ring only when the parts change (a language switch renames them).
    const key = JSON.stringify(fsi.weights);
    if (segs.dataset.key === key) return;
    segs.dataset.key = key;
    segs.innerHTML = '';
    legend.innerHTML = '';
    const total = fsi.weights.reduce((sum, w) => sum + w.weight, 0) || 1;
    const circumference = 2 * Math.PI * RING.r;
    let start = 0;
    fsi.weights.forEach((part, i) => {
      const share = part.weight / total;
      const arc = share * circumference;
      const drawn = Math.max(arc - RING.gap, 0.5);
      const seg = svgEl('circle', {
        class: `fsi-seg s${Math.min(i + 1, 4)}`,
        cx: RING.cx,
        cy: RING.cx,
        r: RING.r,
        'stroke-width': RING.width,
        'stroke-dashoffset': -(start + RING.gap / 2),
      });
      seg.dataset.drawn = `${drawn.toFixed(2)} ${(circumference - drawn).toFixed(2)}`;
      seg.dataset.none = `0 ${circumference.toFixed(2)}`;
      seg.setAttribute('stroke-dasharray', seg.dataset.none);
      seg.style.transitionDelay = `${i * RING.step}ms`;
      segs.append(seg);
      start += arc;
      const item = el('li', `s${Math.min(i + 1, 4)}`);
      item.style.transitionDelay = `${i * RING.step}ms`;
      item.append(el('i', 'fsi-swatch'), el('span', 'fsi-w-name', part.label), el('b', null, `${Math.round(share * 100)} %`));
      legend.append(item);
    });
    const ring = $('fsi-ring');
    ring.setAttribute('aria-label', fsi.weights.map((w) => `${w.label} ${Math.round((w.weight / total) * 100)} %`).join(', '));
    if (ring.dataset.played) playFsi();
  }

  function paintFsiNumber(value) {
    fsi.shown = value;
    const score = $('fsi-ring-score');
    const band = bandOf(value, fsi.bands);
    score.textContent = value.toFixed(1);
    const demo = $('fsi-demo');
    if (band) {
      demo.style.setProperty('--score-c', band.color);
      $('fsi-ring-label').textContent = band.label;
    }
    $('fsi-scale-mark').style.left = `${Math.max(0, Math.min(10, value)) * 10}%`;
  }

  function resetFsi() {
    fsi.timers.forEach(clearTimeout);
    fsi.timers = [];
    if (fsi.stopCount) fsi.stopCount();
    const demo = $('fsi-demo');
    demo.classList.remove('is-drawn', 'is-closed');
    for (const seg of document.querySelectorAll('#fsi-ring-segs .fsi-seg')) seg.setAttribute('stroke-dasharray', seg.dataset.none);
    $('fsi-ring-score').textContent = '–';
    $('fsi-ring-label').textContent = '';
    $('fsi-ring-delta').textContent = '';
    fsi.shown = null;
    demo.style.removeProperty('--score-c');
    $('fsi-scale-mark').style.left = '0%';
  }

  /** The parts draw in one after the other until the circle closes; then the
      ring takes the score's colour and the number counts up to it. */
  function playFsi() {
    const ring = $('fsi-ring');
    if (!ring) return;
    ring.dataset.played = '1';
    resetFsi();
    const demo = $('fsi-demo');
    const segs = document.querySelectorAll('#fsi-ring-segs .fsi-seg');
    const finish = () => {
      demo.classList.add('is-closed');
      if (fsi.target) fsi.stopCount = countTo(0, Number(fsi.target.score), 1100, paintFsiNumber);
    };
    if (still()) {
      demo.classList.add('is-drawn');
      for (const seg of segs) seg.setAttribute('stroke-dasharray', seg.dataset.drawn);
      finish();
      return;
    }
    // Two frames so the empty state is painted before the transition starts.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      demo.classList.add('is-drawn');
      for (const seg of segs) seg.setAttribute('stroke-dasharray', seg.dataset.drawn);
      fsi.timers.push(setTimeout(finish, segs.length * RING.step + 520));
    }));
  }

  function initFsi() {
    const ring = $('fsi-ring');
    const demo = $('fsi-demo');
    if (!ring || !demo) return;
    ring.addEventListener('click', playFsi);
    if (!window.IntersectionObserver) {
      playFsi();
      return;
    }
    // Plays each time it comes into view, from empty.
    new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) playFsi();
        else if (ring.dataset.played) resetFsi();
      }
    }, { threshold: 0.55 }).observe(demo);
  }

  /* ---------- 2: scored for what you wear ---------- */

  /* Where each part's label sits, and the point on the part the line ends
     at, as a share of the part's box. The real drawing can say exactly with
     data-anchor="x,y" on a part (figure.svg's units). */
  const CALLOUTS = [
    { part: 'head', side: 'left', fx: 0.5, fy: 0.55 },
    { part: 'handpaws', side: 'left', fx: 0.5, fy: 0.5 },
    { part: 'feetpaws', side: 'left', fx: 0.45, fy: 0.5 },
    { part: 'body', side: 'right', fx: 0.62, fy: 0.3 },
    { part: 'tail', side: 'right', fx: 0.75, fy: 0.45 },
  ];
  const ROTATE_MS = 3400;
  const suitDemo = { key: 'fullsuit', suits: null, timer: null, held: false, visible: false, hover: false, value: null, stopCount: null };

  /** The part's shape on the label's side (a paw has two). */
  function anchorOf(svg, spec) {
    const region = svg.querySelector(`[data-part="${spec.part}"]`);
    if (!region) return null;
    const fixed = region.getAttribute('data-anchor');
    if (fixed) {
      const xy = fixed.split(',').map(Number);
      if (xy.length === 2 && xy.every((n) => !Number.isNaN(n))) return { x: xy[0], y: xy[1] };
    }
    const shapes = Array.prototype.filter.call(region.querySelectorAll('path, circle, ellipse, rect, polygon'),
      (shape) => !shape.classList.contains('line'));
    let best = null;
    for (const shape of shapes) {
      let box;
      try {
        box = shape.getBBox();
      } catch (error) {
        continue;
      }
      if (!box.width && !box.height) continue;
      const centre = box.x + box.width / 2;
      if (!best || (spec.side === 'left' ? centre < best.c : centre > best.c)) best = { box, c: centre };
    }
    if (!best) return null;
    return { x: best.box.x + best.box.width * spec.fx, y: best.box.y + best.box.height * spec.fy };
  }

  /** Room either side of the figure, and a dotted line from each part's name
      to the part. */
  function addCallouts(host) {
    const svg = host.querySelector('svg');
    if (!svg || svg.querySelector('.callouts')) return;
    const vb = (svg.getAttribute('viewBox') || '0 0 200 300').split(/[\s,]+/).map(Number);
    const room = vb[2] * 0.5;
    svg.setAttribute('viewBox', `${vb[0] - room} ${vb[1]} ${vb[2] + room * 2} ${vb[3]}`);
    const group = svgEl('g', { class: 'callouts' });
    const placed = { left: [], right: [] };
    for (const spec of CALLOUTS) {
      const at = anchorOf(svg, spec);
      if (at) placed[spec.side].push({ spec, at, y: at.y });
    }
    // Spread the labels on each side so none overlaps.
    const gapY = vb[3] * 0.11;
    for (const side of ['left', 'right']) {
      const list = placed[side].sort((p, q) => p.at.y - q.at.y);
      for (let i = 1; i < list.length; i += 1) list[i].y = Math.max(list[i].y, list[i - 1].y + gapY);
      const overflow = list.length ? list[list.length - 1].y - (vb[1] + vb[3] - 12) : 0;
      if (overflow > 0) for (const item of list) item.y -= overflow;
      for (const item of list) {
        const left = side === 'left';
        const textX = left ? vb[0] - room * 0.18 : vb[0] + vb[2] + room * 0.18;
        const lineStart = left ? textX + 6 : textX - 6;
        const bend = left ? Math.max(lineStart + 4, item.at.x - 16) : Math.min(lineStart - 4, item.at.x + 16);
        const g = svgEl('g', { class: 'callout', 'data-for': item.spec.part });
        g.append(
          svgEl('polyline', {
            class: 'callout-line',
            points: `${lineStart},${item.y} ${bend},${item.y} ${item.at.x},${item.at.y}`,
          }),
          svgEl('circle', { class: 'callout-dot', cx: item.at.x, cy: item.at.y, r: 3.2 })
        );
        const label = svgEl('text', { class: 'callout-label', x: textX, y: item.y, 'text-anchor': left ? 'end' : 'start', 'dominant-baseline': 'middle' });
        label.textContent = FW_SUIT.partName(item.spec.part);
        g.append(label);
        group.append(g);
      }
    }
    svg.append(group);
  }

  /** An outfit's key in by_suit: its parts sorted and joined, "-" for none. */
  function outfitToken(parts) {
    return parts.slice().sort().join(',') || '-';
  }

  /** The preset these parts make up, if any. */
  function presetOf(parts) {
    const token = outfitToken(parts);
    for (const name of EXAMPLE) if (outfitToken(FW_SUIT.PRESETS[name] || []) === token) return name;
    return null;
  }

  /** A preset by name, or any outfit by its parts (a click on the figure). */
  function showSuit(key, animate, ownParts) {
    const parts = ownParts || FW_SUIT.PRESETS[key] || [];
    suitDemo.key = key;
    suitDemo.parts = parts.slice();
    const host = $('suit-demo-figure');
    for (const region of host.querySelectorAll('svg [data-part]')) {
      region.classList.toggle('is-on', parts.indexOf(region.getAttribute('data-part')) !== -1);
    }
    for (const callout of host.querySelectorAll('.callout')) {
      callout.classList.toggle('is-on', parts.indexOf(callout.getAttribute('data-for')) !== -1);
    }
    const preset = presetOf(parts);
    for (const button of $('suit-toggle').children) {
      const on = button.dataset.suit === preset;
      button.classList.toggle('active', on);
      button.setAttribute('aria-checked', on ? 'true' : 'false');
      button.tabIndex = on || (!preset && button === $('suit-toggle').firstElementChild) ? 0 : -1;
    }
    // The same switch moves the score: the ring counts from what it shows to
    // this outfit's score, with how much it changed under it.
    const result = suitDemo.suits && (suitDemo.suits[outfitToken(parts)] || (!ownParts && suitDemo.suits[key]));
    if (!result) return;
    if (result.hours && hoursData) renderHours(hoursData, true);
    fsi.target = result;
    if (!$('fsi-demo').classList.contains('is-closed')) return; // counts to it when the ring closes
    const to = Number(result.score);
    const from = fsi.shown === null ? to : fsi.shown;
    const delta = $('fsi-ring-delta');
    const diff = Math.round((to - from) * 10) / 10;
    delta.textContent = diff ? `${diff > 0 ? '▲' : '▼'} ${Math.abs(diff).toFixed(1)}` : '';
    delta.className = `fsi-ring-delta${diff > 0 ? ' is-up' : diff < 0 ? ' is-down' : ''}`;
    if (diff) {
      void delta.offsetWidth; // restart the flash
      delta.classList.add('is-flash');
    }
    if (fsi.stopCount) fsi.stopCount();
    fsi.stopCount = countTo(from, to, animate ? 650 : 0, paintFsiNumber);
  }

  /** The three outfits take turns while the figure is on screen, until one
      is picked; pointing at it holds the turn. */
  function scheduleSuits() {
    clearTimeout(suitDemo.timer);
    if (suitDemo.held || !suitDemo.visible || suitDemo.hover || still()) return;
    suitDemo.timer = setTimeout(() => {
      const next = EXAMPLE[(EXAMPLE.indexOf(suitDemo.key) + 1) % EXAMPLE.length];
      showSuit(next, true);
      scheduleSuits();
    }, ROTATE_MS);
  }

  function renderSuitExample(data) {
    const block = data.featured;
    suitDemo.suits = (block && block.by_suit && block.by_suit.suits) || null;

    const toggle = $('suit-toggle');
    toggle.innerHTML = '';
    for (const key of EXAMPLE) {
      const button = el('button', null, FW_SUIT.presetName(key));
      button.type = 'button';
      button.dataset.suit = key;
      button.setAttribute('role', 'radio');
      button.addEventListener('click', () => {
        suitDemo.held = true; // picked: no more turns
        clearTimeout(suitDemo.timer);
        showSuit(key, true);
      });
      toggle.append(button);
    }

    const host = $('suit-demo-figure');
    const draw = host.querySelector('svg')
      ? Promise.resolve()
      : FW_SUIT.drawStatic(host, FW_SUIT.PRESETS[suitDemo.key]).then(() => addCallouts(host));
    draw.then(() => {
      // Names follow the language: redraw the labels.
      for (const label of host.querySelectorAll('.callout')) {
        label.querySelector('text').textContent = FW_SUIT.partName(label.getAttribute('data-for'));
      }
      wireFigure(host);
      if (suitDemo.parts && !presetOf(suitDemo.parts)) showSuit(suitDemo.key, false, suitDemo.parts);
      else showSuit(suitDemo.key, false);
      scheduleSuits();
    });
  }

  /** A part of the figure, or its label, puts that part on or takes it off
      (2026-11-23): the ring scores the outfit made that way. */
  function wireFigure(host) {
    if (host.dataset.wired) return;
    host.dataset.wired = '1';
    const toggle = (part) => {
      if (!part) return;
      suitDemo.held = true; // picked: no more turns
      clearTimeout(suitDemo.timer);
      const parts = (suitDemo.parts || FW_SUIT.PRESETS[suitDemo.key] || []).slice();
      const at = parts.indexOf(part);
      if (at === -1) parts.push(part);
      else parts.splice(at, 1);
      showSuit(presetOf(parts) || suitDemo.key, true, parts);
    };
    host.addEventListener('click', (event) => {
      const target = event.target.closest('[data-part], .callout');
      if (target) toggle(target.getAttribute('data-part') || target.getAttribute('data-for'));
    });
    for (const callout of host.querySelectorAll('.callout')) {
      callout.setAttribute('tabindex', '0');
      callout.setAttribute('role', 'button');
      callout.setAttribute('aria-label', FW_SUIT.partName(callout.getAttribute('data-for')));
      callout.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          toggle(callout.getAttribute('data-for'));
        }
      });
    }
  }

  function initSuitDemo() {
    const demo = $('suit-demo');
    const toggle = $('suit-toggle');
    if (!demo) return;
    // Pointing at the figure, the ring or the switch holds the turn.
    for (const node of [demo, $('fsi-demo'), toggle]) {
      node.addEventListener('mouseenter', () => { suitDemo.hover = true; clearTimeout(suitDemo.timer); });
      node.addEventListener('mouseleave', () => { suitDemo.hover = false; scheduleSuits(); });
    }
    // Arrow keys move along the radio group, as a radio group should.
    toggle.addEventListener('keydown', (event) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const next = EXAMPLE[(EXAMPLE.indexOf(suitDemo.key) + step + EXAMPLE.length) % EXAMPLE.length];
      suitDemo.held = true;
      showSuit(next, true);
      const button = toggle.querySelector(`[data-suit="${next}"]`);
      if (button) button.focus();
    });
    if (!window.IntersectionObserver) return;
    new IntersectionObserver((entries) => {
      for (const entry of entries) {
        suitDemo.visible = entry.isIntersecting;
        if (suitDemo.visible) scheduleSuits();
        else clearTimeout(suitDemo.timer);
      }
    }, { threshold: 0.3 }).observe($('how'));
  }

  /* ---------- 3: hour by hour ---------- */

  /* The featured convention's next 24 hours, drawn by the event page's own
     chart (chart.js, renderStrip): the bars grow in each time the chart
     comes into view. */
  const hoursDemo = { visible: false };

  /** The bar and the part rows under it, wiping in together. */
  function growHours() {
    const grown = [$('hours-demo')].concat(Array.from(document.querySelectorAll('#hours-grid .hours-cells')));
    for (const node of grown) node.classList.remove('is-grown');
    if (!hoursDemo.visible) return;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      for (const node of grown) node.classList.add('is-grown');
    }));
  }

  /** The next 24 hours as one bar in the index colours (chart.js,
      renderPill, as on the widget), the hours under it every six. */
  let hoursData = null;

  /** The hours scored for the outfit on show (2026-11-30: the bar stayed
      the full suit's whatever was picked). The example day sends each
      outfit's scores as columns (app/howdemo.py, _hour_columns); laid over
      the shared hours they make that outfit's day. */
  function outfitHours(hours) {
    const parts = suitDemo.parts || FW_SUIT.PRESETS[suitDemo.key] || [];
    const own = suitDemo.suits && suitDemo.suits[outfitToken(parts)];
    const cols = own && own.hours;
    if (!cols || !cols.score || cols.score.length !== hours.length) return hours;
    return hours.map((hour, i) => {
      const score = cols.score[i];
      const mine = {};
      for (const key of Object.keys(cols.parts || {})) mine[key] = cols.parts[key][i];
      return Object.assign({}, hour, {
        score,
        color: typeof score === 'number' ? EFW.scoreColor(score) : null,
        parts: mine,
        costs_most: (cols.costs_most || [])[i] || null,
      });
    });
  }

  /** `swap`: the outfit changed, the bar already on show takes the new
      colours without wiping in again. */
  function renderHours(data, swap) {
    const host = $('hours-demo');
    const block = $('how-hours');
    if (!host || !block || !data) return;
    hoursData = data;
    const featured = data.featured;
    const event = featured && (data.events || []).find((e) => e.slug === featured.slug);
    const hours = outfitHours((featured && featured.next_hours) || []);
    block.hidden = !hours.length;
    if (!hours.length) return;
    EFW.renderPill(host, hours, { markNow: !data.demo, label: T('home.hoursTitle') });
    const ticks = $('hours-ticks');
    ticks.innerHTML = '';
    hours.forEach((hour, i) => {
      if (i % 6) return;
      const tick = el('span', null, EFW_I18N.time(hour.time));
      tick.style.left = `${(i / hours.length) * 100}%`;
      ticks.append(tick);
    });
    $('hours-caption').textContent = data.demo ? T('home.hoursDemo') : (event && (event.short_name || event.name)) || '';
    renderHourParts(hours, data.weights || [], swap && host.classList.contains('is-grown'));
    if (!swap) growHours();
  }

  /** Under the bar: a row per part, heaviest first, each hour in the colour
      of that part's own score, the part that cost the hour the most ringed
      (app/fsi.py, costliest). The same picture as "What set each hour" on
      an event's page. */
  function renderHourParts(hours, weights, grown) {
    const grid = $('hours-grid');
    for (const old of grid.querySelectorAll('.hours-part')) old.remove();
    const parts = weights.filter((w) => w.weight > 0).sort((a, b) => b.weight - a.weight);
    const known = hours.some((hour) => hour.parts && Object.keys(hour.parts).length);
    $('how-hours').classList.toggle('has-parts', known && parts.length > 0);
    if (!known) return;
    const still = $('hours-demo').classList.contains('is-still');
    parts.forEach((part, row) => {
      const key = el('span', 'hours-key hours-part', part.label);
      const cells = el('div', 'hours-cells hours-part');
      cells.style.gridTemplateColumns = `repeat(${hours.length}, minmax(0, 1fr))`;
      cells.style.setProperty('--row', String(row));
      if (still || grown) cells.classList.add('is-grown', 'is-still');
      for (const hour of hours) {
        const value = hour.parts && hour.parts[part.key];
        const cell = el('i', 'cell');
        if (typeof value !== 'number') {
          cell.classList.add('is-empty');
        } else {
          cell.style.background = EFW.scoreColor(value);
          if (hour.costs_most === part.key) cell.classList.add('is-worst');
          cell.title = `${EFW_I18N.time(hour.time)}  ${part.label} ${value.toFixed(1)}`;
        }
        cells.append(cell);
      }
      grid.append(key, cells);
    });
  }

  function initHours() {
    const host = $('hours-demo');
    if (!host) return;
    if (!window.IntersectionObserver || still()) {
      hoursDemo.visible = true;
      host.classList.add('is-grown', 'is-still');
      return;
    }
    new IntersectionObserver((entries) => {
      for (const entry of entries) {
        hoursDemo.visible = entry.isIntersecting;
        if (entry.isIntersecting) growHours();
        else host.classList.remove('is-grown');
      }
    }, { threshold: 0.5 }).observe($('how-hours')); // not the bar: its clip hides it from the observer
  }

  /* ------------------------------------------------------------ events */

  /** The event's icon -- its logo, or for a single date the date -- as a
      link to its forecast. */
  /* ---------- Hover cards (2026-11-23) ----------
     Pointing at a day shows its summary in a small card above it: the score
     and its range, temperatures, rain, gusts, cloud, the best hour. On the
     crystal ball it says what the numbers are: an approximation from past
     years, nowhere near a forecast. One card for the page, built on demand. */
  const tips = new WeakMap();
  let tipNode = null;
  let tipFor = null;

  function setTip(node, build) {
    tips.set(node, build);
    node.classList.add('has-tip');
    node.removeAttribute('title');
  }

  function showTip(target) {
    const build = tips.get(target);
    if (!build) return;
    if (!tipNode) {
      tipNode = el('div', 'day-tip');
      tipNode.setAttribute('role', 'tooltip');
      document.body.append(tipNode);
    }
    tipFor = target;
    tipNode.innerHTML = '';
    tipNode.append(build());
    tipNode.hidden = false;
    const box = target.getBoundingClientRect();
    const own = tipNode.getBoundingClientRect();
    const left = Math.max(8, Math.min(window.innerWidth - own.width - 8, box.left + box.width / 2 - own.width / 2));
    let top = box.top - own.height - 10;
    const below = top < 8;
    if (below) top = box.bottom + 10;
    tipNode.classList.toggle('is-below', below);
    tipNode.style.left = `${left}px`;
    tipNode.style.top = `${top}px`;
    tipNode.style.setProperty('--arrow', `${box.left + box.width / 2 - left}px`);
  }

  function hideTip() {
    if (tipNode) tipNode.hidden = true;
    tipFor = null;
  }

  function initTips() {
    document.addEventListener('mouseover', (event) => {
      const target = event.target.closest && event.target.closest('.has-tip');
      if (target === tipFor) return;
      if (target) showTip(target);
      else hideTip();
    });
    document.addEventListener('focusin', (event) => {
      const target = event.target.closest && event.target.closest('.has-tip');
      if (target) showTip(target);
    });
    document.addEventListener('focusout', hideTip);
    window.addEventListener('scroll', hideTip, { passive: true });
    // Above the row's own link, a day still opens its event when clicked.
    document.addEventListener('click', (event) => {
      const target = event.target.closest && event.target.closest('.ov-row .has-tip');
      if (!target || event.target.closest('a')) return;
      const link = target.closest('.ov-row').querySelector('.ov-stretch');
      if (link) link.click();
    });
  }

  function tipRow(list, name, value) {
    if (value === null || value === undefined || value === '') return;
    list.append(el('dt', null, name), el('dd', null, value));
  }

  function tipHead(day) {
    const head = el('p', 'day-tip-head');
    head.append(
      el('b', null, dayLabel(day.date, { day: 'numeric', month: 'short' })),
      document.createTextNode(` ${roleName(day)}`)
    );
    return head;
  }

  /** A forecast day's summary. */
  function forecastTip(day) {
    return () => {
      const frag = document.createDocumentFragment();
      frag.append(tipHead(day));
      const sum = day.summary;
      if (day.source === 'past') {
        frag.append(el('p', 'day-tip-note', T('status.dayPast')));
        return frag;
      }
      if (!sum) {
        frag.append(el('p', 'day-tip-note', T('tip.noForecast')));
        return frag;
      }
      const verdict = el('p', 'day-tip-verdict');
      const chip = el('span', 'day-tip-score', Number(sum.score).toFixed(1));
      tint(chip, sum.color);
      verdict.append(chip, el('b', null, sum.label));
      if (typeof sum.score_min === 'number' && sum.score_max !== sum.score_min) {
        verdict.append(el('span', 'day-tip-range', T('tip.range', { lo: sum.score_min.toFixed(1), hi: sum.score_max.toFixed(1) })));
      }
      frag.append(verdict);
      const list = el('dl', 'day-tip-list');
      if (typeof sum.temp_min === 'number') {
        tipRow(list, T('home.factTemp'), sum.temp_min === sum.temp_max
          ? EFW_I18N.temp(sum.temp_max, 0)
          : T('tip.tempRange', { lo: EFW_I18N.temp(sum.temp_min, 0), hi: EFW_I18N.temp(sum.temp_max, 0) }));
      }
      if (typeof sum.precipitation_prob === 'number') tipRow(list, T('home.factRain'), T('tip.rainUpTo', { p: Math.round(sum.precipitation_prob) }));
      if (typeof sum.gust_max === 'number') tipRow(list, T('tip.gusts'), T('tip.upTo', { v: EFW_I18N.wind(sum.gust_max) }));
      if (typeof sum.cloud_mean === 'number') tipRow(list, T('tip.cloud'), `${sum.cloud_mean}%`);
      if (sum.best_at) tipRow(list, T('tip.best'), EFW_I18N.time(sum.best_at));
      frag.append(list);
      if (sum.advice) frag.append(el('p', 'day-tip-note', sum.advice));
      return frag;
    };
  }

  /** The crystal ball's typical week, with what it is not. */
  function crystalTip(event, lr, day) {
    return () => {
      const frag = document.createDocumentFragment();
      if (day) frag.append(tipHead(day));
      const L = FW_LONGRANGE.L;
      const verdict = el('p', 'day-tip-verdict');
      if (typeof lr.score === 'number') {
        const chip = el('span', 'day-tip-score', lr.score.toFixed(1));
        if (lr.color) tint(chip, lr.color);
        verdict.append(chip);
      }
      verdict.append(el('b', null, L('lr.typically', { label: lr.label })));
      frag.append(verdict);
      const list = el('dl', 'day-tip-list');
      for (const fact of lr.facts || []) {
        tipRow(list, T(FACT_NAMES[fact.key]), fact.note ? `${fact.value}, ${fact.note}` : fact.value);
      }
      frag.append(list);
      const warn = el('p', 'day-tip-warn');
      const opens = (window.FW_LONGRANGE && FW_LONGRANGE.opensAt(event)) || event.opens_at;
      warn.append(el('b', null, L('lr.tipTitle')), document.createTextNode(` ${L('lr.tipText', { n: daysUntil(opens) })}`));
      frag.append(warn);
      return frag;
    };
  }

  /** Today's date (YYYY-MM-DD) where the event is. */
  function todayIn(timeZone) {
    try {
      return new Date().toLocaleDateString('en-CA', { timeZone: timeZone || undefined });
    } catch (error) {
      return new Date().toLocaleDateString('en-CA');
    }
  }

  /** How far along an event under way is: "Day 2 of 4", or "Until 02:00"
      for an evening, and the share of it gone by. */
  function liveInfo(event) {
    const span = event.preview || event;
    const start = new Date(span.start).getTime();
    const end = new Date(span.end).getTime();
    const frac = end > start ? Math.max(0, Math.min(1, (Date.now() - start) / (end - start))) : 0;
    let text = T('status.live');
    if (event.all_day) {
      const today = todayIn(event.timezone);
      const days = event.days || [];
      const day = days.find((d) => d.date === today);
      const total = days.filter((d) => d.role === 'day').length;
      if (day && day.role === 'day' && day.number) text = T('live.day', { n: day.number, m: total });
      else if (day && day.role === 'arrival') text = T('live.arrival');
      else if (day && day.role === 'departure') text = T('live.departure');
    } else if (Date.now() < end) {
      text = T('live.until', { time: EFW_I18N.time(new Date(end)) });
    }
    return { text, frac };
  }

  function iconLink(event, className) {
    const link = el('a', className);
    link.href = pageLink(event);
    link.tabIndex = -1; // the name is the link for the keyboard; this is for the mouse
    link.setAttribute('aria-hidden', 'true');
    if (event.tier === 'convention') {
      const logo = el('img');
      logo.src = (event.partner && event.partner.logo) || '/partners/placeholder.svg';
      logo.alt = '';
      logo.loading = 'lazy';
      link.append(logo);
    } else {
      link.classList.add('is-date');
      const start = new Date(event.start);
      link.append(
        el('b', null, start.toLocaleDateString(locale(), { day: 'numeric' })),
        el('span', null, start.toLocaleDateString(locale(), { month: 'short' }))
      );
    }
    return link;
  }

  /** One event, one row: icon, name, when and where, then its days. */
  function eventRow(event) {
    const row = el('article', `ov-row tier-${event.tier}`);
    row.dataset.status = event.status;
    row.dataset.city = (event.location && (event.location.city || event.location.name)) || event.name;
    const body = el('div', 'ov-row-body');
    const title = el('h3', 'ov-row-title');
    const link = el('a', 'ov-stretch', event.name);
    link.href = pageLink(event);
    title.append(link, badges(event));
    const meta = el('p', 'ov-meta');
    meta.append(el('span', null, when(event)));
    if (event.tbc) meta.append(el('span', 'ov-tbc', T('ov.tbc')));
    if (event.remote) meta.append(viaLine(event));
    meta.append(el('span', null, placeLine(event)));
    body.append(title, meta);

    const weather = el('div', 'ov-row-weather');
    if (window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event)) {
      // Too far for a forecast (or a preview standing in): what it is
      // typically like, and when the hourly forecast starts. No ball here:
      // the legend says what the violet means (round 8, 2026-11-23).
      // One wide box where the days would go (picked 2026-11-23).
      const lr = FW_LONGRANGE.model(event);
      const box = el('div', 'lr-row-crystal is-box');
      const verdict = el('span', 'lr-typ is-box', lr.ready ? FW_LONGRANGE.L('lr.typically', { label: lr.label }) : '…');
      if (lr.color) tint(verdict, lr.color);
      verdict.style.setProperty('--n', String((event.days || []).length || 4));
      if (lr.ready) setTip(verdict, crystalTip(event, lr, null));
      box.append(verdict, countdown(event, 'ov-status'));
      weather.append(box);
    } else if (event.days && event.days.length) {
      weather.append(dayStrip(event));
    } else {
      const state = statusLine(event);
      if (event.status === 'locked') state.textContent = T('status.lockedShort', { date: opensOn(event) });
      weather.append(state);
    }
    row.append(iconLink(event, 'ov-row-icon'), body, weather);
    const crystalRow = window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event);
    if (event.status === 'live' && !crystalRow) {
      row.classList.add('is-live');
    }
    if (event.website) {
      const site = external(event.website, '↗', 'ov-site ov-site-icon press is-round');
      site.setAttribute('aria-label', `${T('ov.website')}: ${event.name}`);
      site.title = T('ov.website');
      row.append(site);
    }
    return row;
  }

  /* ------------------------------------------------------------ explorer

     The events by region (2026-11-29). The map starts on the whole globe,
     turning very slowly, one ball per continent (an empty one too); a click
     flies to that continent and lists its events by attendance. Where
     cities would sit on top of one another, their country is one more ball
     to click. Back to the globe from the bar or the map; a search finds an
     event by name, city or country from anywhere.

     A dot's colour says what the event can be told: the score's colour once
     the forecast reaches it, the crystal ball's violet before that, and the
     climate's orange more than a month out (the "super crystal ball", which
     is mostly climate). */

  const CLIMATE_C = '#f97316';
  const CRYSTAL_C = '#8b5cf6';
  const CONTINENTS = [
    { key: 'EU', lat: 50, lon: 14 },
    { key: 'NA', lat: 44, lon: -100 },
    { key: 'SA', lat: -16, lon: -60 },
    { key: 'AF', lat: 5, lon: 20 },
    { key: 'AS', lat: 36, lon: 100 },
    { key: 'OC', lat: -25, lon: 137 },
  ];
  const COUNTRY_CONTINENT = (() => {
    const table = {
      EU: 'AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB UK GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SJ SK SM UA VA XK TR',
      NA: 'US CA MX GL BM PM GT BZ SV HN NI CR PA CU DO HT JM BS BB TT PR AG DM GD KN LC VC AW CW SX BQ KY TC VG VI AI MS MQ GP BL MF',
      SA: 'AR BO BR CL CO EC GY PY PE SR UY VE GF FK',
      AF: 'DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU MA MZ NA NE NG RW ST SN SC SL SO ZA SS SD TZ TG TN UG ZM ZW RE YT EH SH',
      OC: 'AU NZ FJ PG SB VU NC PF WS TO KI FM MH PW NR TV GU MP AS CK NU',
      AS: 'AF AM AZ BH BD BT BN KH CN GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TM AE UZ VN YE',
    };
    const out = {};
    for (const key of Object.keys(table)) for (const code of table[key].split(' ')) out[code] = key;
    return out;
  })();

  /** The event's continent: by its country, else roughly by where it is. */
  function continentOf(event) {
    const loc = event.location || {};
    const code = String(loc.country || '').toUpperCase();
    if (COUNTRY_CONTINENT[code]) return COUNTRY_CONTINENT[code];
    const lat = loc.latitude;
    const lon = loc.longitude;
    if (typeof lat !== 'number' || typeof lon !== 'number') return null;
    if (lon < -25) return lat > 12 ? 'NA' : 'SA';
    if (lon > 110 && lat < -8) return 'OC';
    if (lat < 36 && lon < 52 && lon > -20) return 'AF';
    if (lon > 40) return 'AS';
    return 'EU';
  }

  function continentName(key) {
    return T(`ex.continent.${key}`);
  }

  function countryName(code) {
    const iso = code === 'UK' ? 'GB' : code;
    try {
      return new Intl.DisplayNames([EFW_I18N.getLang()], { type: 'region' }).of(iso) || code;
    } catch (error) {
      return code;
    }
  }

  /** What the event's dot says: climate, crystal ball, or its score. */
  function eventColor(event) {
    const lr = event.long_range;
    const tier = lr && lr.tier;
    const crystal = window.FW_LONGRANGE && FW_LONGRANGE.crystalFirst(event);
    const color = event.summary && event.summary.color;
    if (!crystal && color && event.status !== 'locked' && event.status !== 'longrange') return color;
    if (tier === 'super_crystal_ball') return CLIMATE_C;
    if (tier === 'crystal_ball' || tier === 'long_range') return CRYSTAL_C;
    if (event.status === 'locked') return CLIMATE_C;
    return color || CRYSTAL_C;
  }

  /** Biggest first; without a head count, by date after them. */
  function byAttendance(a, b) {
    const n = (e) => Number(e.attendance) || 0;
    return (n(b) - n(a)) || (new Date(a.start) - new Date(b.start));
  }

  function fold(text) {
    return String(text || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  function matches(event, query) {
    const loc = event.location || {};
    const hay = [event.name, event.short_name, loc.city, loc.name, loc.country, loc.country && countryName(loc.country)]
      .map(fold).join(' ');
    return fold(query).split(/\s+/).filter(Boolean).every((word) => hay.indexOf(word) !== -1);
  }

  const ex = { level: 'world', continent: null, country: null, query: '', back: null, spinLon: 10, flying: null };

  function located(events) {
    return (events || []).filter((e) => e.location && typeof e.location.latitude === 'number');
  }

  /** The events the current level shows, in the list's order. */
  function levelEvents(events) {
    let list = located(events);
    if (ex.level === 'search') list = (events || []).filter((e) => matches(e, ex.query));
    else if (ex.level === 'continent') list = list.filter((e) => continentOf(e) === ex.continent);
    else if (ex.level === 'country') list = list.filter((e) => (e.location.country || '') === ex.country);
    return list.slice().sort(byAttendance);
  }

  function continentStats(events) {
    return CONTINENTS.map((c) => {
      const members = located(events).filter((e) => continentOf(e) === c.key).sort(byAttendance);
      return Object.assign({}, c, { members, name: continentName(c.key) });
    }).sort((a, b) => (b.members.length - a.members.length) || a.name.localeCompare(b.name));
  }

  function countLine(members) {
    const cons = members.filter((e) => e.tier === 'convention').length;
    const other = members.length - cons;
    const bits = [];
    if (cons) bits.push(T(cons === 1 ? 'ex.oneCon' : 'ex.cons', { n: cons }));
    if (other) bits.push(T(other === 1 ? 'ex.oneEvent' : 'ex.events', { n: other }));
    return bits;
  }

  /** A continent as a row of the list: its ball, its name, how many. */
  function continentRow(stat) {
    const row = el('article', 'ov-row ex-continent');
    row.dataset.continent = stat.key;
    const ballIcon = el('span', 'ex-ball');
    ballIcon.style.setProperty('--ring', stat.members.length
      ? `conic-gradient(${stat.members.map((e, i, all) => `${eventColor(e)} ${(i / all.length) * 100}% ${((i + 1) / all.length) * 100}%`).join(', ')})`
      : 'none');
    ballIcon.append(el('b', null, String(stat.members.length)));
    const body = el('div', 'ov-row-body');
    const title = el('h3', 'ov-row-title');
    const meta = el('p', 'ov-meta');
    if (stat.members.length) {
      const open = el('button', 'ov-stretch ex-open', stat.name);
      open.type = 'button';
      open.addEventListener('click', () => goContinent(stat.key));
      title.append(open);
      for (const bit of countLine(stat.members)) meta.append(el('span', 'ex-pill', bit));
      const names = stat.members.slice(0, 3).map((e) => e.short_name || e.name).join(', ');
      meta.append(el('span', 'ex-names', names + (stat.members.length > 3 ? ' …' : '')));
    } else {
      row.classList.add('is-empty');
      title.append(el('span', null, stat.name));
      meta.append(el('span', null, T('ex.none')));
      const join = el('a', 'ex-join', T('ex.yours'));
      join.href = '/#run';
      meta.append(join);
    }
    body.append(title, meta);
    row.append(ballIcon, body);
    if (stat.members.length) row.append(el('span', 'ex-chevron', '›'));
    return row;
  }

  function renderCrumbs() {
    const host = $('ex-crumbs');
    if (!host) return;
    host.innerHTML = '';
    const step = (label, go) => {
      const node = go ? el('button', 'ex-crumb', label) : el('span', 'ex-crumb is-here', label);
      if (go) {
        node.type = 'button';
        node.addEventListener('click', go);
      } else node.setAttribute('aria-current', 'page');
      host.append(node);
    };
    const sep = () => host.append(el('span', 'ex-sep', '›'));
    const atWorld = ex.level === 'world';
    step(T('ex.world'), atWorld ? null : goWorld);
    if (ex.level === 'continent' || ex.level === 'country') {
      sep();
      step(continentName(ex.continent), ex.level === 'country' ? () => goContinent(ex.continent) : null);
    }
    if (ex.level === 'country') {
      sep();
      step(countryName(ex.country), null);
    }
    if (ex.level === 'search') {
      sep();
      step(T('ex.searchFor', { q: ex.query }), null);
    }
    const reset = $('ex-reset');
    if (reset) reset.hidden = atWorld;
  }

  function renderEvents(data) {
    const host = $('events-list');
    host.innerHTML = '';
    renderCrumbs();
    const events = data.events || [];
    if (ex.level === 'world') {
      host.classList.add('is-world');
      if (!located(events).length && !events.length) host.append(el('p', 'ov-empty', T('ov.noEvents')));
      for (const stat of continentStats(events)) host.append(continentRow(stat));
      return;
    }
    host.classList.remove('is-world');
    const list = levelEvents(events);
    if (!list.length) {
      host.append(el('p', 'ov-empty', ex.level === 'search' ? T('ex.noMatch', { q: ex.query }) : T('ov.noEvents')));
      return;
    }
    for (const event of list) host.append(eventRow(event));
  }

  /* ---------- the map of the explorer ---------- */

  let mapSize = '';
  const mapOptions = () => ({
    pad: 0.32, // the edges fade out: keep the cities in the clear middle
    minFrame: false,
    stack: ex.level !== 'country',
    colorOf: eventColor,
    countryName,
    onCountry: goCountry,
    countLabel: (n) => T('home.mapCount', { n }),
    describe: when,
    onHover: (city) => {
      for (const row of document.querySelectorAll('#events-list .ov-row')) {
        row.classList.toggle('is-lit', city !== null && row.dataset.city === city);
      }
    },
  });

  function globeBalls(events) {
    return continentStats(events).map((stat) => ({
      key: stat.key,
      name: stat.name,
      lat: stat.lat,
      lon: stat.lon,
      count: stat.members.length,
      colors: stat.members.map(eventColor),
      sub: stat.members.length ? countLine(stat.members).join(', ') : T('ex.none'),
      aria: `${stat.name}: ${stat.members.length ? stat.members.map((e) => e.name).join(', ') : T('ex.none')}`,
    }));
  }

  function lightContinent(key) {
    for (const row of document.querySelectorAll('#events-list .ex-continent')) {
      row.classList.toggle('is-lit', key !== null && row.dataset.continent === key);
    }
  }

  /** Draw the level as it is, with no flight (a new load, a resize). */
  function renderMap(data) {
    const host = $('still-map');
    if (!host || !window.FW_STILLMAP) return;
    mapSize = `${host.clientWidth}x${host.clientHeight}`;
    if (ex.flying) return; // the flight draws its end itself
    const done = () => { if (initWorld.redraw) initWorld.redraw(); }; // the globe draws this view
    if (ex.level === 'world') {
      FW_STILLMAP.load().then(() => {
        FW_STILLMAP.globe(host, globeBalls(data.events), { lon0: ex.spinLon, onPick: goContinent, onHover: lightContinent });
        done();
        spinGlobe();
      }).catch((error) => console.warn('Weatherfur: no map', error));
      return;
    }
    const list = levelEvents(data.events).filter((e) => e.location && typeof e.location.latitude === 'number');
    FW_STILLMAP.render(host, list, mapOptions()).then(done)
      .catch((error) => console.warn('Weatherfur: no map', error));
  }

  /** From the view on show to the level's, then the level drawn. */
  function flyTo(target, finish) {
    const host = $('still-map');
    const from = host.fwView;
    if (!from || still() || !initWorld.paint) {
      finish();
      return;
    }
    host.classList.add('is-flying');
    const dLon = ((target.lon0 - from.lon0 + 540) % 360) - 180;
    const t0 = performance.now();
    const ms = 900;
    const token = {};
    ex.flying = token;
    const balls = host.fwBalls;
    const step = (now) => {
      if (ex.flying !== token) return;
      const k = Math.min(1, (now - t0) / ms);
      const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      host.fwView = {
        lon0: from.lon0 + dLon * e,
        lat0: from.lat0 + (target.lat0 - from.lat0) * e,
        radius: Math.exp(Math.log(from.radius) + (Math.log(target.radius) - Math.log(from.radius)) * e),
        ox: from.ox + (target.ox - from.ox) * e,
        oy: from.oy + (target.oy - from.oy) * e,
        sea: (from.sea || 0) + ((target.sea || 0) - (from.sea || 0)) * e,
        k: target.k,
      };
      if (balls) FW_STILLMAP.place(host);
      initWorld.paint();
      if (k < 1) requestAnimationFrame(step);
      else {
        ex.flying = null;
        host.classList.remove('is-flying');
        finish();
      }
    };
    requestAnimationFrame(step);
  }

  function goLevel(change) {
    const host = $('still-map');
    change();
    if (latest) renderEvents(latest);
    else renderCrumbs();
    if (!host || !latest || !window.FW_STILLMAP) return;
    stopSpin();
    const finish = () => renderMap(latest);
    FW_STILLMAP.load().then(() => {
      let target;
      if (ex.level === 'world') target = FW_STILLMAP.globeView(host, ex.spinLon);
      else {
        const list = levelEvents(latest.events).filter((e) => e.location && typeof e.location.latitude === 'number');
        if (!list.length) return;
        target = FW_STILLMAP.viewFor(host, list, mapOptions()).view;
      }
      flyTo(target, finish);
    }).catch(() => {});
  }

  function goWorld() {
    goLevel(() => {
      ex.level = 'world';
      ex.continent = null;
      ex.country = null;
      ex.query = '';
      const search = $('ex-search');
      if (search) search.value = '';
    });
  }

  function goContinent(key) {
    goLevel(() => {
      ex.level = 'continent';
      ex.continent = key;
      ex.country = null;
    });
  }

  function goCountry(code) {
    goLevel(() => {
      const one = latest && located(latest.events).find((e) => e.location.country === code);
      ex.continent = one ? continentOf(one) : ex.continent;
      ex.level = 'country';
      ex.country = code;
    });
  }

  /* ---------- the slow turn ---------- */

  const SPIN_DEG_S = 2; // a whole turn in three minutes
  const spin = { frame: null, last: 0, visible: false, held: false };

  function spinGlobe() {
    if (spin.frame || still() || ex.level !== 'world') return;
    const host = $('still-map');
    const tick = (now) => {
      spin.frame = null;
      if (ex.level !== 'world' || !host.fwBalls) return;
      const leaving = host.classList.contains('is-leaving');
      if (!spin.visible || spin.held || leaving || document.hidden) {
        // Resting: the flight to "Your con" starts from the view as it is.
        if (spin.last && initWorld.redraw) initWorld.redraw();
        spin.last = 0;
        return;
      }
      const dt = spin.last ? Math.min(0.1, (now - spin.last) / 1000) : 0;
      spin.last = now;
      ex.spinLon = ((ex.spinLon - dt * SPIN_DEG_S + 540) % 360) - 180;
      host.fwView = Object.assign({}, host.fwView, { lon0: ex.spinLon });
      FW_STILLMAP.place(host);
      if (initWorld.paint) initWorld.paint();
      spin.frame = requestAnimationFrame(tick);
    };
    spin.frame = requestAnimationFrame(tick);
  }

  function stopSpin() {
    if (spin.frame) cancelAnimationFrame(spin.frame);
    spin.frame = null;
    spin.last = 0;
  }

  function initExplorer() {
    const host = $('still-map');
    const search = $('ex-search');
    const reset = $('ex-reset');
    if (reset) reset.addEventListener('click', goWorld);
    if (host) {
      // Pointing at the globe holds it, so a ball stays where it is clicked.
      host.addEventListener('mouseenter', () => { spin.held = true; });
      host.addEventListener('mouseleave', () => { spin.held = false; spinGlobe(); });
      host.addEventListener('focusin', () => { spin.held = true; });
      host.addEventListener('focusout', () => { spin.held = false; spinGlobe(); });
      if (window.IntersectionObserver) {
        new IntersectionObserver((entries) => {
          for (const entry of entries) {
            spin.visible = entry.isIntersecting;
            if (spin.visible) spinGlobe();
          }
        }, { threshold: 0.35 }).observe(host);
      } else spin.visible = true;
    }
    document.addEventListener('visibilitychange', () => { if (!document.hidden) spinGlobe(); });
    if (search) {
      let timer = null;
      search.addEventListener('input', () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          const query = search.value.trim();
          if (query) {
            if (ex.level !== 'search') ex.back = { level: ex.level, continent: ex.continent, country: ex.country };
            if (query === ex.query && ex.level === 'search') return;
            goLevel(() => {
              ex.level = 'search';
              ex.query = query;
            });
          } else if (ex.level === 'search') {
            const back = ex.back || { level: 'world' };
            ex.back = null;
            goLevel(() => {
              ex.level = back.level;
              ex.continent = back.continent || null;
              ex.country = back.country || null;
              ex.query = '';
            });
          }
        }, 180);
      });
      search.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && search.value) {
          search.value = '';
          search.dispatchEvent(new Event('input'));
        }
      });
    }
  }

  function wireRowsToMap() {
    const list = $('events-list');
    const light = (row) => {
      if (row && row.dataset.continent) {
        lightBall(row.dataset.continent);
        return;
      }
      lightBall(null);
      FW_STILLMAP.highlight($('still-map'), row ? row.dataset.city : null);
    };
    list.addEventListener('mouseover', (event) => light(event.target.closest('.ov-row')));
    list.addEventListener('mouseleave', () => light(null));
    list.addEventListener('focusin', (event) => light(event.target.closest('.ov-row')));
    list.addEventListener('focusout', () => light(null));
  }

  function lightBall(key) {
    const host = $('still-map');
    for (const ball of host.querySelectorAll('.sm-ball.is-continent')) {
      ball.classList.toggle('is-lit', key !== null && ball.dataset.continent === key);
    }
    host.classList.toggle('has-lit-ball', key !== null);
  }

  function renderLegend(data) {
    const host = $('legend');
    host.innerHTML = '';
    for (const band of data.bands || []) {
      const item = el('span', 'item');
      const chip = el('span', 'chip');
      chip.style.setProperty('--c', band.color);
      item.append(chip, document.createTextNode(band.label));
      host.append(item);
    }
    // The violet ball means the crystal ball, here and only here in the list.
    const crystal = el('span', 'item is-crystal');
    const L = window.FW_LONGRANGE ? FW_LONGRANGE.L : T;
    crystal.append(el('span', 'lr-orb-mini'), document.createTextNode(L('lr.legendOutlook')));
    host.append(crystal);
    // Orange: more than a month out, mostly climate (2026-11-29).
    const climate = el('span', 'item is-climate');
    const chip = el('span', 'chip');
    chip.style.setProperty('--c', CLIMATE_C);
    climate.append(chip, document.createTextNode(T('ex.legendClimate')));
    host.append(climate);
  }

  /* ------------------------------------------------------------ page */

  function render(data) {
    if (!data) return;
    if (data.bands) EFW.setBands(data.bands);
    // The first full list after the fast card keeps the slide on show.
    renderFeatured(data, !fullSeen && Boolean(feat.data));
    fullSeen = true;
    renderTrust(data.partners || []);
    if (initWorld.setPins) initWorld.setPins(data.events);
    renderEvents(data);
    renderMap(data);
    renderLegend(data);

    const join = $('furcast-join');
    const joinUrl = data.site && data.site.furcaster_url;
    if (join && /^https?:\/\//.test(joinUrl || '')) join.href = joinUrl;

    const tips = $('tips');
    const tipUrl = data.site && data.site.tip_url;
    tips.hidden = !/^https?:\/\//.test(tipUrl || '');
    if (!tips.hidden) $('tips-link').href = tipUrl;

    // The front page's map is Natural Earth's alone (static/europe.js).
    const credit = $('map-credit');
    if (credit && window.FW_STILLMAP) credit.innerHTML = FW_STILLMAP.ATTRIBUTION;

    const meta = $('footer-meta');
    meta.innerHTML = '';
    meta.append(el('span', null, T('footer.updated', {
      when: EFW_I18N.dateTime(data.generated_at, { day: '2-digit', month: '2-digit', year: 'numeric' }),
    })));
  }

  /* "How it works" explains the score, so since 2026-11-29 it shows one
     made-up summer day (/api/howdemo, app/howdemo.py: fixed weather, real
     scoring) and is drawn as soon as that small answer is in, instead of
     waiting for every event to be scored (settled 2026-11-29). */
  let howDemo = null;

  function renderHow(data) {
    if (data.bands) EFW.setBands(data.bands);
    renderFsi(data);
    renderSuitExample(data);
    renderHours(data);
  }

  /** The example day's hours on today's date, at the same clock hours, so
      the hour labels read as a day (08:00 to 07:00) wherever one is. */
  function demoHours(payload) {
    const start = new Date();
    start.setHours(payload.start_hour || 0, 0, 0, 0);
    const hours = (payload.featured.next_hours || []).map((hour, i) => (
      Object.assign({}, hour, { time: new Date(start.getTime() + i * 3600 * 1000).toISOString() })
    ));
    return Object.assign({}, payload, { featured: Object.assign({}, payload.featured, { next_hours: hours }) });
  }

  async function loadDemo() {
    try {
      const response = await fetch(`/api/howdemo?lang=${EFW_I18N.getLang()}`);
      if (!response.ok) throw new Error(`server ${response.status}`);
      howDemo = demoHours(await response.json());
      renderHow(howDemo);
    } catch (error) {
      console.error('Weatherfur: example day failed', error);
    }
  }

  async function load() {
    lastLoadAt = Date.now();
    const suit = FW_SUIT.token(FW_SUIT.get());
    try {
      const response = await EFW_LOADING.track(
        fetch(`/api/events?lang=${EFW_I18N.getLang()}&suit=${encodeURIComponent(suit)}`, { cache: 'no-store' })
      );
      if (!response.ok) throw new Error(`server ${response.status}`);
      latest = await response.json();
      $('error').hidden = true;
      render(latest);
    } catch (error) {
      console.error('Weatherfur: front page failed', error);
      const box = $('error');
      box.hidden = false;
      box.textContent = `${T('ov.error')}: ${error.message}. ${T('app.retry')}`;
    }
  }

  function syncToggles() {
    for (const button of $('lang-switch').children) {
      button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
    }
    for (const button of $('unit-switch').children) {
      button.classList.toggle('active', button.dataset.unit === EFW_I18N.getUnit());
    }
    for (const button of $('clock-switch').children) {
      button.classList.toggle('active', button.dataset.clock === EFW_I18N.getClock());
    }
    for (const button of $('rain-switch').children) {
      button.classList.toggle('active', button.dataset.rain === EFW_I18N.getRain());
    }
    applyAttributes();
  }

  /** data-i18n covers text; titles and labels of controls are said here. */
  function applyAttributes() {
    EFW_I18N.apply();
    for (const node of document.querySelectorAll('[data-i18n-title]')) node.title = T(node.dataset.i18nTitle);
    for (const node of document.querySelectorAll('[data-i18n-aria]')) node.setAttribute('aria-label', T(node.dataset.i18nAria));
    for (const node of document.querySelectorAll('[data-i18n-placeholder]')) node.placeholder = T(node.dataset.i18nPlaceholder);
    for (const item of document.querySelectorAll('#rail [data-rail-key]')) {
      item.querySelector('span').textContent = T(item.dataset.railKey);
    }
  }

  /* ------------------------------------------------------------ two parts */

  /**
   * The page is two parts: one screen with the featured convention, then the
   * partners and the events. Moving between them should feel like turning a
   * page, not like a jump:
   *  - the top bar's height is known to the CSS, so the first screen is the
   *    window less the bar, and scrolling settles on the second part's top
   *    (scroll snapping, proximity only: it never fights a scroll);
   *  - as the first screen leaves, it fades and drifts up a little, and the
   *    cue at its foot goes;
   *  - the strip and the events come in as they scroll into view.
   * With reduced motion all of it is off except the layout.
   */
  function initParts() {
    const root = document.documentElement;
    const bar = document.querySelector('.topbar');
    const setBar = () => root.style.setProperty('--topbar-h', `${bar ? bar.offsetHeight : 0}px`);
    setBar();
    if (bar && window.ResizeObserver) new ResizeObserver(setBar).observe(bar);

    const still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still) return;

    const hero = $('top');
    let frame = null;
    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        const height = hero ? hero.offsetHeight : window.innerHeight;
        const p = Math.max(0, Math.min(1, window.scrollY / Math.max(1, height)));
        root.style.setProperty('--leave', p.toFixed(3));
      });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    if (!window.IntersectionObserver) return;
    root.classList.add('js-reveal');
    const seen = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add('is-in');
        seen.unobserve(entry.target);
      }
    }, { threshold: 0.12 });
    for (const node of document.querySelectorAll('[data-reveal]')) seen.observe(node);
  }

  /* ------------------------------------------------------------ fourteen days */

  /**
   * Two weeks ahead, told by scrolling. The section is several screens tall
   * and its stage stays put while it passes; how far it has passed (p, 0 to 1)
   * draws the line:
   *  - first a hairline fourteen days out, growing thicker towards the day,
   *    as the forecast gets sharper; the days count down; each mark lights
   *    as the line reaches it;
   *  - at the end the line swells until it fills the screen, in the colour of
   *    the furcasters' part, which follows without a seam.
   * The shape is one clip-path polygon, recomputed per frame. On a screen
   * taller than wide the line runs downwards. Without motion: the whole
   * line, nothing filled, no pinning (home.css, .ahead.is-still).
   */
  function initAhead() {
    const section = $('ahead');
    // The scrolling part (2026-11-30, branch ui): the intro before it is
    // read as a normal block; progress is measured on the track only.
    const track = $('ahead-track') || section;
    const axis = $('ahead-axis');
    const stage = $('ahead-stage');
    const line = $('ahead-line');
    if (!section || !stage || !line) return;
    const fill = line.querySelector('.ahead-fill');
    const count = $('ahead-n');
    const countWord = $('ahead-n-word'); // set here only: the language pass would undo it
    const marks = Array.prototype.slice.call(document.querySelectorAll('#ahead-marks li'));
    const motion = !still();
    section.classList.toggle('is-still', !motion);
    const clamp = (v) => Math.max(0, Math.min(1, v));
    const smooth = (t) => t * t * (3 - 2 * t);
    let frame = null;

    const poly = (points) => `polygon(${points.map((pt) => `${pt[0].toFixed(1)}px ${pt[1].toFixed(1)}px`).join(',')})`;

    function draw() {
      frame = null;
      const W = stage.clientWidth;
      const H = stage.clientHeight;
      if (!W || !H) return;
      let p = 0.7; // standing still: drawn to the day, not filled
      if (motion) {
        const bar = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--topbar-h')) || 0;
        const travel = Math.max(1, track.offsetHeight - stage.offsetHeight);
        // Not clamped below 0: the strip starts while the part is still
        // coming up, so there is no bare moment as it takes over the screen.
        p = Math.min(1, (bar - track.getBoundingClientRect().top) / travel);
      }
      const across = W >= H * 0.95;
      // A phone (2026-11-30, the user: the furcasters should come sooner):
      // drawn by just past half-way, filled soon after, and the furcasters
      // ride up over the filled screen (home.css, .ahead.is-quick).
      const quick = !across;
      section.classList.toggle('is-quick', quick && motion);
      stage.classList.toggle('is-down', !across);
      // (On a phone a short rest at the day before it fills, so "On the
      // day" can be read.)
      const d = clamp((p + 0.12) / (quick ? 0.56 : 0.78)); // how far it is drawn
      const f = motion ? smooth(clamp((p - (quick ? 0.5 : 0.7)) / (quick ? 0.18 : 0.26))) : 0; // how far it has filled the screen
      const len = across ? W : H;
      const wide = across ? H : W;
      // Where the parts sit along the strip: the climate from sC (orange,
      // 2026-11-29), the crystal ball from sA (violet), the forecast from s0
      // (fourteen days, the event page opens) to s1, the day. Across it: its
      // middle at c. The shape (settled 2026-11-29 over a skill-wide one):
      // wide beyond fourteen days (broad ranges only), closing as x² to its
      // narrowest there, then opening again as x²/a (a = 1) towards the day.
      // Down a phone the strip starts under the heading, wherever that ends
      // (it wraps to three or four lines), so the first words never sit on it.
      const copy = stage.querySelector('.ahead-copy');
      // (The marks are centred on their place: room for half the first one.)
      const head = !across && copy ? copy.offsetTop + copy.offsetHeight + 64 : 0;
      const top = across ? 0 : Math.max(H * 0.27, head);
      const span = H * 0.86 - top;
      const sC = across ? W * 0.04 : top;
      const sA = across ? W * 0.14 : top + span * 0.13;
      const s0 = across ? W * 0.26 : top + span * 0.29;
      const s1 = across ? W * 0.94 : H * 0.86;
      const start = sC;
      const c = across ? H * 0.64 : W * 0.14;
      const tMax = wide * 0.25;
      const tBeyond = wide * 0.3;
      const tMin = 6;
      const A = 1;
      const thick = (at) => {
        if (at < s0) {
          const x = clamp((s0 - at) / (s0 - sA));
          return tMin + (tBeyond - tMin) * x * x;
        }
        const u = clamp((at - s0) / (s1 - s0));
        return tMin + (tMax - tMin) * Math.min(1, (u * u) / A);
      };
      const along = (at) => clamp((at - s0) / (s1 - s0));
      const point = (at, offset) => (across ? [at, c + offset] : [c + offset, at]);
      const drawn = start + d * (s1 - start); // where the drawing has got to
      const N = 64;
      // Orange for the climate, violet for the crystal ball up to fourteen
      // days, the accent towards the day.
      line.style.setProperty('--grey-to', `${((s0 / len) * 100).toFixed(2)}%`);
      line.style.setProperty('--clim-to', `${((sA / len) * 100).toFixed(2)}%`);

      // At the end it swells until it fills the screen: the day's end first,
      // the flood running back along the strip, so it reads as the strip
      // growing, not a box.
      const cover = wide * 2.4;
      const from = start * (1 - f) - f * 10;
      const to = drawn + f * (len + 10 - drawn);
      const upper = [];
      const lower = [];
      for (let k = 0; k <= N; k += 1) {
        const at = from + (to - from) * (k / N);
        const x = along(at);
        const shown = drawn > start || f > 0;
        if (!across) {
          // Down a phone the strip widens to both screen edges at once, in
          // one smooth sweep from the bottom of the screen up, instead of
          // swelling round its middle into a lopsided, blocky shape
          // (2026-11-30).
          const g = smooth(clamp(f * 2.2 - (1 - at / H) * 1.2));
          const h = shown ? thick(at) / 2 : 0;
          upper.push(point(at, (-h + (-c - 10 + h) * g)));
          lower.push(point(at, (h + (W + 10 - c - h) * g)));
          continue;
        }
        const g = smooth(clamp(f * 1.7 - (1 - x) * 0.7));
        const t = shown ? thick(at) + (cover - thick(at)) * g : 0;
        upper.push(point(at, -t / 2));
        lower.push(point(at, t / 2));
      }
      line.style.clipPath = poly(upper.concat(lower.reverse()));
      line.style.setProperty('--ahead-dir', across ? '90deg' : '180deg');
      if (fill) fill.style.opacity = f.toFixed(3);
      stage.style.setProperty('--f', f.toFixed(3));

      // The time axis: from the climate's start to the day, under the line.
      if (axis) {
        axis.hidden = !across;
        if (across) {
          axis.style.left = `${sC}px`;
          axis.style.width = `${s1 - sC}px`;
          axis.style.top = `${H - 30}px`;
        }
      }

      const placeOf = (mark) => {
        const day = mark.dataset.day;
        const at = day === 'climate' ? sC : day === 'beyond' ? sA : s0 + ((14 - Number(day)) / 14) * (s1 - s0);
        return { at, t: thick(at) };
      };
      marks.forEach((mark, i) => {
        const here = placeOf(mark);
        mark.classList.toggle('is-on', drawn >= here.at - 1);
        // Passed by the next mark: on a narrow screen only its name stays.
        const following = marks[i + 1];
        mark.classList.toggle('is-passed', Boolean(following) && drawn >= placeOf(following).at - 1);
        if (across) {
          // Above and below by turns; the words run towards the thin end,
          // so they never sit on the thick part of the line.
          const above = i % 2 === 0;
          const end = along(here.at) >= 0.5;
          mark.style.left = `${here.at}px`;
          mark.style.right = 'auto';
          mark.style.maxWidth = '';
          mark.style.top = `${above ? c - here.t / 2 - 18 : c + here.t / 2 + 18}px`;
          mark.style.transform = `translate(${end ? 'calc(-100% + 1px)' : '-1px'}, ${above ? '-100%' : '0'})`;
          mark.dataset.side = above ? 'above' : 'below';
          mark.dataset.align = end ? 'end' : 'start';
        } else {
          // Down a phone (2026-11-30): left- and right-bound by turns, the
          // first beside the strip, the next against the right edge, so two
          // marks close together never run into each other.
          const beside = c + Math.min(here.t, wide * 0.2) / 2 + 18;
          const edge = copy ? copy.offsetLeft : 16; // the copy starts at the page's edge
          const room = Math.max(120, W - beside - edge);
          const right = i % 2 === 1;
          mark.style.maxWidth = `${Math.round(room * 0.62)}px`;
          mark.style.top = `${here.at}px`;
          mark.style.transform = 'translate(0, -50%)';
          mark.dataset.side = 'beside';
          mark.dataset.align = right ? 'end' : 'start';
          if (right) {
            mark.style.left = 'auto';
            mark.style.right = `${edge}px`;
            // A dotted lead back to the strip's edge.
            const reach = W - edge - mark.offsetWidth - beside + 10;
            mark.style.setProperty('--lead', `${Math.max(0, reach)}px`);
          } else {
            mark.style.right = 'auto';
            mark.style.left = `${beside}px`;
            mark.style.setProperty('--lead', '0px');
          }
        }
      });

      // The count: years in the climate, more than fourteen in the crystal
      // ball, then down to the day.
      const n = drawn < sA ? 99 : drawn < s0 ? 15 : Math.round(14 * (1 - (drawn - s0) / (s1 - s0)));
      if (count.dataset.n !== String(n)) {
        count.dataset.n = String(n);
        count.textContent = n === 99 ? T('home.aheadYears') : n > 14 ? '14+' : n ? String(n) : T('home.aheadTheDay');
        count.parentNode.classList.toggle('is-day', n === 0 || n === 99);
        count.parentNode.classList.toggle('is-years', n === 99);
        countWord.textContent = n === 99 ? T('home.aheadYearsToGo') : n === 1 ? T('home.aheadDayToGo') : n ? T('home.aheadDaysToGo') : '';
      }
    }

    const request = () => {
      if (!frame) frame = requestAnimationFrame(draw);
    };
    if (motion) window.addEventListener('scroll', request, { passive: true });
    if (window.FW_AB) FW_AB.onChange(request);
    window.addEventListener('resize', request);
    if (window.ResizeObserver) new ResizeObserver(request).observe(stage);
    draw();
    // The language changes the words, not the shape.
    initAhead.redraw = () => {
      count.dataset.n = '';
      draw();
    };
  }

  /* ------------------------------------------------------------ furcasters */

  /**
   * The furcasters as cards from a collectible card game, held in a hand:
   * every card turned about one point well below the hand, so they fan like
   * cards held in a paw, the lead furcaster upright in the middle and on top.
   * Pointing at a card (or focusing it, or a tap) pulls it out of the hand,
   * along its own tilt; a light runs over its face with the pointer, like
   * foil. A hand of five (settled on the test site, 2026-11-21).
   */
  /** One card. The article is the card's place in the hand: it turns with
      the fan and takes the pointer, but never moves, so a card pulled out
      does not slip away from the pointer and drop back. Its inside
      (.tcg-body) is what moves. Without `who` the face is unknown (? ? ?);
      with it, a furcaster from static/furcasters/furcasters.json. `stars` is
      the degree: 1 hobby meteorologist, 2 bachelor, 3 master. */
  function tcgCard(number, stars, who) {
    const card = el('article', who ? 'tcg-card is-known' : 'tcg-card is-mystery');
    card.setAttribute('role', 'listitem');
    card.tabIndex = 0;
    const body = el('div', 'tcg-body');
    const frame = el('div', 'tcg-frame');
    const head = el('header', 'tcg-head');
    let name;
    if (who && /^https?:\/\//.test(who.link || '')) {
      name = el('a', 'tcg-name', who.name);
      name.href = who.link;
      name.target = '_blank';
      name.rel = 'noopener noreferrer';
    } else {
      name = el('b', 'tcg-name', who ? who.name : '? ? ?');
    }
    head.append(name, el('span', 'tcg-mark holo-logo'));
    const art = el('div', 'tcg-art');
    if (who && who.image) {
      const picture = el('picture');
      const source = el('source');
      source.type = 'image/webp';
      source.srcset = who.image;
      const img = el('img', 'tcg-img');
      img.src = who.fallback || who.image;
      img.alt = who.name;
      img.loading = 'lazy';
      img.decoding = 'async';
      if (who.fallback) picture.append(source);
      picture.append(img);
      art.append(picture);
    } else {
      // The site's mark large behind the question mark, in foil.
      art.append(el('span', 'tcg-q', '?'));
    }
    const type = el('p', 'tcg-type');
    const typeName = who && who.lead ? T('home.furcastLeadType') : T('home.furcastType');
    type.append(el('b', null, typeName), el('span', null, who ? who.species || '' : '???'));
    const text = el('dl', 'tcg-text');
    // The card's stats: what the furcaster knows best, and where.
    text.append(
      el('dt', null, T('home.furcastSpecialty')), el('dd', null, who ? who.specialty || '' : '???'),
      el('dt', null, T('home.furcastRegion')), el('dd', null, who ? who.region || '' : '???'),
    );
    if (who) text.append(el('dt', null, T('home.furcastDegree')), el('dd', null, T(`home.degree${stars}`)));
    const foot = el('footer', 'tcg-foot');
    const rarity = el('span', 'tcg-rarity', '★'.repeat(stars) + '☆'.repeat(3 - stars));
    rarity.title = T(`home.degree${stars}`);
    foot.append(el('span', null, T('home.furcastCardNo', { n: String(number).padStart(3, '0') })), rarity);
    frame.append(head, art, type, text, foot);
    // The mosaic of the site's mark rides inside the foil layer, clipped to the card.
    const shine = el('i', 'tcg-shine');
    shine.append(el('i', 'tcg-mosaic'), el('i', 'tcg-grain'), el('i', 'tcg-glare'));
    body.append(frame, shine);
    card.append(body);
    card.setAttribute('aria-label', who
      ? `${typeName}: ${who.name}. ${T('home.furcastSpecialty')}: ${who.specialty || ''}. ${T('home.furcastRegion')}: ${who.region || ''}`
      : `${T('home.furcastType')} ${number}: ?`);
    return card;
  }

  let furcasters = [];
  /** A card's stars are its furcaster's degree in meteorology. */
  const DEGREES = { hobby: 1, bachelor: 2, master: 3 };

  /** The hand of five: the lead in the middle, the other furcasters from the
      middle outwards, the places still open as unknown cards. Their numbers
      follow the known ones. */
  function renderHand() {
    const hand = $('furcast-hand');
    if (!hand) return;
    const count = 5;
    for (const old of hand.querySelectorAll('.tcg-card')) old.remove();
    hand.dataset.count = String(count);
    const middle = (count - 1) / 2;
    // The fan narrows as the hand fills, so more cards would still fit in a paw.
    const step = Math.min(11, 44 / (count - 1));
    // Places from the middle outwards: 2, 1, 3, 0, 4.
    const order = Array.from({ length: count }, (_, i) => i)
      .sort((a, b) => Math.abs(a - middle) - Math.abs(b - middle) || a - b);
    const known = furcasters.slice().sort((a, b) => Boolean(b.lead) - Boolean(a.lead)).slice(0, count);
    const seat = {};
    known.forEach((who, n) => { seat[order[n]] = who; });
    let next = known.reduce((most, who) => Math.max(most, Number(who.number) || 0), 0) + 1;
    for (let i = 0; i < count; i += 1) {
      const off = i - middle;
      // Degrees: three stars in the middle, fewer towards the edges.
      const stars = Math.max(1, 3 - Math.round(Math.abs(off) * (2 / Math.max(1, middle))));
      const who = seat[i];
      const card = who
        ? tcgCard(Number(who.number) || next++, DEGREES[who.degree] || stars, who)
        : tcgCard(next++, stars, null);
      card.style.setProperty('--angle', `${off * step}deg`);
      card.style.setProperty('--z', String(count - Math.abs(Math.round(off))));
      card.style.setProperty('--i', String(i));
      hand.insertBefore(card, hand.querySelector('.hand-paw'));
    }
  }

  /** The furcasters' cards, from a file an instance can replace. Without it
      the hand stays five unknown cards. */
  async function loadFurcasters() {
    try {
      const response = await fetch('/furcasters/furcasters.json');
      if (!response.ok) return;
      const data = await response.json();
      furcasters = (data.furcasters || []).filter((who) => who && who.name);
      if (furcasters.length) renderHand();
    } catch (error) {
      // Offline: the unknown cards stay.
    }
  }

  function initHand() {
    const hand = $('furcast-hand');
    if (!hand) return;
    renderHand();
    loadFurcasters();
    // Holographic foil: the card (its .tcg-body, one flat piece) leans towards the pointer in 3D, and the
    // rainbow and the glare move across it with the pointer (the technique of
    // the well-known holographic trading-card demos).
    hand.addEventListener('pointermove', (event) => {
      const card = event.target.closest('.tcg-card');
      if (!card) return;
      const box = card.getBoundingClientRect();
      const x = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
      const y = Math.max(0, Math.min(1, (event.clientY - box.top) / box.height));
      card.style.setProperty('--mx', `${(x * 100).toFixed(1)}%`);
      card.style.setProperty('--my', `${(y * 100).toFixed(1)}%`);
      card.style.setProperty('--rx', `${((0.5 - y) * 16).toFixed(2)}deg`);
      card.style.setProperty('--ry', `${((x - 0.5) * 20).toFixed(2)}deg`);
      card.style.setProperty('--hyp', Math.min(1, Math.hypot(x - 0.5, y - 0.5) * 2).toFixed(3));
    });
    hand.addEventListener('pointerout', (event) => {
      const card = event.target.closest('.tcg-card');
      if (!card || card.contains(event.relatedTarget)) return;
      for (const prop of ['--rx', '--ry', '--mx', '--my', '--hyp']) card.style.removeProperty(prop);
    });
    // A tap pulls a card on a touch screen; a second tap puts it back.
    hand.addEventListener('click', (event) => {
      const card = event.target.closest('.tcg-card');
      if (!card) return;
      const was = card.classList.contains('is-pulled');
      for (const other of hand.querySelectorAll('.is-pulled')) other.classList.remove('is-pulled');
      if (!was) card.classList.add('is-pulled');
    });
  }

  /* ------------------------------------------------------------ the world */

  /**
   * One globe (static/world.js) that is both the events map and the turning
   * earth of "Your con". The map is the globe seen close up (the still map
   * is the same projection; its names stay on top as HTML); scrolling on,
   * the globe pulls back -- its size on a log scale, so the zoom feels even
   * -- and moves into its place beside "Your con". There it turns, and the
   * cat appears and licks it round.
   *
   * Prerendered, so the flight draws nothing:
   *  - the map is a canvas in the map's place, drawn once; in flight that
   *    same canvas is moved and shrunk towards the globe's place;
   *  - the whole globe is drawn once, large, on a canvas in the globe's
   *    place, and in flight it is scaled down from very large, fading in
   *    under the map as the map fades out;
   *  - at rest beside "Your con" the globe has a canvas of its own, which
   *    is redrawn only to turn.
   * The flight itself is CSS: where the browser has scroll-driven
   * animations, the moves are keyframes tied to the scroll, run by the
   * compositor, with no script per frame and no lag; elsewhere the script
   * sets the same values on scroll. Both canvases are in the page, so they
   * scroll with it.
   *
   * The flight runs while the globe's place comes from the foot of the
   * window to its middle (or as far as the page goes). Side by side only; on
   * a phone and without motion it is one or the other.
   */
  function initWorld() {
    const slotMap = document.querySelector('.events-map');
    const mapHost = $('still-map');
    const slotGlobe = $('run-globe');
    if (!slotMap || !mapHost || !slotGlobe || !window.FW_WORLD) return;
    const make = (className, parent) => {
      const canvas = document.createElement('canvas');
      canvas.className = className;
      canvas.setAttribute('aria-hidden', 'true');
      parent.append(canvas);
      return canvas;
    };
    const mapCanvas = make('world-map', slotMap); // the map, and in flight the map flying
    // In a layer of its own that clips it at the screen's sides: the canvas
    // is wider than a phone, and it widened the whole page (2026-11-30).
    const flyLayer = document.createElement('div');
    flyLayer.className = 'world-fly';
    flyLayer.setAttribute('aria-hidden', 'true');
    document.body.append(flyLayer);
    const bigGlobe = make('world-big', flyLayer); // the whole globe, prerendered, in flight
    const globeCanvas = make('world-globe', slotGlobe); // the globe at rest, turning
    if (!mapCanvas.getContext('2d')) {
      for (const c of [mapCanvas, bigGlobe, globeCanvas]) c.remove();
      flyLayer.remove();
      return;
    }
    document.documentElement.classList.add('has-world');
    const clamp = (v) => Math.max(0, Math.min(1, v));
    const ease = (t) => t * t * (3 - 2 * t);
    const lerp = (a, b, t) => a + (b - a) * t;
    const wide = () => window.matchMedia && matchMedia('(min-width: 900px)').matches;
    const motion = !still();
    const BIG = 700; // the prerendered globe's radius, in CSS pixels
    const timeline = Boolean(window.CSS && CSS.supports && CSS.supports('animation-timeline: scroll()') && CSS.supports('animation-range: 0px 1px'));
    const sheet = document.createElement('style');
    document.head.append(sheet);
    let pins = [];
    let ready = false;
    let place = null;
    let home = null;

    // The cat behind the globe licks it round: every lick gives the globe a
    // little push, which slows down again. The lick times are measured from
    // the tongue in the frames of media/cat_lick.gif (80 frames of 60 ms),
    // which the video is made from. The video says where in its loop it is;
    // without it, the time runs from when the cat is shown.
    const cat = $('run-cat');
    const LOOP = 4.8;
    const LICKS = [1.38, 1.68, 1.98, 2.28, 2.64, 2.94, 3.66, 4.02];
    const DRIFT = 3; // degrees a second, turning by itself
    let spin = 0; // degrees turned at rest, kept within ±180
    let push = 0;
    let catSince = null;
    let lastT = 0;
    function licked(now) {
      if (catSince === null) return false;
      const playing = cat && typeof cat.currentTime === 'number' && !cat.paused;
      const t = playing ? cat.currentTime % LOOP : ((now - catSince) / 1000) % LOOP;
      const hit = LICKS.some((at) => (lastT <= t ? lastT < at && at <= t : lastT < at || at <= t));
      lastT = t;
      return hit;
    }

    function sized(canvas, w, h, scale) {
      const dpr = scale || Math.min(2, window.devicePixelRatio || 1);
      const W = Math.max(1, Math.round(w * dpr));
      const H = Math.max(1, Math.round(h * dpr));
      if (canvas.width !== W || canvas.height !== H) {
        canvas.width = W;
        canvas.height = H;
      }
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, W, H);
      return { ctx, dpr };
    }

    /* Where things are, in page coordinates, measured once (and again when
       the layout changes): nothing is read from the layout while scrolling. */
    function measure() {
      const y = window.scrollY;
      const x = window.scrollX;
      const box = (el) => {
        const r = el.getBoundingClientRect();
        return { left: r.left + x, top: r.top + y, width: r.width, height: r.height };
      };
      const slot = box(slotMap);
      const host = box(mapHost);
      const globe = box(slotGlobe);
      const mv = mapHost.fwView || { lon0: 12, lat0: 51, ox: host.width / 2, oy: host.height / 2, radius: host.width * 3 };
      const size = Math.min(globe.width, globe.height || globe.width);
      const vh = window.innerHeight;
      const maxScroll = document.documentElement.scrollHeight - vh;
      // The flight, as scroll positions: from the globe's place showing at
      // the foot of the window to it in the middle, or the page's end.
      const from = globe.top - vh;
      const to = Math.min(globe.top + size / 2 - vh / 2, maxScroll - 1);
      place = {
        slot,
        size,
        // The globe's middle as the map shows it: in the map's place, and in the page.
        map: { cx: host.left - slot.left + mv.ox, cy: host.top - slot.top + mv.oy, radius: mv.radius, lon0: mv.lon0, lat0: mv.lat0, sea: mv.sea || 0 },
        hostOff: { x: host.left - slot.left, y: host.top - slot.top },
        mapPage: { x: host.left + mv.ox, y: host.top + mv.oy },
        globePage: { x: globe.left + globe.width / 2, y: globe.top + (globe.height || globe.width) / 2 },
        radius: size * 0.46,
        from,
        to: Math.max(from + 1, to),
        // Only a short hop is flown: since the events come first
        // (2026-11-30) the map is screens above "Your con", and the globe
        // streaked in from far above. Then each simply stays in its place.
        near: Math.abs(globe.top - host.top) < vh * 1.6,
      };
    }

    function drawMap() {
      const slot = place.slot;
      const v = place.map;
      const { ctx, dpr } = sized(mapCanvas, slot.width, slot.height);
      // Close up the page's own ground; on the globe of continents
      // (2026-11-29) the ocean and the graticule, nothing faded.
      const sea = v.sea || 0;
      const mid = { x: (slot.width / 2) * dpr, y: (slot.height / 2) * dpr };
      FW_WORLD.draw(ctx, { cx: v.cx * dpr, cy: v.cy * dpr, radius: v.radius * dpr, lon0: v.lon0, lat0: v.lat0 }, {
        sea, gridAlpha: lerp(0.04, 0.22, sea), pinAlpha: 0, dpr,
        fade: { cx: mid.x, cy: mid.y, rx: mid.x, ry: mid.y, stop: lerp(0.58, 0.999, sea) },
      });
      mapCanvas.style.transformOrigin = `${v.cx}px ${v.cy}px`;
    }

    /** The whole globe, large, facing as the map faces (plus any turn). */
    function drawBig() {
      const { ctx, dpr } = sized(bigGlobe, BIG * 2, BIG * 2, 1);
      FW_WORLD.draw(ctx, { cx: BIG * dpr, cy: BIG * dpr, radius: BIG * dpr, lon0: place.map.lon0 + spin, lat0: place.map.lat0 }, { pins, sea: 1, gridAlpha: 0.22, dpr });
      bigGlobe.style.left = `${place.globePage.x - BIG}px`;
      bigGlobe.style.top = `${place.globePage.y - BIG}px`;
    }

    function drawGlobe() {
      const size = place.size;
      const { ctx, dpr } = sized(globeCanvas, size, size);
      FW_WORLD.draw(ctx, { cx: (size / 2) * dpr, cy: (size / 2) * dpr, radius: place.radius * dpr, lon0: place.map.lon0 + spin, lat0: place.map.lat0 }, { pins, sea: 1, gridAlpha: 0.22, dpr });
    }

    /** The flight at q (0 the map, 1 the globe): the map's and the big
        globe's transforms and opacities. */
    function frameAt(q) {
      const dx = place.globePage.x - place.mapPage.x;
      const dy = place.globePage.y - place.mapPage.y;
      const radius = Math.exp(lerp(Math.log(place.map.radius), Math.log(place.radius), q));
      return {
        map: `translate(${(dx * q).toFixed(2)}px, ${(dy * q).toFixed(2)}px) scale(${(radius / place.map.radius).toFixed(5)})`,
        mapAlpha: 1 - clamp((q - 0.5) / 0.45),
        big: `translate(${(-dx * (1 - q)).toFixed(2)}px, ${(-dy * (1 - q)).toFixed(2)}px) scale(${(radius / BIG).toFixed(5)})`,
        bigAlpha: clamp((q - 0.28) / 0.42),
        names: clamp(1 - q * 8),
      };
    }

    /** The flight as keyframes on the page's scroll, for the compositor. */
    function writeKeyframes() {
      if (!timeline || !wide() || !motion || !place.near) {
        sheet.textContent = '';
        return;
      }
      const steps = 24;
      let a = '';
      let b = '';
      let n = '';
      for (let k = 0; k <= steps; k += 1) {
        const t = k / steps;
        const f = frameAt(ease(t));
        const at = `${(t * 100).toFixed(2)}%`;
        a += `${at}{transform:${f.map};opacity:${f.mapAlpha.toFixed(3)}}`;
        b += `${at}{transform:${f.big};opacity:${f.bigAlpha.toFixed(3)}}`;
        n += `${at}{opacity:${f.names.toFixed(3)}}`;
      }
      const range = `animation-timeline:scroll(root);animation-range:${place.from.toFixed(0)}px ${place.to.toFixed(0)}px;animation-fill-mode:both;animation-timing-function:linear;animation-duration:auto;`;
      sheet.textContent = `@keyframes fw-fly-map{${a}}@keyframes fw-fly-big{${b}}@keyframes fw-fly-names{${n}}`
        + `.has-world canvas.world-map{animation-name:fw-fly-map;${range}}`
        + `.has-world canvas.world-big{animation-name:fw-fly-big;${range}}`
        + `.has-world .still-map .sm-city,.has-world .still-map .sm-place,.has-world .still-map .sm-pop{animation-name:fw-fly-names;${range}}`;
    }

    function progress() {
      const y = window.scrollY;
      if (!wide() || !motion || !place.near) {
        // One or the other: whichever place is nearer the window's middle.
        const mid = y + window.innerHeight / 2;
        return Math.abs(place.globePage.y - mid) < Math.abs(place.mapPage.y - mid) ? 1 : 0;
      }
      return clamp((y - place.from) / (place.to - place.from));
    }

    /** On scroll: which canvas is at rest, and (without scroll-driven
        animations) the flight's frame. Cheap: no drawing, no layout reads. */
    function update() {
      if (!ready || !place) return;
      const t = progress();
      const q = ease(t);
      const flying = wide() && motion && place.near;
      if (!timeline || !flying) {
        const f = flying ? frameAt(q) : { map: 'none', mapAlpha: q > 0 ? 0 : 1, big: 'none', bigAlpha: 0, names: q > 0 ? 0 : 1 };
        mapCanvas.style.transform = f.map;
        mapCanvas.style.opacity = String(f.mapAlpha);
        bigGlobe.style.transform = f.big;
        bigGlobe.style.opacity = String(f.bigAlpha);
        mapHost.style.setProperty('--names', String(f.names));
      }
      mapHost.classList.toggle('is-leaving', q > 0.1);
      // Well away from its place, the globe faces as the map does again.
      if (!home && spin !== 0 && t < 0.4) {
        spin = 0;
        drawBig();
      }
      // At rest beside "Your con": the turning globe and the cat.
      const arrived = t >= 1;
      if (arrived !== home) {
        home = arrived;
        globeCanvas.hidden = !arrived;
        bigGlobe.style.visibility = arrived ? 'hidden' : '';
        slotGlobe.classList.toggle('is-home', arrived);
        if (arrived) {
          catSince = performance.now();
          // Fetched and played only now. With reduced motion it stays on
          // its poster frame.
          if (cat && cat.play && motion) {
            const started = cat.play();
            if (started && started.catch) started.catch(() => {});
          }
        } else if (cat && cat.pause) cat.pause();
        if (!arrived && spin !== 0) {
          // Leaving: the flight's globe takes the turn the resting one had.
          drawBig();
        }
      }
    }

    let frame = null;
    let last = 0;
    let turning = false;
    function turn(now) {
      frame = null;
      const dt = last ? Math.min(0.1, (now - last) / 1000) : 0;
      last = now;
      if (home && motion) {
        if (licked(now)) push += 40;
        push *= Math.exp(-dt * 2.2);
        spin -= dt * (DRIFT + push);
        if (spin < -180) spin += 360;
        drawGlobe();
      } else if (!home && Math.abs(spin) > 0.05) {
        // Away from its place the globe turns back to face as the map does,
        // so the map and the globe meet again.
        spin *= Math.exp(-dt * 4);
        if (Math.abs(spin) <= 0.05) spin = 0;
        drawBig();
      }
      if (turning) frame = requestAnimationFrame(turn);
    }

    const redrawAll = () => {
      if (!ready) return;
      measure();
      drawMap();
      drawBig();
      drawGlobe();
      writeKeyframes();
      home = null;
      update();
    };
    window.addEventListener('scroll', update, { passive: true });
    let again = null;
    const soon = () => {
      clearTimeout(again);
      again = setTimeout(redrawAll, 100);
    };
    window.addEventListener('resize', soon);
    // The layout can change under it (fonts, the list, "Join the project"
    // unfolding): measure and draw again then.
    if (window.ResizeObserver) new ResizeObserver(soon).observe(document.body);
    window.addEventListener('fw-theme', () => { FW_WORLD.refresh(); redrawAll(); }); // its colours come from the theme
    // Turning only while the globe's place is on screen.
    if (motion && window.IntersectionObserver) {
      new IntersectionObserver((entries) => {
        for (const entry of entries) {
          turning = entry.isIntersecting;
          last = 0;
          if (turning && !frame) frame = requestAnimationFrame(turn);
        }
      }).observe(slotGlobe);
    }
    FW_WORLD.load().then(() => {
      ready = true;
      redrawAll();
    }).catch((error) => {
      console.warn('Weatherfur: no globe', error);
      for (const c of [mapCanvas, bigGlobe, globeCanvas]) c.remove();
      flyLayer.remove();
      document.documentElement.classList.remove('has-world');
    });
    initWorld.setPins = (events) => {
      pins = (events || [])
        .filter((e) => e.location && typeof e.location.latitude === 'number')
        .map((e) => ({ lon: e.location.longitude, lat: e.location.latitude, color: eventColor(e) || css('--accent') }));
      if (ready && place) {
        drawBig();
        drawGlobe();
      }
    };
    initWorld.redraw = soon;
    // The map alone, for a view that changes every frame (the events'
    // explorer flying between levels, the globe turning): no measuring.
    initWorld.paint = () => {
      if (!ready || !place || !place.hostOff) return;
      const mv = mapHost.fwView;
      if (!mv) return;
      place.map = { cx: place.hostOff.x + mv.ox, cy: place.hostOff.y + mv.oy, radius: mv.radius, lon0: mv.lon0, lat0: mv.lat0, sea: mv.sea || 0 };
      drawMap();
    };
  }

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  /** "Join the project" unfolds the ways to join under it. */
  function initJoin() {
    const toggle = $('run-join-toggle');
    const panel = $('run-join');
    if (!toggle || !panel) return;
    toggle.addEventListener('click', () => {
      // The walk-through on /guide, in the page's language.
      const more = $('run-howto-more');
      if (more) more.href = `/guide#${EFW_I18N.getLang() === 'de' ? 'de' : 'en'}-selfhost`;
      const open = toggle.getAttribute('aria-expanded') !== 'true';
      toggle.setAttribute('aria-expanded', String(open));
      if (open) {
        panel.hidden = false;
        requestAnimationFrame(() => panel.classList.add('is-open'));
      } else {
        panel.classList.remove('is-open');
        setTimeout(() => { if (toggle.getAttribute('aria-expanded') !== 'true') panel.hidden = true; }, 400);
      }
    });
    // "Join the project" in the top bar leads to /#run: arrive with it open.
    const byHash = () => { if (location.hash === '#run') openJoin(); };
    window.addEventListener('hashchange', byHash);
    byHash();
  }

  /* ------------------------------------------------------------ the rail */

  /**
   * The left edge of the window, top to bottom: one line made of the page's
   * parts, each part's name set on the line where its stretch begins
   * (reading upwards), the line cut open behind the name. The stretches fill
   * as the page is read; the part on screen glows. Each part gets the same
   * length, so the tall fourteen days fill theirs slowly instead of crowding
   * the rest.
   */
  function initRail() {
    const rail = $('rail');
    // Only the parts on show: on a phone some are folded away (2026-11-30).
    const parts = Array.prototype.slice.call(document.querySelectorAll('[data-rail]')).filter((part) => part.getClientRects().length > 0);
    if (!rail || !parts.length) return;
    if (initRail.off) initRail.off(); // built again: the old listeners go
    rail.innerHTML = '';
    const list = el('ol', 'rail-list');
    const items = parts.map((part) => {
      const item = el('li', 'rail-item');
      item.dataset.railKey = part.dataset.rail;
      const link = el('a');
      link.href = `#${part.id}`;
      link.append(el('span', null, T(part.dataset.rail)));
      const seg = el('i', 'rail-seg');
      seg.setAttribute('aria-hidden', 'true');
      seg.append(el('b', 'rail-seg-fill'));
      item.append(link, seg);
      list.append(item);
      return item;
    });
    rail.append(list);
    const clamp = (v) => Math.max(0, Math.min(1, v));
    const narrow = () => window.matchMedia && matchMedia('(max-width: 759px)').matches;
    let frame = null;
    let told = -1;
    let tellTimer = null;

    function update() {
      frame = null;
      const probe = window.scrollY + window.innerHeight * 0.45;
      const tops = parts.map((part) => part.getBoundingClientRect().top + window.scrollY);
      const end = document.documentElement.scrollHeight;
      let index = 0;
      for (let i = 0; i < tops.length; i += 1) if (tops[i] <= probe) index = i;
      const next = index + 1 < tops.length ? tops[index + 1] : end;
      let local = clamp((probe - tops[index]) / Math.max(1, next - tops[index]));
      if (window.scrollY + window.innerHeight >= end - 2) {
        index = parts.length - 1;
        local = 1;
      }
      // The colour runs through each stretch from its foot: through the name
      // first, then up the line, so nothing switches on at once.
      items.forEach((item, i) => {
        const p = i < index ? 1 : i === index ? local : 0;
        const link = item.firstChild;
        const share = narrow() ? 0 : Math.min(0.9, link.offsetHeight / Math.max(1, item.offsetHeight));
        const text = share ? Math.min(1, p / share) : p > 0 ? 1 : 0;
        const line = share < 1 ? Math.max(0, (p - share) / (1 - share)) : 0;
        item.style.setProperty('--tp', `${(text * 100).toFixed(1)}%`);
        item.style.setProperty('--seg', line.toFixed(4));
        item.classList.toggle('is-active', i === index);
      });
      // On a phone the line has no names; the part's name shows for a moment
      // as the part begins, then fades back into the line.
      if (narrow() && index !== told) {
        told = index;
        clearTimeout(tellTimer);
        for (const item of items) item.classList.remove('is-telling');
        items[index].classList.add('is-telling');
        tellTimer = setTimeout(() => items[index].classList.remove('is-telling'), 1800);
      }
      // Over the furcasters' colour (or the line that becomes it), the rail
      // takes that part's ink.
      const y = window.innerHeight * 0.5;
      const fc = $('furcasters');
      const stage = $('ahead-stage');
      let onFill = false;
      if (fc) {
        const box = fc.getBoundingClientRect();
        onFill = box.top < y && box.bottom - window.innerHeight * 0.12 > y;
      }
      if (!onFill && stage && parseFloat(stage.style.getPropertyValue('--f') || '0') > 0.55) {
        const box = stage.getBoundingClientRect();
        onFill = box.top < y && box.bottom > y;
      }
      rail.classList.toggle('on-fill', onFill);
    }
    const request = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    window.addEventListener('scroll', request, { passive: true });
    window.addEventListener('resize', request);
    initRail.off = () => {
      window.removeEventListener('scroll', request);
      window.removeEventListener('resize', request);
      clearTimeout(tellTimer);
    };
    rail.hidden = false;
    update();
    initRail.update = request;
  }

  /* ---------- A phone: what you came for first (2026-11-30) ----------
     The user: on a phone the cons and events come right under the first
     forecast, then a button for how it works and the rest. The parts move
     in the page (the same elements, so everything wired to them stays):
     the card, the events, the partners, the button; how it works, the line,
     the furcasters and "Your con" stay folded until the button is pressed.
     A wider window puts everything back. */
  let phoneLayout = null;
  let unfolded = false;

  function initPhoneLayout() {
    const main = $('explore');
    const events = $('events');
    const run = $('run');
    const trust = document.querySelector('.hero .trust, .home-main > .trust');
    const hero = $('top');
    const cue = $('scroll-cue');
    const more = $('home-more');
    const button = $('home-more-btn');
    if (!main || !events || !run || !trust || !hero || !more || !button) return;
    const settle = () => {
      initRail();
      // The globe and the line measure their places afresh.
      window.dispatchEvent(new Event('resize'));
    };
    const apply = () => {
      const phone = onPhone();
      if (phone === phoneLayout) return;
      const first = phoneLayout === null;
      phoneLayout = phone;
      if (phone) {
        main.prepend(more);
        main.insertBefore(trust, more);
        main.insertBefore(events, trust);
        more.hidden = unfolded;
        main.classList.toggle('is-folded', !unfolded);
      } else {
        if (first) return; // the page is already in its wide order
        hero.insertBefore(trust, cue);
        main.insertBefore(events, more.nextSibling);
        more.hidden = true;
        main.classList.remove('is-folded');
      }
      if (!first) settle();
    };
    button.addEventListener('click', () => {
      unfolded = true;
      more.hidden = true;
      button.setAttribute('aria-expanded', 'true');
      main.classList.remove('is-folded');
      settle();
      const how = $('how');
      if (how) how.scrollIntoView({ behavior: still() ? 'auto' : 'smooth', block: 'start' });
    });
    // Anything that leads into a folded part (the menu's "How it works",
    // "Furcasters", "Join the project", a partner's open place) unfolds it.
    document.addEventListener('click', (event) => {
      const link = event.target.closest && event.target.closest('a[href^="#"]');
      if (!link || !main.classList.contains('is-folded')) return;
      const target = document.getElementById(link.getAttribute('href').slice(1));
      if (target && target !== events && main.contains(target) && !target.getClientRects().length) {
        event.preventDefault();
        button.click();
        setTimeout(() => target.scrollIntoView({ block: 'start' }), 60);
      }
    }, true);
    apply();
    // Arriving from another page at a folded part (/#how, /#furcasters).
    const aimed = location.hash && document.getElementById(location.hash.slice(1));
    if (aimed && main.classList.contains('is-folded') && main.contains(aimed) && !aimed.getClientRects().length) {
      button.click();
    }
    if (window.matchMedia) {
      const query = matchMedia(PHONE);
      if (query.addEventListener) query.addEventListener('change', apply);
      else if (query.addListener) query.addListener(apply);
    }
  }

  /** The sun's rays turn with the page, and it dips a little as you read. */
  function initSky() {
    const sky = $('theme-toggle');
    if (!sky || still()) return;
    let frame = null;
    window.addEventListener('scroll', () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        const y = window.scrollY;
        const end = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        sky.style.setProperty('--sky-turn', `${(y * 0.12).toFixed(1)}deg`);
        sky.style.setProperty('--sky-dip', `${((y / end) * 14).toFixed(1)}px`);
      });
    }, { passive: true });
  }

  function init() {
    applyAttributes();
    initSky();
    initParts();
    initPhoneLayout();
    initRail();
    initFsi();
    initSuitDemo();
    initAhead();
    initTrustDrift();
    initHand();
    initHours();
    initWorld();
    initJoin();
    wireRowsToMap();
    initExplorer();
    for (const button of $('lang-switch').children) {
      button.addEventListener('click', () => {
        EFW_I18N.setLang(button.dataset.lang);
        syncToggles();
        if (initAhead.redraw) initAhead.redraw();
        renderHand();
        if (initRail.update) initRail.update();
        loadDemo();
        load(); // band names and advice come from the server
      });
    }
    for (const [id, apply] of [
      ['unit-switch', (button) => EFW_I18N.setUnit(button.dataset.unit)],
      ['clock-switch', (button) => EFW_I18N.setClock(button.dataset.clock)],
      ['rain-switch', (button) => EFW_I18N.setRain(button.dataset.rain)],
    ]) {
      for (const button of $(id).children) {
        button.addEventListener('click', () => {
          apply(button);
          syncToggles();
          render(latest);
          if (howDemo) renderHow(howDemo);
        });
      }
    }
    syncToggles();
    initTips();
    // A variant picked on the test site redraws what it changes.
    if (window.FW_AB) FW_AB.onChange(() => {
      // "Below the fold" shows or hides whole parts: the rail follows.
      initRail();
      if (!latest) return;
      // A layout switch may make the card shorter: let it measure afresh.
      const stage = document.querySelector('#featured .feat-stage');
      if (stage) stage.style.minHeight = '';
      showFeatured(0);
      renderEvents(latest);
      renderLegend(latest);
    });
    loadDemo();
    // The full list once the card has its first event (or after a moment).
    Promise.race([loadFast(), new Promise((resolve) => setTimeout(resolve, 1500))]).then(load);
    setInterval(() => {
      if (!document.hidden && Date.now() - lastLoadAt >= REFRESH_MS) load();
    }, 60 * 1000);
    let resizeTimer = null;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        // The still map is framed to its box: draw it again if the box changed.
        const host = $('still-map');
        if (latest && host && `${host.clientWidth}x${host.clientHeight}` !== mapSize) renderMap(latest);
      }, 200);
    });
  }

  init();
})();
