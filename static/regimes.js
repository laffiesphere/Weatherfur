/* The big picture, drawn (2026-12-04): the four weather regimes over the North
   Atlantic and Europe as small maps, and a small weather model to watch two of
   them in motion. Used by the crystal ball (longrange.js).

   The maps are real: static/regimes.json holds what the pressure, the
   temperature and the rain were like on the days of each regime in 1991-2020
   (tools/build_regimes.py). So each card can also say what the regime means at
   the event's own place.

   The model (tools/qg/qg.rs, static/qg.wasm) is a two-layer quasi-geostrophic
   one, about the simplest that grows lows and highs of its own. It is no
   forecast of anything; it shows how a blocking high holds the westerlies up
   and how they win in the end.

   FW_REGIMES.maps(host, regimes, event)   the four cards, the likeliest first
   FW_REGIMES.motion(host)                 the model, once it is started

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_REGIMES = (function () {
  'use strict';

  const L = (key, vars) => FW_LONGRANGE.L(key, vars);
  const NAMES = ['nao_plus', 'nao_minus', 'blocking', 'atlantic_ridge'];
  const RAD = Math.PI / 180;

  function el(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content != null) node.textContent = content;
    return node;
  }

  /* ---------- files, each once ---------- */

  const files = {};
  function json(path) {
    if (!files[path]) {
      files[path] = fetch(path).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${path} ${r.status}`))));
      files[path].catch(() => { delete files[path]; });
    }
    return files[path];
  }

  /** The coasts (Natural Earth, 1:110m), as rings of [lon, lat, lon, lat...]. */
  function coasts() {
    return json('/vendor/basemap/l0.json').then((data) => (data.layers.land || []).map((enc) => {
      const out = new Float32Array(enc.length);
      let x = 0;
      let y = 0;
      for (let k = 0; k < enc.length; k += 2) {
        x += enc[k];
        y += enc[k + 1];
        out[k] = x / 1000;
        out[k + 1] = y / 1000;
      }
      return out;
    }));
  }

  /* ---------- drawing ---------- */

  /** A canvas as sharp as the screen, redrawn when its size or the theme changes. */
  function stage(canvas, draw) {
    const run = () => {
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (!width || !height) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      const ctx = canvas.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      draw(ctx, width, height);
    };
    if (window.ResizeObserver) new ResizeObserver(run).observe(canvas);
    else window.addEventListener('resize', run);
    new MutationObserver(run).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    run();
    return run;
  }

  function colours() {
    // Through an element, so a colour worked out in CSS (an event's own
    // colours) arrives as one a canvas understands.
    const probe = document.body.appendChild(el('i'));
    const get = (name, fallback) => {
      probe.style.color = fallback;
      probe.style.color = `var(${name}, ${fallback})`;
      return getComputedStyle(probe).color || fallback;
    };
    try {
      return read(get);
    } finally {
      probe.remove();
    }
  }

  function read(get) {
    return {
      land: get('--map-land', '#2a2e36'),
      sea: get('--map-bg', '#0d1117'),
      ink: get('--text-strong', '#fff'),
      muted: get('--muted', '#999'),
      card: get('--card-solid', '#14171f'),
    };
  }

  function drawLand(ctx, rings, x, y, c, width, height) {
    ctx.fillStyle = c.sea;
    ctx.fillRect(0, 0, width, height);
    ctx.beginPath();
    for (const ring of rings) {
      ctx.moveTo(x(ring[0]), y(ring[1]));
      for (let k = 2; k < ring.length; k += 2) ctx.lineTo(x(ring[k]), y(ring[k + 1]));
      ctx.closePath();
    }
    ctx.fillStyle = c.land;
    ctx.fill('evenodd');
  }

  function strokeLand(ctx, rings, x, y, c) {
    ctx.beginPath();
    for (const ring of rings) {
      ctx.moveTo(x(ring[0]), y(ring[1]));
      for (let k = 2; k < ring.length; k += 2) ctx.lineTo(x(ring[k]), y(ring[k + 1]));
    }
    ctx.strokeStyle = c.ink;
    ctx.globalAlpha = 0.6;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.globalAlpha = 1;
  }

  /** Isobars of a field on a regular grid; at(i, j) gives its place. */
  function isobars(ctx, values, nx, ny, at, level, wrap) {
    ctx.beginPath();
    for (let j = 0; j < ny - 1; j++) {
      for (let i = 0; i < nx - 1 + (wrap ? 1 : 0); i++) {
        const i1 = (i + 1) % nx;
        const a = values[j * nx + i];
        const b = values[j * nx + i1];
        const c = values[(j + 1) * nx + i1];
        const d = values[(j + 1) * nx + i];
        const p = [];
        if ((a < level) !== (b < level)) p.push(at(i + (level - a) / (b - a), j));
        if ((b < level) !== (c < level)) p.push(at(i + 1, j + (level - b) / (c - b)));
        if ((d < level) !== (c < level)) p.push(at(i + (level - d) / (c - d), j + 1));
        if ((a < level) !== (d < level)) p.push(at(i, j + (level - a) / (d - a)));
        for (let k = 0; k + 1 < p.length; k += 2) {
          ctx.moveTo(p[k][0], p[k][1]);
          ctx.lineTo(p[k + 1][0], p[k + 1][1]);
        }
      }
    }
    ctx.stroke();
  }

  /** Colder blue, warmer red, as a smooth layer over the land. */
  function shade(ctx, values, nx, ny, full, box, flip) {
    const small = document.createElement('canvas');
    small.width = nx;
    small.height = ny;
    const sctx = small.getContext('2d');
    const image = sctx.createImageData(nx, ny);
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const v = values[j * nx + i];
        const o = ((flip ? ny - 1 - j : j) * nx + i) * 4;
        const warm = v > 0;
        image.data[o] = warm ? 232 : 59;
        image.data[o + 1] = warm ? 72 : 130;
        image.data[o + 2] = warm ? 60 : 246;
        image.data[o + 3] = Math.min(1, Math.abs(v) / full) * 185;
      }
    }
    sctx.putImageData(image, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(small, box[0], box[1], box[2], box[3]);
  }

  function letter(ctx, text, x, y, colour, c, size) {
    ctx.font = `800 ${size}px system-ui, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 4;
    ctx.strokeStyle = c.card;
    ctx.strokeText(text, x, y);
    ctx.fillStyle = colour;
    ctx.fillText(text, x, y);
  }

  const HIGH = '#4f8ff7';
  const LOW = '#ef5350';

  /* ---------- the four regimes ---------- */

  /* What the small maps show: from Newfoundland to the Urals' foot, true to
     scale at 50 N. */
  const VIEW = { west: -62, east: 42, south: 33, north: 71 };
  const SHAPE = ((VIEW.east - VIEW.west) * Math.cos(50 * RAD)) / (VIEW.north - VIEW.south);

  const seasonOf = (event) => {
    const month = Number(String((event && event.start) || '').slice(5, 7)) || new Date().getMonth() + 1;
    return month >= 5 && month <= 9 ? 'warm' : 'cold';
  };

  /** A finer grid through the same points (Catmull-Rom), so the isobars bend. */
  function finer(values, nx, ny, times) {
    const cubic = (a, b, c, d, t) => b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
    const mx = (nx - 1) * times + 1;
    const my = (ny - 1) * times + 1;
    const rows = new Float32Array(mx * ny);
    const clamp = (v, most) => Math.max(0, Math.min(most, v));
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < mx; i++) {
        const at = Math.min(nx - 2, Math.floor(i / times));
        const v = (k) => values[j * nx + clamp(at + k, nx - 1)];
        rows[j * mx + i] = cubic(v(-1), v(0), v(1), v(2), i / times - at);
      }
    }
    const out = new Float32Array(mx * my);
    for (let j = 0; j < my; j++) {
      const at = Math.min(ny - 2, Math.floor(j / times));
      const t = j / times - at;
      for (let i = 0; i < mx; i++) {
        const v = (k) => rows[clamp(at + k, ny - 1) * mx + i];
        out[j * mx + i] = cubic(v(-1), v(0), v(1), v(2), t);
      }
    }
    return { values: out, nx: mx, ny: my };
  }

  /** The wind that goes with the isobars, as a few long arrows where it is
      strongest: what a reader who never saw an isobar can follow. */
  function arrows(ctx, grid, data, x, y, c) {
    const stepLat = (data.lat[1] - data.lat[0]) / (grid.ny - 1);
    const stepLon = (data.lon[1] - data.lon[0]) / (grid.nx - 1);
    const at = (lon, lat) => {
      const i = (lon - data.lon[0]) / stepLon;
      const j = (lat - data.lat[0]) / stepLat;
      if (i < 1 || j < 1 || i > grid.nx - 2 || j > grid.ny - 2) return null;
      return grid.values[Math.round(j) * grid.nx + Math.round(i)];
    };
    const wind = (lon, lat) => {
      // Greenland's ice sheet: pressure brought down to the sea from 3 km up is no wind.
      if (lat > 59 && lon < -20 && lon > -62) return null;
      const e = at(lon + 2, lat);
      const w = at(lon - 2, lat);
      const n = at(lon, lat + 2);
      const s = at(lon, lat - 2);
      if (e === null || w === null || n === null || s === null) return null;
      // Geostrophic: along the isobars, the high on the right.
      const k = 1 / Math.sin(lat * RAD);
      return [-(n - s) * k, ((e - w) / Math.cos(lat * RAD)) * k];
    };
    const seeds = [];
    for (let lat = VIEW.south + 4; lat < VIEW.north - 2; lat += 3) {
      for (let lon = VIEW.west + 6; lon < VIEW.east - 4; lon += 4) {
        const v = wind(lon, lat);
        if (v) seeds.push({ lon, lat, speed: Math.hypot(v[0], v[1]) });
      }
    }
    seeds.sort((a, b) => b.speed - a.speed);
    const taken = [];
    let drawn = 0;
    const enough = Math.max(2.6, (seeds.length ? seeds[0].speed : 0) * 0.4);
    for (const seed of seeds) {
      if (drawn >= 7 || seed.speed < enough) break;
      const path = [];
      for (const dir of [-1, 1]) {
        let lon = seed.lon;
        let lat = seed.lat;
        for (let k = 0; k < 22; k++) {
          const v = wind(lon, lat);
          if (!v) break;
          const speed = Math.hypot(v[0], v[1]) || 1;
          lon += (dir * 0.45 * v[0]) / speed / Math.cos(lat * RAD);
          lat += (dir * 0.45 * v[1]) / speed;
          if (dir < 0) path.unshift([lon, lat]);
          else path.push([lon, lat]);
        }
      }
      const points = path.map(([lon, lat]) => [x(lon), y(lat)]);
      if (points.length < 12) continue;
      // Curling up on itself is a weak swirl, not a wind worth an arrow.
      let turned = 0;
      for (let k = 2; k < points.length; k++) {
        const a = Math.atan2(points[k - 1][1] - points[k - 2][1], points[k - 1][0] - points[k - 2][0]);
        const b = Math.atan2(points[k][1] - points[k - 1][1], points[k][0] - points[k - 1][0]);
        turned += Math.abs(Math.atan2(Math.sin(b - a), Math.cos(b - a)));
      }
      if (turned > 2.4) continue;
      if (points.some((p) => taken.some((q) => Math.hypot(p[0] - q[0], p[1] - q[1]) < 19))) continue;
      taken.push(...points);
      drawn += 1;
      const size = 1.6 + Math.min(1, (seed.speed - 2.6) / 8) * 2.2;
      const last = points[points.length - 1];
      const back = points[points.length - 5];
      const angle = Math.atan2(last[1] - back[1], last[0] - back[0]);
      for (const [colour, extra] of [[c.card, 2.4], [c.ink, 0]]) {
        ctx.beginPath();
        points.forEach((p, k) => (k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
        ctx.strokeStyle = colour;
        ctx.lineWidth = size + extra;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.stroke();
        ctx.beginPath();
        const head = 5 + size * 1.5;
        for (const turn of [-2.5, 2.5]) {
          ctx.moveTo(last[0] + Math.cos(angle) * 2, last[1] + Math.sin(angle) * 2);
          ctx.lineTo(last[0] + Math.cos(angle + turn) * head, last[1] + Math.sin(angle + turn) * head);
        }
        ctx.stroke();
      }
    }
    return taken;
  }

  function drawRegime(ctx, width, height, data, field, rings, event) {
    const c = colours();
    const x = (lon) => ((lon - VIEW.west) / (VIEW.east - VIEW.west)) * width;
    const y = (lat) => ((VIEW.north - lat) / (VIEW.north - VIEW.south)) * height;
    const { nx, ny } = data;
    const lonAt = (i) => data.lon[0] + (i / (nx - 1)) * (data.lon[1] - data.lon[0]);
    const latAt = (j) => data.lat[0] + (j / (ny - 1)) * (data.lat[1] - data.lat[0]);
    drawLand(ctx, rings, x, y, c, width, height);
    // The grid points are the middles of the pixels.
    const halfX = (x(lonAt(1)) - x(lonAt(0))) / 2;
    const halfY = (y(latAt(1)) - y(latAt(0))) / 2;
    shade(ctx, field.t.map((v) => v / 10), nx, ny, 3.5,
      [x(lonAt(0)) - halfX, y(latAt(0)) - halfY, x(lonAt(nx - 1)) - x(lonAt(0)) + 2 * halfX, y(latAt(ny - 1)) - y(latAt(0)) + 2 * halfY]);
    strokeLand(ctx, rings, x, y, c);

    const fine = finer(field.p.map((v) => 1000 + v / 10), nx, ny, 4);
    const at = (i, j) => [x(lonAt(i / 4)), y(latAt(j / 4))];
    ctx.strokeStyle = c.ink;
    for (let level = 976; level <= 1044; level += 4) {
      ctx.globalAlpha = 0.32;
      ctx.lineWidth = level === 1012 ? 1.3 : 0.7;
      isobars(ctx, fine.values, fine.nx, fine.ny, at, level);
    }
    ctx.globalAlpha = 1;
    arrows(ctx, fine, data, x, y, c);

    // The highest high and the lowest low in view.
    let high = null;
    let low = null;
    for (let j = 0; j < fine.ny; j++) {
      for (let i = 0; i < fine.nx; i++) {
        const [px, py] = at(i, j);
        if (px < 16 || py < 16 || px > width - 16 || py > height - 16) continue;
        const v = fine.values[j * fine.nx + i];
        if (!high || v > high.v) high = { v, px, py };
        if (!low || v < low.v) low = { v, px, py };
      }
    }
    if (high) letter(ctx, L('lr.map.high'), high.px, high.py, HIGH, c, 19);
    if (low) letter(ctx, L('lr.map.low'), low.px, low.py, LOW, c, 19);

    const where = event && event.location;
    if (where && typeof where.latitude === 'number') {
      ctx.beginPath();
      ctx.arc(x(where.longitude), y(where.latitude), 4.5, 0, 2 * Math.PI);
      ctx.fillStyle = '#fff';
      ctx.strokeStyle = '#f13ca3';
      ctx.lineWidth = 2.4;
      ctx.fill();
      ctx.stroke();
    }
  }

  /** The field's value at a place, or null outside the maps. */
  function sample(data, values, where) {
    if (!where || typeof where.latitude !== 'number') return null;
    const i = ((where.longitude - data.lon[0]) / (data.lon[1] - data.lon[0])) * (data.nx - 1);
    const j = ((where.latitude - data.lat[0]) / (data.lat[1] - data.lat[0])) * (data.ny - 1);
    if (!(i >= 0 && j >= 0 && i <= data.nx - 1 && j <= data.ny - 1)) return null;
    const i0 = Math.min(data.nx - 2, Math.floor(i));
    const j0 = Math.min(data.ny - 2, Math.floor(j));
    const v = (a, b) => values[(j0 + b) * data.nx + i0 + a];
    const fx = i - i0;
    const fy = j - j0;
    return v(0, 0) * (1 - fx) * (1 - fy) + v(1, 0) * fx * (1 - fy) + v(0, 1) * (1 - fx) * fy + v(1, 1) * fx * fy;
  }

  /** What a regime does to the weather at the event's place, in a few words. */
  function effect(data, field, event) {
    const where = event && event.location;
    const t = sample(data, field.t, where);
    const r = sample(data, field.r, where);
    if (t === null || r === null) return '';
    const degrees = (Math.abs(t) / 10) * (EFW_I18N.getUnit() === 'F' ? 1.8 : 1);
    const warm = Math.abs(t) < 5 ? L('lr.eff.tempSame') : L(t > 0 ? 'lr.eff.warmer' : 'lr.eff.colder', { d: `${degrees.toFixed(1)}°` });
    const rain = r <= -40 ? 'muchDrier' : r <= -15 ? 'drier' : r < 15 ? 'rainSame' : r < 40 ? 'wetter' : 'muchWetter';
    return `${warm}, ${L(`lr.eff.${rain}`)}`;
  }

  function maps(host, regimes, event) {
    host.textContent = '';
    const shares = regimes.shares || {};
    const order = NAMES.slice().sort((a, b) => (shares[b] || 0) - (shares[a] || 0));
    const grid = el('div', 'rg-grid');
    host.append(grid);
    const cards = order.map((name) => {
      const card = el('figure', `rg-card is-${name}${regimes.clear && name === regimes.leading ? ' is-leading' : ''}`);
      const head = el('div', 'rg-head');
      head.append(el('b', null, L(`lr.regime.${name}`)), el('span', 'rg-share', `${Math.round((shares[name] || 0) * 100)}%`));
      const canvas = el('canvas', 'rg-map');
      canvas.style.aspectRatio = String(SHAPE);
      canvas.setAttribute('role', 'img');
      canvas.setAttribute('aria-label', `${L(`lr.regime.${name}`)}: ${L(`lr.rg.${name}`)}`);
      const words = el('figcaption');
      const local = el('p', 'rg-local');
      words.append(el('p', null, L(`lr.rg.${name}`)), local);
      card.append(head, canvas, words);
      grid.append(card);
      return { name, canvas, local };
    });
    const key = el('p', 'rg-key');
    key.append(el('span', null, L('lr.map.colder')), el('i', 'rg-ramp'), el('span', null, L('lr.map.warmer')));
    if (shares.none >= 0.05) key.append(el('span', 'rg-none', L('lr.map.none', { p: Math.round(shares.none * 100) })));
    host.append(key);

    Promise.all([json('/regimes.json'), coasts()]).then(([data, rings]) => {
      const season = data.seasons[seasonOf(event)];
      for (const { name, canvas, local } of cards) {
        const field = season[name];
        stage(canvas, (ctx, width, height) => drawRegime(ctx, width, height, data, field, rings, event));
        const said = effect(data, field, event);
        if (said) {
          const city = (event.location && event.location.city) || event.short_name || event.name || '';
          local.append(el('b', null, `${city}: `), document.createTextNode(said));
        }
      }
    }).catch((error) => {
      console.warn('Weatherfur: no regime maps', error);
      for (const { canvas } of cards) canvas.hidden = true; // the words still say it
    });
  }

  /* ---------- the model in motion ---------- */

  const DOMAIN = { west: -30, east: 82, south: 32, north: 68 };
  const SPEED = 9 * 3600; // model seconds a second
  const DAYS = 12; // then it stands still: the block is gone, or the lows repeat

  function motion(host) {
    host.textContent = '';
    const canvas = el('canvas', 'rg-motion');
    canvas.style.aspectRatio = '2 / 1';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', L('lr.qg.aria'));
    const bar = el('div', 'rg-bar');
    const group = el('span', 'press-group');
    const clock = el('span', 'rg-clock');
    const buttons = {};
    for (const scene of ['block', 'westerly']) {
      const button = el('button', null, L(`lr.qg.${scene}`));
      button.type = 'button';
      button.addEventListener('click', () => start(scene));
      buttons[scene] = button;
      group.append(button);
    }
    bar.append(group, clock);
    host.append(canvas, bar, el('p', 'rg-note', L('lr.qg.note')));

    let sim = null;
    let rings = [];
    let scene = '';
    let last = 0;
    let owed = 0;
    let frame = 0;
    let seen = true;

    function load() {
      if (sim) return Promise.resolve();
      return Promise.all([
        fetch('/qg.wasm').then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`model ${r.status}`)))).then((b) => WebAssembly.instantiate(b)),
        coasts(),
      ]).then(([model, land]) => {
        const x = model.instance.exports;
        sim = { x, s: x.qg_new(Math.floor(Math.random() * 4294967296)), nx: x.qg_nx(), ny: x.qg_ny(), dt: x.qg_dt() };
        rings = land;
      });
    }

    function start(which) {
      load().then(() => {
        scene = which;
        sim.x[`qg_${which}`](sim.s);
        for (const key of Object.keys(buttons)) buttons[key].classList.toggle('active', key === which);
        last = 0;
        owed = 0;
        redraw();
        if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) {
          // One look at what it comes to instead of the motion.
          sim.x.qg_step(sim.s, Math.round((2.5 * 86400) / sim.dt));
          redraw();
          return;
        }
        if (!frame) frame = requestAnimationFrame(tick);
      }).catch((error) => {
        console.warn('Weatherfur: the model did not load', error);
        clock.textContent = L('lr.qg.failed');
      });
    }

    function tick(now) {
      frame = 0;
      if (!sim || !host.isConnected) return;
      if (seen && !document.hidden) {
        if (last) owed += (Math.min(now - last, 100) / 1000) * SPEED;
        const steps = Math.min(8, Math.floor(owed / sim.dt));
        if (steps) {
          sim.x.qg_step(sim.s, steps);
          owed -= steps * sim.dt;
          redraw();
        }
      }
      last = now;
      if (sim.x.qg_time(sim.s) < DAYS * 86400) frame = requestAnimationFrame(tick);
    }

    function paint(ctx, width, height) {
      const c = colours();
      const x = (lon) => ((lon - DOMAIN.west) / (DOMAIN.east - DOMAIN.west)) * width;
      const y = (lat) => ((DOMAIN.north - lat) / (DOMAIN.north - DOMAIN.south)) * height;
      drawLand(ctx, rings, x, y, c, width, height);
      if (!sim || !scene) return;
      const { nx, ny } = sim;
      const size = nx * ny;
      const fields = new Float64Array(sim.x.memory.buffer, sim.x.qg_fields(sim.s), 4 * size);
      const p = fields.subarray(0, size);
      const t = fields.subarray(size, 2 * size);
      // The grid's rows run south to north.
      const cw = width / nx;
      const ch = height / ny;
      // The domain goes round: its first column again at the right edge.
      for (const left of [-cw / 2, width - cw / 2]) shade(ctx, t, nx, ny, 24, [left, 0, width, height], true);
      strokeLand(ctx, rings, x, y, c);
      const at = (i, j) => [i * cw, height - (j + 0.5) * ch];
      ctx.strokeStyle = c.ink;
      for (let level = 960; level <= 1068; level += 4) {
        ctx.globalAlpha = level % 20 === 0 ? 0.8 : 0.38;
        ctx.lineWidth = level % 20 === 0 ? 1.4 : 0.8;
        isobars(ctx, p, nx, ny, at, level, true);
      }
      ctx.globalAlpha = 1;
      const reach = 7;
      for (let j = 5; j < ny - 5; j++) {
        for (let i = 0; i < nx; i++) {
          const v = p[j * nx + i];
          let high = true;
          let low = true;
          let edge = 0;
          let count = 0;
          for (let dj = -reach; dj <= reach && (high || low); dj++) {
            const row = j + dj;
            if (row < 0 || row >= ny) continue;
            for (let di = -reach; di <= reach; di++) {
              const q = p[row * nx + ((i + di + nx) % nx)];
              if (q > v) high = false;
              if (q < v) low = false;
              if (Math.abs(dj) === reach || Math.abs(di) === reach) {
                edge += q;
                count += 1;
              }
            }
          }
          if ((high || low) && Math.abs(v - edge / count) > 3) {
            const [px, py] = at(i, j);
            if (px > 12 && px < width - 12) letter(ctx, L(high ? 'lr.map.high' : 'lr.map.low'), px, py, high ? HIGH : LOW, c, 18);
          }
        }
      }
      clock.textContent = L('lr.qg.day', { n: Math.floor(sim.x.qg_time(sim.s) / 86400) + 1 });
    }

    const redraw = stage(canvas, paint);
    coasts().then((land) => {
      rings = land;
      redraw();
    }).catch(() => {});
    if (window.IntersectionObserver) {
      new IntersectionObserver((entries) => { seen = entries[entries.length - 1].isIntersecting; }).observe(canvas);
    }
  }

  return { maps, motion };
})();
