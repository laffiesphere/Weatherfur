/* User-facing name: Mascot (2026-12-13); the file keeps "fanart" (static/mascot.js is the event page's mascot).

   The mascot page (clean round 2026-12-13): /mascot and /mascot/edit (the
   first addresses, /fanart and /fanart/edit, redirect here).

   /mascot shows the owner's reference sheet(s), a form to share a piece and
   the gallery of approved pieces. After sending, the page shows the piece's
   edit token once, with a reminder to keep it (and the Discord to ask on
   if it is lost). /mascot/edit opens a piece with that token: change the
   name, links, note or picture, or take it down.

   The token only ever travels in a POST body (app/fanart.py), never in an
   address, where logs and the browser history would keep it.

   Everything the visitors typed is drawn with textContent, never as HTML.
   Own words in English and German below; the language comes from i18n.js.
   ES2018 (tests/test_frontend_syntax.py). */
(function () {
  'use strict';

  const STRINGS = {
    en: {
      title: 'Mascot',
      intro: 'Meet Weatherfur\'s mascot. Fanart is very welcome: draw your take and share it below.',
      shareJump: 'Share your art',
      refsNone: 'The mascot\'s reference sheet is on its way.',
      refAlt: 'Mascot reference sheet {n}',
      refPick: 'Show reference sheet {n}',
      shareTitle: 'Share your art of the mascot',
      pick: 'Pick your picture',
      pickNew: 'Replace the picture',
      pickHint: 'PNG, JPEG, WebP or GIF, at least {px} px, up to {mb} MB',
      artist: 'Artist name',
      links: 'Where to find you',
      linkFirst: 'https://bsky.app/profile/you',
      linkMore: 'Another link',
      addLink: 'Add a link',
      note: 'A short note',
      optional: '(optional)',
      left: '{n} left',
      consent: 'I made this, and Weatherfur may show it with my name.',
      send: 'Send for a check',
      sending: 'Sending…',
      editLink: 'Already shared? Change your entry',
      doneHead: 'Thanks! Your art is in.',
      doneNext: 'It shows on the mascot page once the team has had a look.',
      copy: 'Copy token',
      copied: 'Copied',
      keep: 'Keep this token: you need it to change your entry on the mascot page later.',
      lost: 'Lost it? Message us on',
      discord: 'Discord',
      openEdit: 'Edit page',
      again: 'Share another piece',
      leave: 'Your token is not copied yet. Leave anyway?',
      galleryTitle: 'Fanart from the community',
      pieceAlt: 'Mascot fanart by {artist}',
      editTitle: 'Change your mascot art',
      editIntro: 'Paste the token you got when you shared it.',
      back: 'Back to the mascot page',
      tokenLabel: 'Your token',
      open: 'Open',
      opening: 'Opening…',
      save: 'Save',
      saving: 'Saving…',
      saved: 'Saved.',
      savedCheck: 'Saved. The team has a quick look before it shows again.',
      withdraw: 'Take it down',
      withdrawSure: 'Click again to take it down for good',
      goneHead: 'Your piece is gone. Thanks for sharing it!',
      'status.pending': 'Waiting for a check. It shows in the gallery once the team has had a look.',
      'status.approved': 'In the gallery. A change goes back to the team for a quick look.',
      'status.hidden': 'Not in the gallery: the team took it out.',
      'err.image': 'Pick a picture of your art.',
      'err.image-type': 'Use a PNG, JPEG, WebP or GIF picture.',
      'err.image-big': 'That picture is over {mb} MB. Export a smaller one.',
      'err.image-small': 'That picture is too small: at least {px} px on each side.',
      'err.artist': 'Add your artist name (up to {max} characters).',
      'err.links': 'A link must be a web address, like https://bsky.app/profile/you.',
      'err.note': 'The note is at most {max} characters.',
      'err.consent': 'Tick the box to say you made it.',
      'err.token': 'That token does not match any piece. Check it, or ask us on Discord.',
      'err.rate': 'Too many tries. Wait a few minutes.',
      'err.busy': 'Lots of art is waiting for a check right now. Try again in a day or two.',
      'err.net': 'Could not reach the site. Try again.',
    },
    de: {
      title: 'Maskottchen',
      intro: 'Das ist Weatherfurs Maskottchen. Fanart ist sehr willkommen: Zeichne deine Version und teile sie unten.',
      shareJump: 'Teile deine Kunst',
      refsNone: 'Das Referenzblatt des Maskottchens kommt bald.',
      refAlt: 'Referenzblatt des Maskottchens {n}',
      refPick: 'Referenzblatt {n} zeigen',
      shareTitle: 'Teile deine Fanart vom Maskottchen',
      pick: 'Wähle dein Bild',
      pickNew: 'Bild ersetzen',
      pickHint: 'PNG, JPEG, WebP oder GIF, mindestens {px} px, bis {mb} MB',
      artist: 'Name als Artist',
      links: 'Wo man dich findet',
      linkFirst: 'https://bsky.app/profile/du',
      linkMore: 'Noch ein Link',
      addLink: 'Link hinzufügen',
      note: 'Eine kurze Notiz',
      optional: '(optional)',
      left: 'noch {n}',
      consent: 'Ich habe das gemacht, und Weatherfur darf es mit meinem Namen zeigen.',
      send: 'Zur Prüfung senden',
      sending: 'Wird gesendet…',
      editLink: 'Schon geteilt? Eintrag ändern',
      doneHead: 'Danke! Deine Kunst ist da.',
      doneNext: 'Sie erscheint auf der Maskottchen-Seite, sobald das Team kurz draufgeschaut hat.',
      copy: 'Token kopieren',
      copied: 'Kopiert',
      keep: 'Bewahre diesen Token auf: Du brauchst ihn, um deinen Eintrag auf der Maskottchen-Seite später zu ändern.',
      lost: 'Verloren? Schreib uns auf',
      discord: 'Discord',
      openEdit: 'Seite zum Ändern',
      again: 'Noch ein Bild teilen',
      leave: 'Dein Token ist noch nicht kopiert. Trotzdem gehen?',
      galleryTitle: 'Fanart aus der Community',
      pieceAlt: 'Maskottchen-Fanart von {artist}',
      editTitle: 'Deine Maskottchen-Fanart ändern',
      editIntro: 'Füge den Token ein, den du beim Teilen bekommen hast.',
      back: 'Zurück zur Maskottchen-Seite',
      tokenLabel: 'Dein Token',
      open: 'Öffnen',
      opening: 'Wird geöffnet…',
      save: 'Speichern',
      saving: 'Wird gespeichert…',
      saved: 'Gespeichert.',
      savedCheck: 'Gespeichert. Das Team schaut kurz drauf, bevor es wieder erscheint.',
      withdraw: 'Herausnehmen',
      withdrawSure: 'Noch mal klicken, um es endgültig herauszunehmen',
      goneHead: 'Dein Bild ist weg. Danke fürs Teilen!',
      'status.pending': 'Wartet auf die Prüfung. Es erscheint in der Galerie, sobald das Team kurz draufgeschaut hat.',
      'status.approved': 'In der Galerie. Eine Änderung geht noch mal kurz ans Team.',
      'status.hidden': 'Nicht in der Galerie: Das Team hat es herausgenommen.',
      'err.image': 'Wähle ein Bild deiner Kunst.',
      'err.image-type': 'Nimm ein PNG-, JPEG-, WebP- oder GIF-Bild.',
      'err.image-big': 'Das Bild ist größer als {mb} MB. Exportiere ein kleineres.',
      'err.image-small': 'Das Bild ist zu klein: mindestens {px} px auf jeder Seite.',
      'err.artist': 'Gib deinen Namen als Artist an (bis {max} Zeichen).',
      'err.links': 'Ein Link muss eine Webadresse sein, etwa https://bsky.app/profile/du.',
      'err.note': 'Die Notiz hat höchstens {max} Zeichen.',
      'err.consent': 'Setz das Häkchen, dass du es gemacht hast.',
      'err.token': 'Zu diesem Token gibt es kein Bild. Prüf ihn oder frag uns auf Discord.',
      'err.rate': 'Zu viele Versuche. Warte ein paar Minuten.',
      'err.busy': 'Gerade wartet viel Kunst auf die Prüfung. Versuch es in ein, zwei Tagen noch mal.',
      'err.net': 'Die Seite ist gerade nicht erreichbar. Versuch es noch mal.',
    },
  };

  /* What the server allows; /api/mascot sends the real numbers. */
  const LIMITS = { bytes: 20 * 1024 * 1024, min_px: 600, links: 5, artist: 60, note: 300 };
  const TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];

  const lang = () => (window.EFW_I18N && EFW_I18N.getLang() === 'de' ? 'de' : 'en');
  function S(key, vars) {
    let text = (STRINGS[lang()] || STRINGS.en)[key] || STRINGS.en[key] || key;
    const all = Object.assign({ px: LIMITS.min_px, mb: Math.round(LIMITS.bytes / 1048576), max: '' }, vars || {});
    for (const name of Object.keys(all)) text = text.split(`{${name}}`).join(all[name]);
    return text;
  }
  const $ = (id) => document.getElementById(id);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  // /fanart/edit too, should a cached page ever be opened there.
  const mode = /^\/(mascot|fanart)\/edit$/.test(location.pathname.replace(/\/+$/, '')) ? 'edit' : 'gallery';
  let data = null; // /api/mascot
  let refShown = 0;

  /* ---------- words ---------- */

  /** Every data-t element gets its words in the current language. */
  function words() {
    for (const node of document.querySelectorAll('[data-t]')) node.textContent = S(node.dataset.t);
    document.title = `${S(mode === 'edit' ? 'editTitle' : 'title')} – Weatherfur`;
    for (const form of forms) form.refresh();
  }

  /* ---------- talking to the server ---------- */

  /** POST JSON from this page (the header tells the server it is ours).
   *  Resolves to { ok, status, body }; a network failure to status 0. */
  function send(path, payload) {
    return fetch(path, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-FW-Request': '1' },
      body: JSON.stringify(payload),
    })
      .then((response) => response.json().catch(() => ({})).then((body) => ({ ok: response.ok, status: response.status, body })))
      .catch(() => ({ ok: false, status: 0, body: {} }));
  }

  /** The server's reason as words for the reader, and the field it is about. */
  function reason(result) {
    const detail = (result.body && result.body.detail) || {};
    const code = typeof detail === 'object' && detail.code ? detail.code : '';
    if (result.status === 0) return { code: 'net', text: S('err.net') };
    if (code && STRINGS.en[`err.${code}`]) return { code, text: S(`err.${code}`, maxFor(code)) };
    const text = typeof detail === 'string' ? detail : detail.message || `${result.status}`;
    return { code, text };
  }
  const maxFor = (code) => ({ max: code === 'artist' ? LIMITS.artist : LIMITS.note });

  function say(node, text, kind) {
    node.hidden = !text;
    node.textContent = text || '';
    node.className = `fa-message${kind ? ` is-${kind}` : ''}`;
  }

  /* ---------- the fields both forms share ---------- */

  const forms = [];

  /** The picture and the words, cloned from the page's <template>. */
  function fields(slot) {
    const box = $('fa-fields').content.firstElementChild.cloneNode(true);
    slot.append(box);
    const file = box.querySelector('input[type=file]');
    const preview = box.querySelector('.fa-preview');
    const drop = box.querySelector('.fa-drop');
    const list = box.querySelector('.fa-link-list');
    const add = box.querySelector('.fa-add-link');
    const note = box.querySelector('textarea');
    const count = box.querySelector('.fa-count');
    const state = { picked: null, size: null, shown: '' };

    function addLink(value) {
      if (list.children.length >= LIMITS.links) return;
      const input = el('input');
      input.type = 'url';
      input.name = 'link';
      input.maxLength = 300;
      input.autocomplete = 'url';
      input.spellcheck = false;
      input.value = value || '';
      list.append(input);
      placeholders();
      add.hidden = list.children.length >= LIMITS.links;
    }
    function placeholders() {
      Array.prototype.forEach.call(list.children, (input, i) => { input.placeholder = S(i ? 'linkMore' : 'linkFirst'); });
    }
    function counter() {
      const left = LIMITS.note - note.value.length;
      count.textContent = left < 80 ? S('left', { n: left }) : '';
    }
    function showPicture(url) {
      state.shown = url || '';
      preview.hidden = !url;
      if (url) preview.src = url;
      drop.classList.toggle('has-picture', Boolean(url));
    }

    add.addEventListener('click', () => {
      addLink('');
      list.lastElementChild.focus();
    });
    note.addEventListener('input', counter);
    file.addEventListener('change', () => pick(file.files && file.files[0]));
    // Dropping a file onto the box works like picking it.
    drop.addEventListener('dragover', (event) => {
      event.preventDefault();
      drop.classList.add('is-over');
    });
    drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
    drop.addEventListener('drop', (event) => {
      event.preventDefault();
      drop.classList.remove('is-over');
      const dropped = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (dropped) pick(dropped);
    });

    /** Look at the file before anything is sent: its type, its size in
     *  bytes and in pixels. The server checks again; this only saves a
     *  long upload on a con's Wi-Fi that would be refused anyway. */
    function pick(chosen) {
      state.picked = null;
      state.size = null;
      api.wrong('image', '');
      if (!chosen) return;
      if (TYPES.indexOf(chosen.type) < 0) {
        api.wrong('image', S('err.image-type'));
        return;
      }
      if (chosen.size > LIMITS.bytes) {
        api.wrong('image', S('err.image-big'));
        return;
      }
      const url = URL.createObjectURL(chosen);
      const probe = new Image();
      probe.onload = () => {
        if (probe.naturalWidth < LIMITS.min_px || probe.naturalHeight < LIMITS.min_px) {
          api.wrong('image', S('err.image-small'));
          URL.revokeObjectURL(url);
          return;
        }
        state.picked = chosen;
        showPicture(url);
      };
      probe.onerror = () => api.wrong('image', S('err.image-type'));
      probe.src = url;
    }

    const artist = box.querySelector('[name=artist]');
    /** The element to mark for each field the server or the page names. */
    const FIELD = { image: drop, artist, links: list, note };

    const api = {
      box,
      state,
      message: null,
      /** Mark a field as wrong (or right again, with no text). */
      wrong(name, text) {
        const target = FIELD[name];
        if (target) target.classList.toggle('is-wrong', Boolean(text));
        if (text && api.message) say(api.message, text, 'bad');
        else if (api.message) say(api.message, '');
      },
      fill(piece) {
        artist.value = piece.artist || '';
        note.value = piece.note || '';
        list.innerHTML = '';
        for (const link of piece.links || []) addLink(link.url);
        if (list.children.length < LIMITS.links) addLink('');
        showPicture(piece.url);
        state.picked = null;
        counter();
      },
      reset() {
        artist.value = '';
        note.value = '';
        file.value = '';
        list.innerHTML = '';
        addLink('');
        addLink('');
        showPicture('');
        state.picked = null;
        counter();
      },
      refresh() {
        placeholders();
        counter();
        const pickText = box.querySelector('[data-t=pick]');
        if (pickText && state.shown && !state.picked && mode === 'edit') pickText.textContent = S('pickNew');
        artist.maxLength = LIMITS.artist;
        note.maxLength = LIMITS.note;
      },
      /** What the form says, checked as far as the page can. */
      read() {
        const name = artist.value.trim();
        const links = Array.prototype.map.call(list.children, (input) => input.value.trim()).filter(Boolean);
        for (const field of Object.keys(FIELD)) api.wrong(field, '');
        if (!name || name.length > LIMITS.artist) return api.fail('artist', S('err.artist', { max: LIMITS.artist }));
        if (links.some((link) => !/^(https?:\/\/)?[^\s/.]+(\.[^\s/.]+)+(\/\S*)?$/i.test(link))) return api.fail('links', S('err.links'));
        if (note.value.length > LIMITS.note) return api.fail('note', S('err.note', { max: LIMITS.note }));
        return { artist: name, links, note: note.value };
      },
      fail(field, text) {
        api.wrong(field, text);
        const target = field === 'links' ? list.firstElementChild : field === 'image' ? file : FIELD[field];
        if (target && target.focus) target.focus();
        return null;
      },
      /** The picked file as a data URL, or '' when none was picked. */
      picture() {
        if (!state.picked) return Promise.resolve('');
        return new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ''));
          reader.onerror = () => reject(reader.error);
          reader.readAsDataURL(state.picked);
        });
      },
    };
    api.reset();
    forms.push(api);
    return api;
  }

  /** A button that says it is busy while a request runs. */
  function busy(button, key) {
    const idle = button.dataset.t;
    button.disabled = true;
    button.textContent = S(key);
    return () => {
      button.disabled = false;
      button.textContent = S(idle);
    };
  }

  /* ---------- /mascot: the reference sheets ---------- */

  function drawRefs() {
    const refs = (data && data.refs) || [];
    $('fa-refs').hidden = !refs.length;
    $('fa-refs-none').hidden = Boolean(refs.length) || !data;
    if (!refs.length) return;
    refShown = Math.min(refShown, refs.length - 1);
    const ref = refs[refShown];
    const img = $('fa-ref-img');
    img.src = ref.url;
    if (ref.width && ref.height) {
      img.width = ref.width;
      img.height = ref.height;
    }
    img.alt = ref.caption || S('refAlt', { n: refShown + 1 });
    $('fa-ref-open').href = ref.url;
    $('fa-ref-caption').textContent = ref.caption || '';
    $('fa-ref-caption').hidden = !ref.caption;
    // More than one sheet: small pictures under the big one to switch.
    const picks = $('fa-ref-picks');
    picks.innerHTML = '';
    picks.hidden = refs.length < 2;
    refs.forEach((one, index) => {
      const button = el('button', `fa-ref-pick${index === refShown ? ' is-on' : ''}`);
      button.type = 'button';
      button.setAttribute('role', 'tab');
      button.setAttribute('aria-selected', index === refShown ? 'true' : 'false');
      button.setAttribute('aria-label', one.caption || S('refPick', { n: index + 1 }));
      const thumb = el('img');
      thumb.src = one.url;
      thumb.alt = '';
      thumb.loading = 'lazy';
      button.append(thumb);
      button.addEventListener('click', () => {
        refShown = index;
        drawRefs();
      });
      picks.append(button);
    });
  }

  /* ---------- /mascot: the gallery ---------- */

  function piece(item) {
    const box = el('figure', 'fa-piece');
    const open = el('a', 'fa-piece-open');
    open.href = item.url;
    open.target = '_blank';
    open.rel = 'noopener';
    const img = el('img');
    img.src = item.url;
    img.alt = S('pieceAlt', { artist: item.artist });
    img.loading = 'lazy';
    img.decoding = 'async';
    if (item.width && item.height) {
      img.width = item.width;
      img.height = item.height;
    }
    open.append(img);
    const caption = el('figcaption');
    caption.append(el('strong', 'fa-piece-artist', item.artist));
    const links = (item.links || []).filter((link) => /^https?:\/\//.test(link.url || ''));
    if (links.length) {
      const row = el('span', 'fa-piece-links');
      for (const link of links) {
        const a = el('a', 'fa-chip', link.domain);
        a.href = link.url;
        a.target = '_blank';
        // Someone else's link, picked by them: no ranking credit, no window.opener.
        a.rel = 'nofollow noopener ugc';
        row.append(a);
      }
      caption.append(row);
    }
    if (item.note) caption.append(el('span', 'fa-piece-note', item.note));
    box.append(open, caption);
    return box;
  }

  function drawGallery() {
    const pieces = (data && data.pieces) || [];
    $('fa-gallery').hidden = !pieces.length;
    const grid = $('fa-grid');
    grid.innerHTML = '';
    for (const item of pieces) grid.append(piece(item));
  }

  /* ---------- /mascot: sharing a piece ---------- */

  let share = null;
  let tokenCopied = true;

  function startShare() {
    share = fields(document.querySelector('[data-fields=new]'));
    share.message = $('fa-form-message');
    const form = $('fa-form');
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      sendNew(form);
    });
    $('fa-copy').addEventListener('click', copyToken);
    $('fa-again').addEventListener('click', () => {
      tokenCopied = true;
      $('fa-token').textContent = '';
      $('fa-done').hidden = true;
      $('fa-share-title').hidden = false;
      form.hidden = false;
      share.reset();
      form.querySelector('[name=consent]').checked = false;
    });
    // Leaving with a token on screen that was never copied: ask first.
    window.addEventListener('beforeunload', (event) => {
      if (tokenCopied) return undefined;
      event.preventDefault();
      event.returnValue = S('leave');
      return S('leave');
    });
  }

  function sendNew(form) {
    const words = share.read();
    if (!words) return;
    if (!share.state.picked) {
      share.fail('image', S('err.image'));
      return;
    }
    const consent = form.querySelector('[name=consent]');
    consent.parentNode.classList.toggle('is-wrong', !consent.checked);
    if (!consent.checked) {
      say(share.message, S('err.consent'), 'bad');
      consent.focus();
      return;
    }
    const done = busy(form.querySelector('[type=submit]'), 'sending');
    share
      .picture()
      .then((image) => send('/api/mascot', Object.assign({ consent: true, image }, words)))
      .catch(() => ({ ok: false, status: 0, body: {} }))
      .then((result) => {
        done();
        if (!result.ok) {
          const why = reason(result);
          share.wrong(why.code.indexOf('image') === 0 ? 'image' : why.code, why.text);
          if (!share.message.textContent) say(share.message, why.text, 'bad');
          return;
        }
        showToken(result.body.token);
      });
  }

  /** The token, shown once. The form goes; the reminder comes. */
  function showToken(token) {
    $('fa-form').hidden = true;
    $('fa-share-title').hidden = true; // "Thanks!" says it now
    $('fa-token').textContent = token;
    $('fa-done').hidden = false;
    $('fa-copy').textContent = S('copy');
    tokenCopied = false;
    $('share').scrollIntoView({ block: 'start', behavior: 'smooth' });
    $('fa-copy').focus({ preventScroll: true });
  }

  /** The clipboard, or (on a page without HTTPS, where the browser has no
   *  clipboard API) the old way through a selection. */
  function copyToken() {
    const token = $('fa-token').textContent;
    const copied = () => {
      tokenCopied = true;
      $('fa-copy').textContent = S('copied');
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(token).then(copied, () => copyBySelection(token) && copied());
    } else if (copyBySelection(token)) {
      copied();
    }
  }

  function copyBySelection(text) {
    const area = el('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.append(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch (error) {
      ok = false;
    }
    area.remove();
    // Could not copy: select the token itself, for the reader's own Ctrl+C.
    if (!ok) {
      const range = document.createRange();
      range.selectNodeContents($('fa-token'));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    return ok;
  }

  /* ---------- /mascot/edit ---------- */

  let token = ''; // kept in this page only, for the saves after opening
  let editing = null;

  function startEdit() {
    editing = fields(document.querySelector('[data-fields=edit]'));
    editing.message = $('fa-edit-message');
    $('fa-open').addEventListener('submit', (event) => {
      event.preventDefault();
      openPiece();
    });
    $('fa-edit').addEventListener('submit', (event) => {
      event.preventDefault();
      savePiece();
    });
    armWithdraw();
  }

  function openPiece() {
    const typed = $('fa-token-in').value.trim();
    const message = $('fa-open-message');
    if (!typed) {
      say(message, S('err.token'), 'bad');
      return;
    }
    const done = busy($('fa-open').querySelector('[type=submit]'), 'opening');
    send('/api/mascot/mine', { token: typed }).then((result) => {
      done();
      if (!result.ok) {
        say(message, reason(result).text, 'bad');
        return;
      }
      token = typed;
      $('fa-token-in').value = '';
      say(message, '');
      $('fa-open-card').hidden = true;
      $('fa-edit-card').hidden = false;
      showPiece(result.body.piece);
    });
  }

  function showPiece(item) {
    editing.fill(item);
    editing.refresh();
    $('fa-status').textContent = S(`status.${item.status}`);
    $('fa-status').dataset.status = item.status;
  }

  function savePiece() {
    const words = editing.read();
    if (!words) return;
    const done = busy($('fa-edit').querySelector('[type=submit]'), 'saving');
    editing
      .picture()
      .then((image) => send('/api/mascot/mine/save', Object.assign({ token, image: image || null }, words)))
      .catch(() => ({ ok: false, status: 0, body: {} }))
      .then((result) => {
        done();
        if (!result.ok) {
          const why = reason(result);
          editing.wrong(why.code.indexOf('image') === 0 ? 'image' : why.code, why.text);
          if (!editing.message.textContent) say(editing.message, why.text, 'bad');
          return;
        }
        showPiece(result.body.piece);
        say(editing.message, S(result.body.piece.status === 'pending' ? 'savedCheck' : 'saved'), 'good');
      });
  }

  /** Taking it down asks twice: the first click arms it for a few seconds. */
  function armWithdraw() {
    const button = $('fa-withdraw');
    let armed = null;
    button.addEventListener('click', () => {
      if (!armed) {
        button.textContent = S('withdrawSure');
        button.classList.add('is-armed');
        armed = setTimeout(() => {
          armed = null;
          button.textContent = S('withdraw');
          button.classList.remove('is-armed');
        }, 4000);
        return;
      }
      clearTimeout(armed);
      armed = null;
      send('/api/mascot/mine/withdraw', { token }).then((result) => {
        if (!result.ok) {
          say(editing.message, reason(result).text, 'bad');
          return;
        }
        token = '';
        $('fa-edit-card').hidden = true;
        $('fa-gone').hidden = false;
      });
    });
  }

  /* ---------- start ---------- */

  function useDiscord(url) {
    if (typeof url !== 'string' || !/^https:\/\//.test(url)) return;
    for (const node of document.querySelectorAll('[data-discord-wrap]')) node.hidden = false;
    for (const a of document.querySelectorAll('a[data-discord]')) a.href = url;
  }

  function load() {
    return fetch('/api/mascot', { credentials: 'same-origin' })
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((body) => {
        data = body || { refs: [], pieces: [] };
        Object.assign(LIMITS, data.limits || {});
        useDiscord(data.discord_url);
        words();
        if (mode === 'gallery') {
          drawRefs();
          drawGallery();
        }
      });
  }

  function languages() {
    const box = $('lang-switch');
    const mark = () => {
      for (const button of box.children) button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
    };
    for (const button of box.children) {
      button.addEventListener('click', () => {
        EFW_I18N.setLang(button.dataset.lang);
        EFW_I18N.apply();
        mark();
        words();
        if (mode === 'gallery') {
          drawRefs();
          drawGallery();
        } else if ($('fa-status').dataset.status) {
          $('fa-status').textContent = S(`status.${$('fa-status').dataset.status}`);
        }
      });
    }
    mark();
  }

  document.querySelector(`.fa-view[data-view=${mode}]`).hidden = false;
  if (mode === 'edit') startEdit();
  else startShare();
  EFW_I18N.apply();
  words();
  languages();
  load();
})();
