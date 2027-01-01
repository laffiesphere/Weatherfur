/* The info kiosk's arrangement (docs/specs/2026-12-31-kiosk-arrangement.md).

   The real board (/display) stands in a frame, scaled down. Over each of its
   tiles lies a cover to drag, with a switch for the tile's other form and a
   button to take it off. Blocks not on the board wait below it. The frame
   draws the change at once (display.js FW_BOARD); admin-events.js saves it
   with the event. ES2018. */
(function (A) {
  'use strict';

  const { $, el } = A;
  const { TILES, PRESETS, parse, format } = window.FW_KIOSK;

  const NAMES = { score: 'Fursuiting index', now: 'Right now', warnings: 'Warnings', hours: 'Next hours', days: 'Day by day' };
  /* Block -> its tile's other form, and what the switch to it says. */
  const OTHER = {
    now: ['facts', 'More values'], facts: ['now', 'Larger'],
    hours: ['chart', '24 h chart'], chart: ['hours', '8 hours'],
    parts: ['days', 'With scores'], days: ['parts', 'By time of day'],
  };
  /* The form a block comes back in. */
  const FIRST = { score: 'score', now: 'now', warnings: 'warnings', hours: 'hours', days: 'parts' };
  const SIZES = { landscape: [1920, 1080], portrait: [1080, 1920] };

  const stage = $('kiosk-stage');
  const kb = { turn: 'landscape', layout: {}, changed: () => {}, frame: null, slug: '', scale: 1, wait: 0 };

  const columns = () => parse(kb.layout[kb.turn], kb.turn);
  const board = () => kb.frame && kb.frame.contentWindow;

  function put(next, focus) {
    kb.layout[kb.turn] = format(next) || PRESETS.detailed[kb.turn];
    draw(focus);
    kb.changed();
  }

  /* ---------- the frame ---------- */

  /** Load the board, but only once somebody looks at this part of the form. */
  function load(address) {
    clearInterval(kb.wait);
    stage.replaceChildren();
    const [width, height] = SIZES[kb.turn];
    // A standing board is shown smaller: all of it has to be in sight.
    kb.scale = Math.min(stage.parentNode.clientWidth / width, 640 / height);
    stage.style.width = `${width * kb.scale}px`;
    stage.style.height = `${height * kb.scale}px`;
    const frame = el('iframe', 'kiosk-frame');
    frame.title = 'Preview of the info kiosk';
    frame.tabIndex = -1;
    frame.style.cssText = `width:${width}px;height:${height}px;transform:scale(${kb.scale})`;
    frame.src = address;
    kb.frame = frame;
    stage.append(frame, el('div', 'kiosk-covers'));
    kb.wait = setInterval(() => {
      const page = board();
      if (!page || !page.FW_BOARD || !page.FW_BOARD.ready()) return;
      clearInterval(kb.wait);
      // Months before a con there is no weather to arrange: use the venue's.
      if (address !== '/display' && page.document.body.classList.contains('no-forecast')) {
        $('kiosk-example').hidden = false;
        load('/display');
        return;
      }
      // The tiles move when the fonts and pictures arrive.
      const watch = new ResizeObserver(() => cover());
      for (const id of Object.values(page.FW_BOARD.tiles)) watch.observe(page.document.getElementById(id));
      draw();
    }, 200);
  }

  const start = () => {
    $('kiosk-example').hidden = true;
    load(kb.slug ? `/e/${encodeURIComponent(kb.slug)}/display` : '/display');
  };

  const seen = new IntersectionObserver((entries) => {
    if (kb.frame || !entries.some((entry) => entry.isIntersecting)) return;
    start();
  });
  seen.observe($('sec-kiosk'));

  /* ---------- the covers ---------- */

  function tileOf(block) {
    const page = board();
    return page.document.getElementById(page.FW_BOARD.tiles[TILES[block]]);
  }

  function draw(focus) {
    const now = format(columns());
    for (const button of document.querySelectorAll('[data-kiosk-preset]')) {
      const on = PRESETS[button.dataset.kioskPreset][kb.turn] === now;
      button.classList.toggle('active', on);
      button.setAttribute('aria-pressed', String(on));
    }
    for (const button of document.querySelectorAll('[data-kiosk-turn]')) {
      const on = button.dataset.kioskTurn === kb.turn;
      button.classList.toggle('active', on);
      button.setAttribute('aria-pressed', String(on));
    }
    $('kiosk-no-warnings').hidden = now.split(/[,|]/).includes('warnings');
    const page = board();
    if (!page || !page.FW_BOARD || !page.FW_BOARD.ready()) return;
    page.FW_BOARD.edit(now);
    cover(focus);
  }

  function cover(focus) {
    const host = stage.querySelector('.kiosk-covers');
    if (!host || kb.dragging) return;
    const held = focus || (host.contains(document.activeElement) && document.activeElement.closest('.kiosk-cover').dataset.block);
    const spare = Object.keys(FIRST).filter((tile) => ![].concat(...columns()).some((block) => TILES[block] === tile)).map((tile) => [FIRST[tile], false]);
    host.replaceChildren();
    for (const block of [].concat(...columns())) {
      const at = tileOf(block).getBoundingClientRect();
      if (!at.height) {
        if (block !== 'warnings') spare.push([block, true]);
        continue;
      }
      host.append(coverOf(block, at));
    }
    const tray = $('kiosk-spare');
    tray.replaceChildren(...spare.map(([block, full]) => spareOf(block, full)));
    $('kiosk-spare-row').hidden = !spare.length;
    const again = held && host.querySelector(`[data-block="${held}"]`);
    if (again) again.focus({ preventScroll: true });
  }

  function coverOf(block, at) {
    const name = NAMES[TILES[block]];
    const box = el('div', 'kiosk-cover');
    box.dataset.block = block;
    box.tabIndex = 0;
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', `${name}. Arrow keys move it.`);
    for (const [side, value] of [['left', at.left], ['top', at.top], ['width', at.width], ['height', at.height]]) box.style[side] = `${value * kb.scale}px`;
    const tools = el('span', 'kiosk-tools');
    if (OTHER[block]) tools.append(tool(OTHER[block][1], `${name}: ${OTHER[block][1]}`, () => swap(block, OTHER[block][0])));
    // The last block stays: an empty board helps nobody.
    if (parse(format(without(block)), kb.turn)) tools.append(tool('×', `Take ${name} off the board`, () => put(without(block))));
    box.append(tools);
    box.addEventListener('pointerdown', (event) => {
      if (event.button === 0 && !event.target.closest('button')) drag(event, box, block);
    });
    box.addEventListener('keydown', (event) => {
      if (event.target === box && nudge(block, event.key)) event.preventDefault();
    });
    return box;
  }

  function tool(text, label, act) {
    const button = el('button', 'kiosk-tool', text);
    button.type = 'button';
    button.setAttribute('aria-label', label);
    button.addEventListener('click', act);
    return button;
  }

  /** A block below the board: a click adds it, or, with no room where it
      stands, moves it to the other column. */
  function spareOf(block, full) {
    const button = el('button', 'press is-small', `+ ${NAMES[TILES[block]]}${full ? ' (no room there)' : ''}`);
    button.type = 'button';
    button.addEventListener('click', () => {
      const next = without(block);
      if (kb.turn === 'landscape' && next.length < 2 && block !== 'warnings') next.push([block]);
      else {
        const was = columns().findIndex((column) => column.includes(block));
        const to = next.length < 2 ? 0 : full ? 1 - was : next[0].length <= next[1].length ? 0 : 1;
        next[to].push(block);
      }
      put(next, block);
    });
    return button;
  }

  /* ---------- moving a block ---------- */

  const without = (block) => columns().map((column) => column.filter((other) => other !== block)).filter((column) => column.length);
  const swap = (block, other) => put(columns().map((column) => column.map((name) => (name === block ? other : name))), other);

  function nudge(block, key) {
    const next = columns();
    const c = next.findIndex((column) => column.includes(block));
    const i = next[c].indexOf(block);
    const side = { ArrowLeft: -1, ArrowRight: 1 }[key];
    const step = { ArrowUp: -1, ArrowDown: 1 }[key];
    if (step) {
      if (!next[c][i + step]) return true;
      next[c].splice(i, 1);
      next[c].splice(i + step, 0, block);
    } else if (side && kb.turn === 'landscape') {
      next[c].splice(i, 1);
      if (next[c + side]) next[c + side].splice(i, 0, block);
      else if (next.length < 2 && next[c].length) next.splice(side < 0 ? 0 : 1, 0, [block]);
      else return true;
    } else return false;
    put(next, block);
    return true;
  }

  /** Where a block dropped at x, y (in the stage) goes: the columns without
      it, the column, the place in it, and the line that shows it. */
  function target(block, x, y) {
    const next = without(block);
    const box = (name) => stage.querySelector(`.kiosk-cover[data-block="${name}"]`);
    const width = stage.clientWidth;
    if (kb.turn === 'landscape' && next.length < 2 && (x < width * 0.25 || x > width * 0.75)) {
      const c = x < width * 0.5 ? 0 : 1;
      next.splice(c, 0, []);
      return { next, c, i: 0, line: { left: c ? width - 6 : 2, top: box(block).offsetParent.clientHeight * 0.2, width: 4, height: stage.clientHeight * 0.65 } };
    }
    const c = next.length > 1 && x > columnEdge(next, box, width) ? 1 : 0;
    const boxes = next[c].map(box).filter(Boolean);
    let i = boxes.findIndex((other) => y < other.offsetTop + other.offsetHeight / 2);
    if (i < 0) i = boxes.length;
    const beside = boxes[Math.min(i, boxes.length - 1)] || box(block);
    const top = i < boxes.length ? beside.offsetTop - 5 : beside.offsetTop + beside.offsetHeight + 1;
    return { next, c, i, line: { left: beside.offsetLeft, top, width: beside.offsetWidth, height: 4 } };
  }

  function columnEdge(next, box, width) {
    const right = next[1].map(box).find(Boolean);
    return right ? right.offsetLeft : width / 2;
  }

  function drag(event, box, block) {
    event.preventDefault();
    box.focus({ preventScroll: true });
    const from = [event.clientX, event.clientY];
    const line = el('div', 'kiosk-line');
    let to = null;
    kb.dragging = true;
    box.setPointerCapture(event.pointerId);
    const move = (e) => {
      const by = [e.clientX - from[0], e.clientY - from[1]];
      if (!to && Math.hypot(by[0], by[1]) < 5) return;
      box.classList.add('is-dragged');
      box.style.transform = `translate(${by[0]}px, ${by[1]}px)`;
      const at = stage.getBoundingClientRect();
      to = target(block, e.clientX - at.left, e.clientY - at.top);
      for (const side of Object.keys(to.line)) line.style[side] = `${to.line[side]}px`;
      if (!line.isConnected) box.parentNode.append(line);
    };
    const end = (e) => {
      box.removeEventListener('pointermove', move);
      box.removeEventListener('pointerup', end);
      box.removeEventListener('pointercancel', end);
      kb.dragging = false;
      if (!to || e.type === 'pointercancel') return cover(block);
      to.next[to.c].splice(to.i, 0, block);
      put(to.next, block);
    };
    box.addEventListener('pointermove', move);
    box.addEventListener('pointerup', end);
    box.addEventListener('pointercancel', end);
  }

  /* ---------- the choices above it ---------- */

  for (const button of document.querySelectorAll('[data-kiosk-turn]')) {
    button.addEventListener('click', () => {
      kb.turn = button.dataset.kioskTurn;
      draw();
      start();
    });
  }
  for (const button of document.querySelectorAll('[data-kiosk-preset]')) {
    button.addEventListener('click', () => put(parse(PRESETS[button.dataset.kioskPreset][kb.turn], kb.turn)));
  }

  A.kiosk = {
    /** An event's saved kiosk; changed() is called after each change. */
    open(kiosk, slug, changed) {
      const preset = PRESETS[kiosk.view] || PRESETS.detailed;
      for (const turn of Object.keys(SIZES)) kb.layout[turn] = format(parse(kiosk[turn], turn) || parse(preset[turn], turn));
      Object.assign(kb, { slug, changed, frame: null, turn: 'landscape' });
      stage.replaceChildren();
      draw();
      // Tell again whether the part is in sight: it may be already.
      seen.unobserve($('sec-kiosk'));
      seen.observe($('sec-kiosk'));
    },
    /** The editor is left: the board in the frame stops loading weather. */
    close() {
      clearInterval(kb.wait);
      stage.replaceChildren();
    },
    /** What to save: nothing for the usual board, a name for the simple one. */
    values() {
      const same = (name) => Object.keys(SIZES).every((turn) => kb.layout[turn] === PRESETS[name][turn]);
      if (same('detailed')) return {};
      return same('simple') ? { view: 'simple' } : Object.assign({}, kb.layout);
    },
  };
})(window.FW_ADMIN);
