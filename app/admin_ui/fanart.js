/* User-facing name: Mascot (2026-12-13); the code keeps "fanart" (static/mascot.js is the event page's mascot).

   The team's mascot panel (clean round 2026-12-13): reference sheets and
   the check of shared pieces, on top of /admin/api/fanart (app/fanart.py).

   Its own file, so the admin page can take it in wherever it likes:

     <section id="tab-fanart" hidden><div id="fanart-admin"></div></section>
     <script src="/admin/fanart.js"></script>
     ... when the tab opens: FW_FANART_ADMIN.mount(document.getElementById('fanart-admin'))

   mount() draws everything into the element and loads the data; calling it
   again on the same element loads it again. Needs an admin session (the
   admin page's login); every write sends X-FW-Request: 1 (app/auth.py).

   Reference sheets: add (a picture and a caption), change a caption, move
   up or down, remove. Pieces: Waiting / Shown / Hidden, each with approve,
   hide, delete, and a new token for an artist who lost theirs (asked on
   Discord): shown here once, to pass on privately.

   English only, like the rest of the admin. Styles are injected once, all
   under .fx and built on theme.css tokens. ES2018. */
window.FW_FANART_ADMIN = (function () {
  'use strict';

  const STYLE = `
.fx { display: grid; gap: 1.4rem; }
.fx-card { padding: 1.2rem 1.3rem; border-radius: var(--radius); background: var(--card); }
.fx-card h2 { margin: 0 0 0.3rem; font-size: 1.2rem; color: var(--text-strong); }
.fx-lead { margin: 0 0 1rem; color: var(--muted); font-size: 0.92rem; }
.fx-add { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; margin-bottom: 1rem; }
.fx-add input[type=text] { flex: 1 1 16rem; }
.fx input[type=text] { padding: 0.45rem 0.6rem; border: 1px solid var(--line); border-radius: var(--radius-small); background: var(--surface-2); color: var(--text-strong); font: inherit; }
.fx-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.6rem; }
.fx-row { display: grid; grid-template-columns: 7rem minmax(0, 1fr) auto; gap: 0.9rem; align-items: center; padding: 0.6rem; border-radius: var(--radius-small); background: var(--surface-2); }
.fx-row img { width: 7rem; height: 5rem; object-fit: contain; border-radius: 6px; background: var(--surface-1); display: block; }
.fx-row .fx-what { display: grid; gap: 0.25rem; min-width: 0; }
.fx-row .fx-what strong { color: var(--text-strong); overflow-wrap: anywhere; }
.fx-row .fx-small { color: var(--muted); font-size: 0.84rem; overflow-wrap: anywhere; white-space: pre-line; }
.fx-row .fx-links a { margin-right: 0.6rem; font-size: 0.84rem; }
.fx-buttons { display: flex; flex-wrap: wrap; gap: 0.4rem; justify-content: flex-end; }
.fx-tabs { display: flex; gap: 0.4rem; margin: 0 0 1rem; flex-wrap: wrap; }
.fx-tabs button { padding: 0.35rem 0.9rem; border: 0; border-radius: 999px; background: var(--surface-2); color: var(--text); font: inherit; font-weight: 700; cursor: pointer; }
.fx-tabs button.is-on { background: var(--accent); color: var(--accent-ink); }
.fx-token { display: block; margin-top: 0.3rem; padding: 0.4rem 0.6rem; border-radius: 6px; background: var(--surface-1); font: 700 0.95rem var(--font-mono); user-select: all; }
.fx-message { margin: 0 0 0.8rem; padding: 0.5rem 0.8rem; border-radius: var(--radius-small); font-size: 0.9rem; color: var(--text-strong); }
.fx-message.is-error { background: color-mix(in srgb, #e5484d 18%, transparent); }
.fx-message.is-ok { background: color-mix(in srgb, #3fae6a 18%, transparent); }
.fx-empty { color: var(--muted); margin: 0; }
@media (max-width: 640px) { .fx-row { grid-template-columns: 5rem minmax(0, 1fr); } .fx-row img { width: 5rem; height: 4rem; } .fx-buttons { grid-column: 1 / -1; justify-content: flex-start; } }
`;

  const TABS = [
    ['pending', 'Waiting'],
    ['approved', 'Shown'],
    ['hidden', 'Hidden'],
  ];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function button(text, run, primary) {
    const b = el('button', `press is-small${primary ? ' is-primary' : ''}`, text);
    b.type = 'button';
    b.addEventListener('click', run);
    return b;
  }

  /** An action that asks twice: the first click arms it for four seconds. */
  function twice(text, sure, run) {
    let armed = null;
    const b = button(text, () => {
      if (!armed) {
        b.textContent = sure;
        armed = setTimeout(() => { armed = null; b.textContent = text; }, 4000);
        return;
      }
      clearTimeout(armed);
      armed = null;
      b.textContent = text;
      run();
    });
    return b;
  }

  function style() {
    if (document.getElementById('fx-style')) return;
    const node = el('style');
    node.id = 'fx-style';
    node.textContent = STYLE;
    document.head.append(node);
  }

  /** The admin API: JSON in and out, the admin page's own header on writes. */
  async function api(path, options) {
    const opts = options || {};
    const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'X-FW-Request': '1' } };
    if (opts.raw !== undefined) {
      init.headers['Content-Type'] = 'application/octet-stream';
      init.body = opts.raw;
    } else if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    const response = await fetch(`/admin/api/fanart${path}`, init);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.detail;
      const text = typeof detail === 'string' ? detail : (detail && detail.message) || `The server answered ${response.status}`;
      throw new Error(response.status === 401 ? 'Log in to the admin first.' : text);
    }
    return data;
  }

  const when = (seconds) => (seconds ? new Date(seconds * 1000).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '');

  function mount(host) {
    style();
    host.innerHTML = '';
    const root = el('div', 'fx');
    host.append(root);
    let data = { refs: [], pieces: [], counts: {} };
    let tab = 'pending';

    // ---------- reference sheets
    const refsCard = el('section', 'fx-card');
    refsCard.append(el('h2', null, 'Mascot reference sheets'));
    refsCard.append(el('p', 'fx-lead', 'The top of /mascot. The first one shows big; with more, visitors switch between them.'));
    const refsMessage = el('p', 'fx-message');
    refsMessage.hidden = true;
    const add = el('div', 'fx-add');
    const file = el('input');
    file.type = 'file';
    file.accept = 'image/png,image/jpeg,image/webp,image/gif';
    const caption = el('input');
    caption.type = 'text';
    caption.placeholder = 'Caption (optional)';
    caption.maxLength = 200;
    add.append(file, caption, button('Add sheet', () => upload(), true));
    const refList = el('ul', 'fx-list');
    refsCard.append(refsMessage, add, refList);

    // ---------- pieces
    const piecesCard = el('section', 'fx-card');
    piecesCard.append(el('h2', null, 'Fanart of the mascot'));
    piecesCard.append(el('p', 'fx-lead', 'New pieces wait here; only shown ones are on /mascot. A shown piece the artist changes comes back to Waiting.'));
    const piecesMessage = el('p', 'fx-message');
    piecesMessage.hidden = true;
    const tabs = el('div', 'fx-tabs');
    tabs.setAttribute('role', 'tablist');
    const pieceList = el('ul', 'fx-list');
    piecesCard.append(piecesMessage, tabs, pieceList);
    root.append(refsCard, piecesCard);

    function say(node, text, kind) {
      node.hidden = !text;
      node.textContent = text || '';
      node.className = `fx-message${kind ? ` is-${kind}` : ''}`;
    }

    async function load() {
      try {
        data = await api('');
        draw();
      } catch (error) {
        say(piecesMessage, error.message, 'error');
      }
    }

    async function act(node, run, done) {
      try {
        await run();
        say(node, done || '', 'ok');
        await load();
      } catch (error) {
        say(node, error.message, 'error');
      }
    }

    async function upload() {
      const picked = file.files && file.files[0];
      if (!picked) {
        say(refsMessage, 'Pick a picture first.', 'error');
        return;
      }
      const query = caption.value.trim() ? `?caption=${encodeURIComponent(caption.value.trim())}` : '';
      await act(refsMessage, () => api(`/refs${query}`, { method: 'POST', raw: picked }), 'Added.');
      file.value = '';
      caption.value = '';
    }

    function move(index, step) {
      const ids = data.refs.map((r) => r.id);
      const [one] = ids.splice(index, 1);
      ids.splice(index + step, 0, one);
      act(refsMessage, () => api('/refs', { method: 'PUT', body: { order: ids } }));
    }

    function drawRefs() {
      refList.innerHTML = '';
      if (!data.refs.length) refList.append(el('li', 'fx-empty', 'None yet: /mascot says the sheet is on its way.'));
      data.refs.forEach((ref, index) => {
        const row = el('li', 'fx-row');
        const link = el('a');
        link.href = ref.url;
        link.target = '_blank';
        link.rel = 'noopener';
        const img = el('img');
        img.src = ref.url;
        img.alt = '';
        link.append(img);
        const what = el('div', 'fx-what');
        const text = el('input');
        text.type = 'text';
        text.value = ref.caption || '';
        text.placeholder = 'Caption (optional)';
        text.maxLength = 200;
        text.addEventListener('change', () => act(refsMessage, () => api(`/refs/${ref.id}`, { method: 'PUT', body: { caption: text.value } }), 'Caption saved.'));
        what.append(text, el('span', 'fx-small', `${ref.width} x ${ref.height} px`));
        const buttons = el('div', 'fx-buttons');
        if (index > 0) buttons.append(button('Up', () => move(index, -1)));
        if (index < data.refs.length - 1) buttons.append(button('Down', () => move(index, 1)));
        buttons.append(twice('Remove', 'Sure? Click again', () => act(refsMessage, () => api(`/refs/${ref.id}`, { method: 'DELETE' }), 'Removed.')));
        row.append(link, what, buttons);
        refList.append(row);
      });
    }

    function drawTabs() {
      tabs.innerHTML = '';
      for (const [key, label] of TABS) {
        const b = el('button', key === tab ? 'is-on' : '', `${label} (${(data.counts || {})[key] || 0})`);
        b.type = 'button';
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', key === tab ? 'true' : 'false');
        b.addEventListener('click', () => {
          tab = key;
          drawPieces();
        });
        tabs.append(b);
      }
    }

    function pieceRow(piece) {
      const row = el('li', 'fx-row');
      const link = el('a');
      link.href = piece.url;
      link.target = '_blank';
      link.rel = 'noopener';
      const img = el('img');
      img.src = piece.url;
      img.alt = '';
      img.loading = 'lazy';
      link.append(img);
      const what = el('div', 'fx-what');
      what.append(el('strong', null, piece.artist));
      if (piece.links.length) {
        const links = el('span', 'fx-links');
        for (const one of piece.links) {
          const a = el('a', null, one.domain);
          a.href = one.url;
          a.target = '_blank';
          a.rel = 'nofollow noopener noreferrer ugc';
          a.title = one.url;
          links.append(a);
        }
        what.append(links);
      }
      if (piece.note) what.append(el('span', 'fx-small', piece.note));
      const changed = piece.updated - piece.created > 5 ? `, changed ${when(piece.updated)}` : '';
      what.append(el('span', 'fx-small', `Shared ${when(piece.created)}${changed}. ${piece.width} x ${piece.height} px`));
      const buttons = el('div', 'fx-buttons');
      if (piece.status !== 'approved') buttons.append(button('Approve', () => act(piecesMessage, () => api(`/pieces/${piece.id}/approve`, { method: 'POST' }), `${piece.artist}: shown.`), true));
      if (piece.status !== 'hidden') buttons.append(button('Hide', () => act(piecesMessage, () => api(`/pieces/${piece.id}/hide`, { method: 'POST' }), `${piece.artist}: hidden.`)));
      buttons.append(twice('New token', 'Old one stops. Sure?', async () => {
        try {
          const answer = await api(`/pieces/${piece.id}/token`, { method: 'POST' });
          const shown = el('code', 'fx-token', answer.token);
          what.append(el('span', 'fx-small', 'New token, shown once. Send it to the artist privately:'), shown);
        } catch (error) {
          say(piecesMessage, error.message, 'error');
        }
      }));
      buttons.append(twice('Delete', 'Gone for good?', () => act(piecesMessage, () => api(`/pieces/${piece.id}`, { method: 'DELETE' }), `${piece.artist}: deleted.`)));
      row.append(link, what, buttons);
      return row;
    }

    function drawPieces() {
      drawTabs();
      pieceList.innerHTML = '';
      const shown = data.pieces.filter((p) => p.status === tab);
      // The queue oldest first, so the longest waiting is on top.
      if (tab === 'pending') shown.reverse();
      if (!shown.length) pieceList.append(el('li', 'fx-empty', 'Nothing here.'));
      for (const piece of shown) pieceList.append(pieceRow(piece));
    }

    function draw() {
      drawRefs();
      drawPieces();
    }

    load();
    return { refresh: load };
  }

  return { mount };
})();
