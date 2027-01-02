/* A con's own page for its event, at /add-event#<id>.<key> (2026-12-28,
   app/signup/applications.py, the owner: no boxes in boxes).

   It looks like the event's page: the banner, the logo, the name, then a line
   for each thing, changed where it stands. What was changed waits in the bar
   at the foot of the window until it is saved. Before the decision, saving is
   all; once the event is online it is sent to the admin, and the page stays
   as it is until they say yes. Pictures go up at once but nobody sees them
   before that either (app/signup/applook.py). The page wears the colours it is given
   (app/cons/look.py), so the con sees what it gets.

   Only the address we may write to is saved at once: it is on no page.

   For static/add-event.js, which loads after this: FW_MINE.open(app) and
   .close(). ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const I18N = window.EFW_I18N;
  const T = (key, vars) => (I18N ? I18N.T(key, vars) : key);
  const call = (path, options) => FW_APPLY.call(`/api/applications/${FW_APPLY.id()}${path}`, options);

  /** What can be changed here, and under which word it is told. */
  const LABEL = {
    name: 'name', kind: 'name', start: 'dates', end: 'dates', venue: 'place', city: 'place', latitude: 'place', longitude: 'place',
    website: 'website', cover: 'banner', cover_focus: 'banner', cover_credit: 'credit', logo: 'logo',
    style: 'colours', accent: 'colours', ground: 'colours', email: 'email', keep: 'email', note: 'note',
  };
  const WORD = {
    name: 'apply.name', dates: 'apply.dates', place: 'apply.place', website: 'apply.website', banner: 'apply.banner', credit: 'apply.credit',
    logo: 'apply.logo', colours: 'apply.colours', email: 'apply.email', note: 'apply.note', discord: 'apply.discord',
  };
  const MAX_BYTES = 12 * 1024 * 1024;

  let app = null; // what the server says about the request
  let sent = null; // its details, as they stand or wait
  let draft = null; // the same with what was changed here
  let discord = ''; // the Discord choice as it was sent
  let picks = null; // colours to choose from
  let open = ''; // the row being changed
  let problem = ''; // why something did not work, in the bar
  let busy = '';
  let fresh = false; // a new banner: say that it can be moved
  let contact = null; // the address being typed, for an event online
  const shown = new Map(); // picture address -> where the browser has it

  const online = () => app.status === 'approved';

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  function link(words, act) {
    const node = el('button', 'apply-link', words);
    node.type = 'button';
    node.addEventListener('click', act);
    return node;
  }

  function message(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `apply-message${kind ? ` is-${kind}` : ''}`;
  }

  /** A sentence with a {name} that is a node (code, bold), not text. */
  function fill(node, key, parts) {
    node.textContent = '';
    for (const piece of T(key).split(/(\{[a-z]+\})/)) {
      const name = /^\{([a-z]+)\}$/.exec(piece);
      node.append(name && parts[name[1]] ? parts[name[1]] : piece);
    }
  }

  function days(start, end) {
    const said = new Intl.DateTimeFormat(I18N ? I18N.locale() : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
    const [a, b] = [start, end || start].map((iso) => new Date(`${iso}T12:00:00Z`));
    if (Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) return '';
    if (start === end) return said.format(a);
    return said.formatRange && a < b ? said.formatRange(a, b) : `${said.format(a)} – ${said.format(b)}`;
  }

  const point = (d) => `${Number(d.latitude).toFixed(5)}, ${Number(d.longitude).toFixed(5)}`;
  const place = (d) => [d.venue, d.city].filter(Boolean).join(', ') || T('apply.onlyPin');

  /* ---------- what was changed ---------- */

  const discordNow = () => JSON.stringify(FW_DISCORD.body());

  /** The words for all that differs from what was sent. */
  function changed() {
    const keys = Object.keys(LABEL).filter((key) => draft[key] !== sent[key] && !(online() && (key === 'email' || key === 'keep')));
    const words = new Set(keys.map((key) => LABEL[key]));
    if (!online() && discordNow() !== discord) words.add('discord');
    // A word to us alone is no change to a page that is online.
    if (online() && words.size === 1 && words.has('note')) words.clear();
    return [...words];
  }

  /* ---------- pictures ---------- */

  /** Where the browser finds a picture. One that waits is not public: it is
      fetched with the key. */
  function picture(address) {
    const own = /^\/uploads\/([0-9a-f]+)\.webp$/.exec(address);
    if (!own) return address;
    if (shown.has(address)) return shown.get(address);
    shown.set(address, '');
    call(`/image/${own[1]}`, { blob: true }).then((blob) => { shown.set(address, URL.createObjectURL(blob)); draw(); }, () => {});
    return '';
  }

  function measure(file) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      const url = URL.createObjectURL(file);
      img.onload = () => resolve({ url, width: img.naturalWidth, height: img.naturalHeight });
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error(T('apply.unreadable'))); };
      img.src = url;
    });
  }

  async function upload(file, kind) {
    problem = '';
    busy = T('apply.uploading');
    drawSave();
    try {
      if (file.size > MAX_BYTES) throw new Error(T('apply.tooBig'));
      const size = await measure(file);
      if (kind === 'cover' && (size.width < 1600 || size.height < 400)) throw new Error(T('apply.tooSmall', { width: size.width, height: size.height }));
      const stored = await call(`/image?kind=${kind}`, { method: 'POST', file });
      shown.set(stored.address, size.url);
      draft[kind] = stored.address;
      if (kind === 'cover') { draft.cover_focus = 50; fresh = true; }
      if (kind === 'cover' || !draft.cover) {
        picks = stored.picks;
        // A banner brings its colours; a logo only offers them.
        if (kind === 'cover' && picks.accent) Object.assign(draft, { style: draft.style || 'tint', accent: picks.accent, ground: picks.ground || picks.accent });
      }
    } catch (why) {
      problem = why.message;
    }
    busy = '';
    draw();
  }

  function chooser(words, cls, kind) {
    const label = el('label', `my-pick ${cls}`);
    const input = el('input');
    input.type = 'file';
    input.accept = 'image/png,image/jpeg,image/webp,image/gif';
    input.addEventListener('change', () => { if (input.files[0]) upload(input.files[0], kind); });
    label.append(input, ...words);
    return label;
  }

  function drawBanner() {
    const box = $('my-banner');
    box.replaceChildren();
    box.hidden = !draft.cover && !app.editable;
    if (!draft.cover) {
      if (!app.editable) return;
      const words = el('span', 'my-none');
      words.append(el('b', '', T('apply.addBanner')), el('span', '', T('apply.bannerSize')));
      box.append(chooser([words], '', 'cover'));
      return;
    }
    const pic = el('div', 'my-pic');
    const img = el('img');
    const src = picture(draft.cover);
    if (src) img.src = src;
    img.alt = T('apply.bannerAlt');
    img.draggable = false;
    img.style.objectPosition = `50% ${draft.cover_focus}%`;
    pic.append(img);
    box.append(pic);
    if (!app.editable) return;
    img.tabIndex = 0;
    const hint = el('span', 'my-hint', T('apply.bannerDrag'));
    hint.hidden = !fresh;
    const move = (focus) => {
      draft.cover_focus = Math.round(Math.max(0, Math.min(100, focus)));
      img.style.objectPosition = `50% ${draft.cover_focus}%`;
      fresh = false;
      hint.hidden = true;
      drawSave();
    };
    img.addEventListener('pointerdown', (event) => {
      img.setPointerCapture(event.pointerId);
      const from = event.clientY;
      const focus = draft.cover_focus;
      const room = Math.max(40, (img.naturalHeight * img.clientWidth) / img.naturalWidth - img.clientHeight);
      const drag = (now) => { if (Math.abs(now.clientY - from) > 2) move(focus - ((now.clientY - from) / room) * 100); };
      const stop = () => { img.removeEventListener('pointermove', drag); };
      img.addEventListener('pointermove', drag);
      img.addEventListener('pointerup', stop, { once: true });
      img.addEventListener('pointercancel', stop, { once: true });
    });
    img.addEventListener('keydown', (event) => {
      const by = { ArrowUp: -5, ArrowDown: 5 }[event.key];
      if (!by) return;
      event.preventDefault();
      move(draft.cover_focus + by);
    });
    const over = el('div', 'my-over');
    const off = el('button', 'press', T('apply.remove'));
    off.type = 'button';
    off.addEventListener('click', () => { Object.assign(draft, { cover: '', cover_credit: '', cover_focus: 50 }); draw(); });
    over.append(hint, chooser([T('apply.changeWord')], 'press', 'cover'), off);
    box.append(over);
  }

  function drawLogo() {
    const pic = $('my-logo-pic');
    const label = $('my-logo');
    label.hidden = !draft.logo && !app.editable;
    label.classList.toggle('has', Boolean(draft.logo));
    $('my-logo-file').disabled = !app.editable;
    $('my-logo-file').setAttribute('aria-label', T(draft.logo ? 'apply.changeLogo' : 'apply.addLogo'));
    if (draft.logo) {
      const img = el('img');
      const src = picture(draft.logo);
      if (src) img.src = src;
      img.alt = '';
      pic.replaceChildren(img);
    } else pic.replaceChildren(el('b', '', T('apply.addLogo')));
  }

  /* ---------- colours ---------- */

  let wearing = '';
  let later = 0;
  function wear() {
    const look = draft.style ? new URLSearchParams({ style: draft.style, accent: draft.accent, ground: draft.ground }).toString() : '';
    if (look === wearing) return;
    wearing = look;
    clearTimeout(later);
    later = setTimeout(async () => {
      let sheet = '';
      try {
        if (look) sheet = await (await fetch(`/api/applications/colours?${look}`)).text();
      } catch (why) { return; }
      if (look !== wearing) return;
      let node = $('event-look');
      if (!node) { node = el('style'); node.id = 'event-look'; document.head.append(node); }
      node.textContent = sheet;
    }, 120);
  }

  function coloursRow() {
    const [row, dd] = rowOf(T('apply.colours'));
    const words = el('div', 'my-words');
    for (const [style, key] of [['', 'apply.lookPlain'], ['accent', 'apply.lookAccent'], ['tint', 'apply.lookTint'], ['glow', 'apply.lookGlow']]) {
      const button = el('button', '', T(key));
      button.type = 'button';
      button.setAttribute('aria-pressed', String(draft.style === style));
      button.addEventListener('click', () => {
        const from = picks && picks.accent ? picks : { accent: '#2f6fdb', ground: '#5b7fbf' };
        Object.assign(draft, style ? { style, accent: draft.accent || from.accent, ground: draft.ground || from.ground || from.accent } : { style: '', accent: '', ground: '' });
        draw();
      });
      words.append(button);
    }
    dd.append(words);
    if (draft.style) {
      const list = picks ? [...new Set([...(picks.strong || []), picks.average, picks.bright, picks.dark].filter(Boolean))] : [];
      const tones = el('div', 'my-tones');
      for (const [key, word] of [['accent', 'apply.lookButtons'], ...(draft.style === 'accent' ? [] : [['ground', 'apply.lookPage']])]) {
        const line = el('div');
        for (const colour of list.includes(draft[key]) ? list : [draft[key], ...list]) {
          const button = el('button');
          button.type = 'button';
          button.style.background = colour;
          button.setAttribute('aria-label', `${T(word)}: ${colour}`);
          button.setAttribute('aria-pressed', String(draft[key] === colour));
          button.addEventListener('click', () => { draft[key] = colour; draw(); });
          line.append(button);
        }
        const own = el('input');
        own.type = 'color';
        own.value = draft[key];
        own.title = T('apply.lookOwn');
        own.setAttribute('aria-label', `${T(word)}: ${T('apply.lookOwn')}`);
        own.addEventListener('input', () => { draft[key] = own.value; wear(); drawSave(); });
        own.addEventListener('change', draw);
        line.append(own);
        tones.append(el('span', '', T(word)), line);
      }
      dd.append(tones);
      if (picks) dd.append(el('small', '', T(draft.cover ? 'apply.fromBanner' : 'apply.fromLogo')));
    }
    return row;
  }

  /* ---------- the rows ---------- */

  function rowOf(word) {
    const row = el('div', 'my-row');
    const dd = el('dd');
    row.append(el('dt', '', word), dd);
    return [row, dd];
  }

  function field(key, word, type) {
    const label = el('label');
    let input;
    if (key === 'kind') {
      input = el('select');
      input.append(...[...$('apply-kind').options].map((option) => new Option(option.textContent, option.value)));
    } else if (key === 'note') {
      input = el('textarea');
      input.rows = 3;
    } else {
      input = el('input');
      input.type = type || 'text';
    }
    input.id = `my-f-${key}`;
    input.maxLength = { name: 80, venue: 120, city: 80, website: 300, email: 200, cover_credit: 120, note: 1000 }[key] || 400;
    input.value = draft[key];
    input.addEventListener('input', () => {
      problem = '';
      draft[key] = input.value;
      if (key === 'name') $('my-name').textContent = input.value;
      if (key === 'start' && draft.end < draft.start) { draft.end = draft.start; $('my-f-end').value = draft.end; }
      drawSave();
    });
    label.append(el('span', '', word), input);
    return label;
  }

  function two(...nodes) {
    const box = el('div', 'two');
    box.append(...nodes);
    return box;
  }

  const hint = (key) => el('p', 'hint', T(key));

  function placeInputs(box) {
    box.append(two(field('venue', T('apply.venue')), field('city', T('apply.city'))));
    // Once it is on the page: the map measures itself.
    setTimeout(() => {
      if (!box.isConnected) return;
      FW_APPLY.movePicker(box, { lat: draft.latitude, lon: draft.longitude }, (at, names) => {
        Object.assign(draft, { latitude: at.lat, longitude: at.lon });
        for (const key of ['venue', 'city']) {
          if (!names || !names[key]) continue;
          draft[key] = names[key];
          $(`my-f-${key}`).value = names[key];
        }
        drawSave();
      });
    }, 0);
  }

  function tick() {
    const label = el('label', 'tick');
    const input = el('input');
    input.type = 'checkbox';
    input.checked = draft.keep;
    input.addEventListener('change', () => { draft.keep = input.checked; drawSave(); });
    label.append(input, el('span', '', T('apply.keepMail')));
    return label;
  }

  /** The address of an event that is online: saved with "Done", not checked by anyone. */
  function mailbox(box) {
    const label = field('email', T('apply.email'), 'email');
    const input = label.querySelector('input');
    contact = draft.email;
    input.addEventListener('input', () => { contact = input.value.trim(); draft.email = sent.email; });
    box.append(label, hint('apply.contactNote'));
  }

  function rows() {
    const live = online();
    const list = [
      { id: 'name', value: draft.name, small: T(`apply.kind.${draft.kind}`), keys: ['name', 'kind'], was: (p) => p.name,
        edit: (box) => box.append(field('name', T('apply.name')), field('kind', T('apply.kind'))) },
      { id: 'dates', value: days(draft.start, draft.end), keys: ['start', 'end'], was: (p) => days(p.start, p.end),
        edit: (box) => box.append(two(field('start', T('apply.first'), 'date'), field('end', T('apply.last'), 'date'))) },
      { id: 'place', value: place(draft), small: point(draft), keys: ['venue', 'city', 'latitude', 'longitude'], was: (p) => (place(p) === place(draft) ? '' : place(p)), edit: placeInputs },
      { id: 'website', value: draft.website || T('apply.none'), keys: ['website'], was: (p) => p.website,
        edit: (box) => box.append(field('website', T('apply.website')), ...(live ? [hint('apply.websiteChange')] : [])) },
      live
        ? { id: 'email', value: draft.email || T('apply.notKept'), small: T(draft.email ? 'apply.contactYes' : 'apply.contactNo'), keys: [], edit: mailbox }
        : { id: 'email', value: draft.email, small: T(draft.keep ? 'apply.mailKept' : 'apply.mailNotKept'), keys: [],
          edit: (box) => box.append(field('email', T('apply.email'), 'email'), tick()) },
    ];
    if (draft.cover) list.push({ id: 'credit', value: draft.cover_credit || T('apply.none'), keys: [], edit: (box) => box.append(field('cover_credit', T('apply.creditBy'))) });
    if (!live) list.push({ id: 'discord', value: FW_DISCORD.said() || T('apply.none'), keys: [], edit: (box) => box.append($('discord-box')) });
    if (!live || app.pending || changed().length) list.push({ id: 'note', value: draft.note || T('apply.none'), keys: [], edit: (box) => box.append(field('note', T('apply.note'))) });
    return list;
  }

  function drawRow({ id, value, small, keys, was, edit }) {
    const word = T(WORD[id]);
    const [row, dd] = rowOf(word);
    if (open === id) {
      const box = el('div', 'my-edit');
      row.classList.add('is-open');
      dd.append(box);
      edit(box);
    } else {
      const old = online() && sent.page && keys.some((key) => draft[key] !== sent.page[key]) ? was(sent.page) : '';
      if (old) dd.append(el('s', '', old), ' ');
      dd.append(value);
      if (small) dd.append(el('small', '', small));
    }
    if (app.editable) {
      const button = link(T(open === id ? 'apply.done' : 'apply.changeWord'), () => toggle(id));
      button.setAttribute('aria-label', `${button.textContent}: ${word}`);
      row.append(button);
    }
    return row;
  }

  async function toggle(id) {
    const closing = open === id;
    if (open === 'email' && online() && contact !== null && contact !== sent.email) {
      try {
        const kept = await call('/contact', { method: 'POST', body: { email: contact } });
        for (const one of [sent, draft]) Object.assign(one, kept);
        problem = '';
      } catch (why) {
        problem = why.message;
        drawSave();
        return;
      }
    }
    contact = null;
    open = closing ? '' : id;
    draw();
    const input = document.querySelector('.my-edit input, .my-edit textarea, .my-edit button');
    if (input) input.focus();
  }

  function drawRows() {
    // The picker and the Discord step are one of a kind: out before the rows go.
    for (const node of [$('place-picker'), $('discord-box')]) $('apply-form').append(node);
    const list = $('my-rows');
    list.replaceChildren();
    if (app.editable) list.append(coloursRow());
    list.append(...rows().map(drawRow));
  }

  /* ---------- the rest ---------- */

  const STATES = { declined: 'apply.declined', withdrawn: 'apply.withdrawn', expired: 'apply.expired' };

  function drawState() {
    const says = (big, ...small) => {
      const line = el('small');
      line.append(...small.filter(Boolean).flatMap((part, n) => (n ? [' ', part] : [part])));
      $('my-state').replaceChildren(big, ...(line.childNodes.length ? [line] : []));
    };
    const proof = app.proof || {};
    const last = app.last || {};
    const page = () => {
      const a = el('a', '', T('apply.openPage'));
      a.href = `/e/${encodeURIComponent(app.event)}`;
      return a;
    };
    if (STATES[app.status]) says(T(STATES[app.status]), app.status === 'declined' && app.decided_note);
    else if (app.status === 'open') {
      says(T('apply.sent'), app.mail === 'failed' && T('apply.mailFailed'), T(proof.ok ? 'apply.waitingProof' : app.again ? 'apply.waitingMail' : 'apply.waiting'),
        T(draft.cover || draft.logo ? 'apply.canChange' : 'apply.canDress'));
    } else if (!app.editable) says(T('apply.over'));
    else if (app.pending) says(T('apply.waitingChange'), T('apply.waitingChangeMore'), page());
    else if (last.state === 'refused') says(T('apply.refused'), last.note && T('apply.ourNote', { note: last.note }), page());
    else says(T(last.state === 'accepted' ? 'apply.accepted' : 'apply.approved'), page());
  }

  function drawProof() {
    const box = $('my-proof');
    const proof = app.proof || {};
    box.hidden = !app.how;
    if (!app.how) return;
    fill($('st-lead'), 'apply.proofLead', { domain: el('b', '', app.domain) });
    fill($('st-file-lead'), 'apply.fileLead', { url: el('code', '', app.how.file_url) });
    $('st-file').textContent = app.how.file;
    fill($('st-dns'), 'apply.dnsLead', { name: el('code', '', app.how.dns_name), value: el('code', '', app.how.dns_value) });
    // A new website of a live event: its tick goes unless this is done.
    if (proof.at || online()) box.open = true;
    if (proof.ok) message($('st-message'), T('apply.found'), 'ok');
    else message($('st-message'), proof.at ? T('apply.notFound', { detail: proof.detail }) : '', 'error');
  }

  function drawFoot() {
    $('my-foot').hidden = !app.editable;
    $('my-link-words').textContent = T(app.again ? 'apply.linkMail' : 'apply.linkOnly');
    $('my-copy').textContent = T('apply.copy');
    $('my-withdraw').textContent = T(online() ? 'apply.takeBack' : 'apply.withdraw');
    $('my-withdraw').hidden = online() && !app.pending;
  }

  function drawSave() {
    const list = app.editable ? changed() : [];
    const text = busy || problem || T('apply.changedWhat', { what: list.map((id) => T(WORD[id])).join(', ') });
    $('my-save').hidden = !list.length && !problem && !busy;
    $('my-what').textContent = text;
    $('my-save').classList.toggle('is-bad', Boolean(problem) && !busy);
    $('my-undo').hidden = Boolean(busy);
    $('my-undo').textContent = T(list.length ? 'apply.undo' : 'apply.close');
    $('my-send').hidden = !list.length || Boolean(busy);
    $('my-send').textContent = T(online() ? 'apply.suggestSend' : 'apply.save');
  }

  function draw() {
    if (!app) return;
    if (sent) {
      drawBanner();
      drawLogo();
      drawRows();
      wear();
    }
    $('my-name').textContent = draft.name;
    drawState();
    drawProof();
    drawFoot();
    drawSave();
  }

  /** What the server says now, and the details if they can still be changed. */
  async function take(answer) {
    const details = answer.editable ? await call('/details') : null;
    app = answer;
    sent = details || Object.assign({ cover: '', cover_focus: 50, cover_credit: '', logo: '', style: '', accent: '', ground: '', note: '', email: '' }, answer);
    if (!details) {
      // Over or decided: read only, the banner of an event that is online included.
      sent.latitude = sent.latitude || 0;
      sent.longitude = sent.longitude || 0;
    } else if (!online()) {
      FW_DISCORD.init(sent.discord_connect);
      FW_DISCORD.set(sent);
    }
    discord = discordNow();
    picks = sent.picks || null;
    draft = Object.assign({}, sent);
    open = '';
    problem = '';
    fresh = false;
    $('mine').hidden = false;
    draw();
  }

  /* ---------- the buttons ---------- */

  $('my-logo-file').addEventListener('change', (event) => {
    if (event.target.files[0]) upload(event.target.files[0], 'logo');
    event.target.value = '';
  });

  $('my-undo').addEventListener('click', () => {
    if (!changed().length) problem = '';
    else {
      draft = Object.assign({}, sent);
      picks = sent.picks || null;
      problem = '';
      open = '';
      fresh = false;
      if (!online()) FW_DISCORD.set(sent);
    }
    draw();
  });

  function wrong(id, key) {
    problem = T(key);
    if (open !== id) { open = id; draw(); } else drawSave();
  }

  $('my-send').addEventListener('click', async () => {
    if (draft.name.trim().length < 3) return wrong('name', 'apply.needName');
    if (!draft.start || !draft.end) return wrong('dates', 'apply.needDates');
    if (draft.end < draft.start) return wrong('dates', 'apply.needOrder');
    if (/^(?!https:)[a-z]+:/i.test(draft.website.trim())) return wrong('website', 'apply.needWebsite');
    if (!online() && !/^\S+@\S+\.\S+$/.test(draft.email.trim())) return wrong('email', 'apply.needEmail');
    if (!online() && FW_DISCORD.problem()) return wrong('discord', FW_DISCORD.problem());
    const body = { lang: I18N ? I18N.getLang() : 'en' };
    for (const key of Object.keys(LABEL)) if (!(online() && (key === 'email' || key === 'keep'))) body[key] = draft[key];
    if (!online()) Object.assign(body, FW_DISCORD.body());
    busy = T('apply.saving');
    problem = '';
    drawSave();
    try {
      const answer = await call('/edit', { method: 'POST', body });
      busy = '';
      await take(answer);
      $('my-said').textContent = online() ? '' : T('apply.saved');
      window.scrollTo(0, 0);
    } catch (why) {
      busy = '';
      problem = why.message;
      drawSave();
    }
    return undefined;
  });

  $('my-copy').addEventListener('click', () => {
    if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(() => { $('my-said').textContent = T('apply.copied'); }, () => {});
  });

  $('my-renew').addEventListener('click', async () => {
    if (!window.confirm(T('apply.renewAsk'))) return;
    try {
      const answer = await call('/renew', { method: 'POST' });
      FW_APPLY.setKey(FW_APPLY.id(), answer.key);
      $('my-said').textContent = T('apply.renewed');
    } catch (why) {
      $('my-said').textContent = why.message;
    }
  });

  $('my-withdraw').addEventListener('click', async () => {
    if (!window.confirm(T(online() ? 'apply.takeBackAsk' : 'apply.withdrawAsk'))) return;
    try {
      await take(await call('/withdraw', { method: 'POST' }));
      window.scrollTo(0, 0);
    } catch (why) {
      $('my-said').textContent = why.message;
    }
  });

  $('st-check').addEventListener('click', async () => {
    const button = $('st-check');
    button.disabled = true;
    message($('st-message'), T('apply.checking'));
    try {
      // Only the answer: what is being changed above stays.
      app = await call('/check', { method: 'POST' });
      drawState();
      drawProof();
    } catch (why) {
      message($('st-message'), why.message, 'error');
    }
    button.disabled = false;
  });

  document.addEventListener('fw:lang', draw);
  document.addEventListener('fw:discord', () => { if (app && sent) drawSave(); });
  $('discord-box').addEventListener('change', () => { if (app && sent) drawSave(); });
  window.addEventListener('beforeunload', (event) => { if (app && app.editable && changed().length) event.preventDefault(); });

  window.FW_MINE = {
    open: take,
    close() { app = null; $('mine').hidden = true; $('my-banner').hidden = true; $('my-save').hidden = true; },
  };
})();
