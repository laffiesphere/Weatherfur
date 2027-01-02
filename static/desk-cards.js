/* Editing the furcasters' cards (/furcaster/cards, app/desk/furcards.py).

   The server sends the cards this login may change and, per card, the fields
   it may change (`may`): only those are drawn. It checks them again on every
   save. Only what changed is sent, so two people at one card do not undo each
   other's fields. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  const DEGREES = [['hobby', 'Hobby meteorologist'], ['bachelor', 'Bachelor'], ['master', 'Master']];
  let data = { cards: [] };
  let saved = null; // the card as the server has it
  let draft = null; // the card as it is being edited

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `dk-message${kind ? ` is-${kind}` : ''}`;
  }

  async function api(path, method, body, file) {
    const init = { method: method || 'GET', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } };
    if (file) init.body = file;
    else if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    const response = await fetch(`/furcaster/api${path}`, init);
    let answer = null;
    try {
      answer = await response.json();
    } catch (error) {
      answer = null;
    }
    if (response.ok) return answer;
    const why = answer && answer.detail;
    const text = Array.isArray(why) ? why.map((d) => `${(d.loc || []).slice(1).join(' ')}: ${d.msg}`).join('; ') : why;
    const problem = new Error(text || `The server answered ${response.status}`);
    problem.status = response.status;
    throw problem;
  }

  const copy = (value) => JSON.parse(JSON.stringify(value));
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  /** The fields that differ from what the server has. */
  function changes() {
    const out = {};
    if (!draft) return out;
    for (const key of draft.may) if (!same(draft[key], saved[key])) out[key] = draft[key];
    return out;
  }

  /* ---------- the card beside the fields ---------- */

  function preview() {
    const host = $('ce-card');
    host.innerHTML = '';
    const who = Object.assign({}, draft);
    // The JPEG beside the old picture, for browsers without WebP.
    if (draft.image !== saved.image) delete who.fallback;
    host.append(FW_FURCARD.card(Number(who.number) || 1, 1, who));
    const dirty = Object.keys(changes()).length > 0;
    $('ce-save').disabled = !dirty;
    $('ce-undo').hidden = !dirty;
  }

  /* ---------- the fields ---------- */

  function wrap(label, node, wide, tag) {
    const box = el(tag || 'label', wide ? 'is-wide' : '');
    box.append(el('span', 'dk-field-label', label), node);
    return box;
  }

  function line(label, key, most, hint) {
    const input = el('input', 'dk-input');
    input.type = 'text';
    input.maxLength = most;
    input.value = draft[key] || '';
    if (hint) input.placeholder = hint;
    input.addEventListener('input', () => {
      draft[key] = input.value;
      preview();
    });
    return wrap(label, input);
  }

  function words(label, lang) {
    const area = el('textarea', 'dk-input');
    area.maxLength = 600;
    area.rows = 4;
    area.value = (draft.about || {})[lang] || '';
    area.addEventListener('input', () => {
      draft.about = Object.assign({}, draft.about, { [lang]: area.value });
      preview();
    });
    return wrap(label, area, true);
  }

  /** The font of the name, each shown as this name in it. */
  function fonts() {
    const host = el('div', 'ce-fonts');
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', 'Font of the name');
    for (const id of Object.keys(FW_FURCARD.FONTS)) {
      const button = el('button', null, draft.name);
      button.type = 'button';
      button.title = FW_FURCARD.FONTS[id][0];
      if (id) button.dataset.font = id;
      button.setAttribute('aria-label', FW_FURCARD.FONTS[id][0]);
      button.setAttribute('aria-pressed', String((draft.font || '') === id));
      button.addEventListener('click', () => {
        draft.font = id;
        for (const other of host.children) other.setAttribute('aria-pressed', String(other === button));
        preview();
      });
      host.append(button);
    }
    return wrap('Font of the name', host, true, 'div');
  }

  function tick(label, key) {
    const box = el('label', 'dk-check');
    const input = el('input');
    input.type = 'checkbox';
    input.checked = Boolean(draft[key]);
    input.addEventListener('change', () => {
      draft[key] = input.checked;
      preview();
    });
    box.append(input, document.createTextNode(` ${label}`));
    return box;
  }

  function links() {
    const host = el('div');
    const list = el('div');
    const add = el('button', 'press is-small', 'Add a link');
    add.type = 'button';
    function draw() {
      list.innerHTML = '';
      draft.links.forEach((link, index) => {
        const row = el('div', 'ce-link');
        for (const [key, hint, most] of [['label', 'Bluesky', 30], ['url', 'https://', 300]]) {
          const input = el('input', 'dk-input');
          input.type = key === 'url' ? 'url' : 'text';
          input.maxLength = most;
          input.value = link[key];
          input.placeholder = hint;
          input.setAttribute('aria-label', key === 'url' ? 'Address' : 'Name of the link');
          input.addEventListener('input', () => {
            link[key] = input.value.trim();
            preview();
          });
          row.append(input);
        }
        const drop = el('button', 'press is-small', 'Remove');
        drop.type = 'button';
        drop.addEventListener('click', () => {
          draft.links.splice(index, 1);
          draw();
          preview();
        });
        row.append(drop);
        list.append(row);
      });
      add.hidden = draft.links.length >= 8;
    }
    add.addEventListener('click', () => {
      draft.links.push({ label: '', url: '' });
      draw();
      preview();
      list.lastChild.querySelector('input').focus();
    });
    draw();
    host.append(list, add);
    return wrap('Links', host, true, 'div');
  }

  /** How they like to be asked ("Ask us about it"): one of their links with
      a tap, or anything typed. */
  function contact() {
    const host = el('div');
    const row = el('div', 'ce-link');
    const fields = {};
    const put = (how, to) => {
      draft.contact = { how, to };
      fields.how.value = how;
      fields.to.value = to;
      preview();
    };
    for (const [key, label, hint, most] of [['how', 'How', 'Discord', 30], ['to', 'Where', 'Your name there, a link or an email address', 200]]) {
      const input = fields[key] = el('input', 'dk-input');
      input.type = 'text';
      input.maxLength = most;
      input.value = draft.contact[key];
      input.placeholder = hint;
      input.setAttribute('aria-label', label);
      input.addEventListener('input', () => {
        draft.contact = { how: fields.how.value.trim(), to: fields.to.value.trim() };
        preview();
      });
      row.append(input);
    }
    const quick = el('div', 'dk-chiprow');
    for (const l of draft.links.filter((x) => x.label && x.url)) {
      const b = el('button', null, l.label);
      b.type = 'button';
      b.addEventListener('click', () => put(l.label, l.url));
      quick.append(b);
    }
    const none = el('button', null, 'No preference');
    none.type = 'button';
    none.addEventListener('click', () => put('', ''));
    quick.append(none);
    host.append(quick, row, el('p', 'dk-note', 'Shown to everyone under "Ask us about it". Without one, all your links are.'));
    return wrap('Preferred contact', host, true, 'div');
  }

  function pictures() {
    const host = el('div', 'ce-pictures');
    const face = el('img', 'ce-face');
    face.alt = 'The face beside their advisories';
    const showFace = () => {
      face.hidden = !draft.icon;
      if (draft.icon) face.src = draft.icon;
    };
    const slug = draft.slug;
    for (const [which, label] of [['card', 'Card picture'], ['face', 'Face']]) {
      const input = el('input');
      input.type = 'file';
      input.accept = 'image/jpeg,image/png,image/webp';
      input.hidden = true;
      const button = el('button', 'press is-small', `${label} ...`);
      button.type = 'button';
      button.addEventListener('click', () => input.click());
      input.addEventListener('change', async () => {
        const file = input.files[0];
        input.value = '';
        if (!file) return;
        button.disabled = true;
        say($('ce-message'), 'Uploading ...');
        try {
          const kept = await api(`/cards/${encodeURIComponent(slug)}/picture?which=${which}`, 'POST', undefined, file);
          if (!draft || draft.slug !== slug) return; // another card was picked meanwhile
          if (which === 'card') {
            draft.image = kept.url;
            if (!draft.icon) draft.icon = kept.face;
          } else draft.icon = kept.url;
          say($('ce-message'), 'Uploaded. Save to put it on the card.', 'ok');
          showFace();
          preview();
        } catch (problem) {
          say($('ce-message'), problem.message, 'error');
        } finally {
          button.disabled = false;
        }
      });
      if (which === 'face') host.append(face);
      host.append(input, button);
    }
    showFace();
    const box = wrap('Pictures', host, true, 'div');
    box.append(el('p', 'dk-note', 'Your own art or photo, or a commission. No AI pictures.'));
    return box;
  }

  function degree() {
    const pick = el('select', 'dk-input');
    for (const [value, label] of DEGREES) pick.append(new Option(label, value));
    pick.value = draft.degree;
    pick.addEventListener('change', () => {
      draft.degree = pick.value;
      preview();
    });
    return wrap('Degree', pick);
  }

  /** Whose card it is. Their own is one tap, anyone else's is their id. */
  function owner() {
    const box = line('Discord user ID of its furcaster', 'owner', 22);
    if (!data.me || draft.owner || data.cards.some((card) => card.mine)) return box;
    const host = el('div');
    const mine = el('button', 'dk-textbtn', 'This is me');
    mine.type = 'button';
    mine.addEventListener('click', () => {
      box.querySelector('input').value = data.me;
      draft.owner = data.me;
      preview();
    });
    host.append(box, mine);
    return host;
  }

  function number() {
    const input = el('input', 'dk-input');
    input.type = 'number';
    input.min = 1;
    input.max = 999;
    input.value = draft.number;
    input.addEventListener('input', () => {
      draft.number = Number(input.value);
      preview();
    });
    return wrap('Card number', input);
  }

  function drawFields() {
    const host = $('ce-fields');
    host.innerHTML = '';
    const may = (key) => draft.may.indexOf(key) !== -1;
    const part = (title) => host.append(el('h2', 'is-wide', title));
    if (may('about')) {
      part('About');
      host.append(pictures(), line('Knows best', 'specialty', 80, 'Thunderstorms, clouds'), line('Region', 'region', 60, 'Northern Germany'),
        line('Species', 'species', 40), words('In English', 'en'), words('In German', 'de'));
      part('How to reach you');
      host.append(links(), contact());
      part('Lettering');
      host.append(fonts());
    }
    if (may('name')) {
      part('For the admin');
      host.append(line('Name', 'name', 40), number(), degree(), owner(),
        tick('Show on the pages', 'shown'), tick('Lead furcaster, the middle card', 'lead'));
    }
    $('ce-hidden').hidden = Boolean(saved.shown);
    $('ce-remove').hidden = !may('name');
  }

  /* ---------- which card ---------- */

  function open(card) {
    saved = card || null;
    draft = card ? copy(card) : null;
    $('ce-one').hidden = !card;
    say($('ce-message'), '');
    drawPick();
    if (!card) return;
    draft.links = draft.links || [];
    saved.links = saved.links || [];
    draft.contact = draft.contact || { how: '', to: '' };
    saved.contact = saved.contact || { how: '', to: '' };
    draft.font = draft.font || '';
    saved.font = saved.font || '';
    drawFields();
    preview();
  }

  function drawPick() {
    const host = $('ce-pick');
    host.innerHTML = '';
    host.hidden = data.cards.length < 2;
    for (const card of data.cards) {
      const button = el('button', null, card.name);
      button.type = 'button';
      button.setAttribute('aria-pressed', String(Boolean(saved) && saved.slug === card.slug));
      if (card.mine) button.append(el('small', null, 'yours'));
      if (!card.shown) button.append(el('small', null, 'hidden'));
      button.addEventListener('click', () => {
        if (Object.keys(changes()).length && !window.confirm(`Leave ${saved.name} without saving?`)) return;
        open(card);
      });
      host.append(button);
    }
  }

  /** Logged in to the admin in this browser: no second login (app/admin.py
   *  desk). Asked once, and not over a login that says who it is. */
  let asked = false;
  async function fromAdmin() {
    if (asked) return false;
    asked = true;
    try {
      const response = await fetch('/admin/api/desk', { method: 'POST', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } });
      return response.ok;
    } catch (error) {
      return false;
    }
  }

  async function load(slug) {
    try {
      try {
        data = await api('/cards');
      } catch (problem) {
        if (problem.status !== 401 || !(await fromAdmin())) throw problem;
        data = await api('/cards');
      }
      if (!data.discord && !data.may_add && (await fromAdmin())) data = await api('/cards');
    } catch (problem) {
      $('ce-login').hidden = problem.status !== 401;
      say($('ce-note'), problem.status === 401 ? 'Log in first.' : problem.message, problem.status === 401 ? '' : 'error');
      return;
    }
    $('logout').hidden = false;
    $('ce-add').hidden = !data.may_add;
    $('ce-ask').hidden = !data.may_ask || data.may_add;
    if (!data.cards.length) {
      say($('ce-note'), data.may_ask ? 'You have no profile yet. A new one stays hidden until an admin shows it.'
        : data.discord ? 'Your role may not change profiles. The admin decides which role may.'
          : 'Log in with Discord for a profile of your own.');
    } else say($('ce-note'), '');
    open(data.cards.find((c) => c.slug === slug) || data.cards.find((c) => c.mine) || data.cards[0]);
  }

  /* ---------- what the buttons do ---------- */

  $('ce-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const body = changes();
    if (!Object.keys(body).length) return;
    $('ce-save').disabled = true;
    say($('ce-message'), 'Saving ...');
    try {
      const card = await api(`/cards/${encodeURIComponent(saved.slug)}`, 'PUT', body);
      await load(card.slug);
      say($('ce-message'), card.shown ? 'Saved. It is on the pages now.' : 'Saved.', 'ok');
    } catch (problem) {
      say($('ce-message'), problem.message, 'error');
      $('ce-save').disabled = false;
    }
  });

  $('ce-undo').addEventListener('click', () => open(saved));

  let armed = 0;
  $('ce-remove').addEventListener('click', async () => {
    const button = $('ce-remove');
    if (!armed) {
      button.textContent = 'Click again: it is gone for good';
      armed = setTimeout(() => {
        armed = 0;
        button.textContent = 'Remove this profile';
      }, 4000);
      return;
    }
    clearTimeout(armed);
    armed = 0;
    button.textContent = 'Remove this profile';
    try {
      await api(`/cards/${encodeURIComponent(saved.slug)}`, 'DELETE');
      await load();
    } catch (problem) {
      say($('ce-message'), problem.message, 'error');
    }
  });

  $('ce-ask-button').addEventListener('click', async () => {
    try {
      const card = await api('/cards/mine', 'POST');
      await load(card.slug);
    } catch (problem) {
      say($('ce-note'), problem.message, 'error');
    }
  });

  $('ce-add').addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = event.currentTarget.elements.name;
    try {
      const card = await api('/cards', 'POST', { name: input.value });
      input.value = '';
      await load(card.slug);
    } catch (problem) {
      say($('ce-note'), problem.message, 'error');
    }
  });

  $('logout').addEventListener('click', async () => {
    try {
      await api('/logout', 'POST');
    } finally {
      location.href = '/furcaster?out';
    }
  });

  window.addEventListener('beforeunload', (event) => {
    if (Object.keys(changes()).length) event.preventDefault();
  });

  FW_FURCARD.foil($('ce-card'));
  load();
})();
