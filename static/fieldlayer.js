/* The model field drawn by the page itself (2026-11-28).

   Until now each map was a PNG the server drew once at 720 pixels and the
   page stretched over the map: zoom in and it went soft, its contour lines
   got thick, its arrows and labels stayed where they were, and it covered
   the coastlines. Now the server sends the numbers (/api/map.field, the
   format in app/maps.py) and this paints them for exactly what is on screen:

   - the colours per screen pixel, in the same steps and shades as the PNG,
     projected properly (the PNG was a lat/lon picture on a Mercator map);
   - the contours traced from the numbers, on a finer grid the closer you
     zoom (level of detail), labelled along the line;
   - wind arrows every 56 pixels of screen, so more of them as you zoom in;
   - coastlines, borders, states, lakes and rivers from Natural Earth ON TOP
     of the colours, in three levels of detail (110m, 50m, 10m tiles, see
     tools/build_basemap.py): the detail loads as you zoom in;
   - the value under the pointer (or the finger).

   FW_FIELD.create(map, options) -> controller:
     show(url, fetchOptions) -> Promise   draw that field (cached)
     prefetch(urls, fetchOptions)         warm the cache for the next hours
     clear()                              nothing drawn
     lines(on) / unitF(on) / ground(on)   switches
     field()                              the field on show, or null
   FW_FIELD.decode(arrayBuffer) -> field

   No libraries beyond Leaflet. ES2018. */
(function () {
  'use strict';

  /* ------------------------------------------------------------ decoding */

  function decode(buffer) {
    const bytes = new Uint8Array(buffer);
    if (bytes[0] !== 70 || bytes[1] !== 87 || bytes[2] !== 70 || bytes[3] !== 49) throw new Error('not a Weatherfur field');
    const headLength = new DataView(buffer).getUint32(4, true);
    const header = JSON.parse(new TextDecoder().decode(bytes.subarray(8, 8 + headLength)));
    const ny = header.ny;
    const nx = header.nx;
    const n = ny * nx;
    let offset = 8 + headLength;
    const layers = {};
    for (const meta of header.layers) {
      let chunk = bytes.subarray(offset, offset + meta.bytes);
      offset += meta.bytes;
      let mask = null;
      if (meta.mask) {
        const size = (n + 7) >> 3;
        mask = chunk.subarray(0, size);
        chunk = chunk.subarray(size);
      }
      const low = chunk.subarray(0, n);
      const high = chunk.subarray(n, 2 * n);
      const out = new Float32Array(n);
      let first = 0; // the running value down the first column
      for (let row = 0; row < ny; row++) {
        let q = 0;
        for (let col = 0; col < nx; col++) {
          const i = row * nx + col;
          let d = low[i] | (high[i] << 8);
          if (d >= 32768) d -= 65536;
          if (col === 0) {
            first = row === 0 ? d : first + d;
            q = first;
          } else {
            q += d;
          }
          out[i] = meta.lo + q * meta.step;
        }
      }
      if (mask) {
        for (let i = 0; i < n; i++) if (mask[i >> 3] & (1 << (i & 7))) out[i] = NaN;
      }
      layers[meta.name] = out;
    }
    // The wind's speed is worked out here (km/h), not sent twice.
    if (layers.u && layers.v && !layers.value) {
      const speed = new Float32Array(n);
      for (let i = 0; i < n; i++) speed[i] = Math.hypot(layers.u[i], layers.v[i]) * 3.6;
      layers.value = speed;
    }
    return { header, ny, nx, layers, bbox: header.bbox };
  }

  /* ------------------------------------------------------------ fetching */

  const cache = new Map(); // url -> Promise<field>
  const CACHE_MOST = 90;

  function load(url, options) {
    if (cache.has(url)) {
      const hit = cache.get(url);
      cache.delete(url); // most recent last
      cache.set(url, hit);
      return hit;
    }
    const pending = fetch(url, Object.assign({ credentials: 'same-origin' }, options || {}))
      .then((response) => {
        if (!response.ok) throw new Error(`field ${response.status}`);
        return response.arrayBuffer();
      })
      .then(decode);
    pending.catch(() => cache.delete(url));
    cache.set(url, pending);
    while (cache.size > CACHE_MOST) cache.delete(cache.keys().next().value);
    return pending;
  }

  /* ------------------------------------------------------------ geometry */

  const RAD = Math.PI / 180;
  const mercY = (lat) => Math.log(Math.tan(Math.PI / 4 + (Math.max(-85, Math.min(85, lat)) * RAD) / 2));

  /** lon/lat -> container pixels, exact for Leaflet's Web Mercator, without
      asking Leaflet for every point. */
  function projector(map) {
    const a = map.latLngToContainerPoint([0, 0]);
    const b = map.latLngToContainerPoint([10, 10]);
    const kx = (b.x - a.x) / 10;
    const ky = (b.y - a.y) / mercY(10);
    return {
      x: (lon) => a.x + kx * lon,
      y: (lat) => a.y + ky * mercY(lat),
      lon: (x) => (x - a.x) / kx,
      lat: (y) => (2 * Math.atan(Math.exp((y - a.y) / ky)) - Math.PI / 2) / RAD,
    };
  }

  /** The field's value at fractional grid position (row, col); NaN-aware like
      the server's resize_field (a cell needs half its weight from data). */
  function sampler(field, name) {
    const data = field.layers[name];
    const nx = field.nx;
    const ny = field.ny;
    return function (fr, fc) {
      if (!(fr >= 0 && fc >= 0 && fr <= ny - 1 && fc <= nx - 1)) return NaN;
      const r0 = Math.min(ny - 2, Math.floor(fr));
      const c0 = Math.min(nx - 2, Math.floor(fc));
      const tr = fr - r0;
      const tc = fc - c0;
      const i = r0 * nx + c0;
      const v00 = data[i];
      const v01 = data[i + 1];
      const v10 = data[i + nx];
      const v11 = data[i + nx + 1];
      const w00 = (1 - tr) * (1 - tc);
      const w01 = (1 - tr) * tc;
      const w10 = tr * (1 - tc);
      const w11 = tr * tc;
      if (v00 === v00 && v01 === v01 && v10 === v10 && v11 === v11) {
        return v00 * w00 + v01 * w01 + v10 * w10 + v11 * w11;
      }
      let sum = 0;
      let weight = 0;
      if (v00 === v00) { sum += v00 * w00; weight += w00; }
      if (v01 === v01) { sum += v01 * w01; weight += w01; }
      if (v10 === v10) { sum += v10 * w10; weight += w10; }
      if (v11 === v11) { sum += v11 * w11; weight += w11; }
      return weight > 0.5 ? sum / weight : NaN;
    };
  }

  /* ------------------------------------------------------------ colours */

  const pack = (r, g, b, a) => ((a << 24) | (b << 16) | (g << 8) | r) >>> 0; // little-endian RGBA

  function bandPainter(paint) {
    const edges = paint.edges;
    const lo = edges[0];
    const hi = edges[edges.length - 1];
    const STEPS = 4096;
    const lut = new Uint32Array(STEPS);
    const colors = paint.colors.map((c) => pack(c[0], c[1], c[2], c[3]));
    let band = 0;
    for (let s = 0; s < STEPS; s++) {
      const v = lo + ((s + 0.5) / STEPS) * (hi - lo);
      while (band < colors.length - 1 && v >= edges[band + 1]) band++;
      lut[s] = colors[band];
    }
    const below = paint.clear_below ? 0 : colors[0];
    const above = paint.clear_above ? 0 : colors[colors.length - 1];
    const scale = STEPS / (hi - lo);
    return (v) => {
      if (v !== v) return 0;
      if (v < lo) return below;
      if (v >= hi) return above;
      return lut[Math.min(STEPS - 1, ((v - lo) * scale) | 0)];
    };
  }

  /** Paint the colours into an ImageData of the container's size. */
  function paintField(field, project, width, height, image) {
    const out = new Uint32Array(image.data.buffer);
    out.fill(0);
    const [south, west, north, east] = field.bbox;
    const ny = field.ny;
    const nx = field.nx;
    // Grid position of every column and row of the screen.
    const cols = new Float32Array(width);
    const rows = new Float32Array(height);
    for (let x = 0; x < width; x++) cols[x] = ((project.lon(x + 0.5) - west) / (east - west)) * (nx - 1);
    for (let y = 0; y < height; y++) rows[y] = ((north - project.lat(y + 0.5)) / (north - south)) * (ny - 1);
    let x0 = 0;
    while (x0 < width && cols[x0] < 0) x0++;
    let x1 = width - 1;
    while (x1 >= 0 && cols[x1] > nx - 1) x1--;
    let y0 = 0;
    while (y0 < height && rows[y0] < 0) y0++;
    let y1 = height - 1;
    while (y1 >= 0 && rows[y1] > ny - 1) y1--;
    if (x1 < x0 || y1 < y0) return;
    const paint = field.header.paint;

    if (paint.type === 'bands') {
      const colour = bandPainter(paint);
      const at = sampler(field, 'value');
      for (let y = y0; y <= y1; y++) {
        const fr = rows[y];
        const line = y * width;
        for (let x = x0; x <= x1; x++) out[line + x] = colour(at(fr, cols[x]));
      }
      return;
    }

    if (paint.type === 'clouds') {
      const cloud = sampler(field, 'cloud');
      const rain = sampler(field, 'rain');
      const oktas = paint.oktas;
      const lut = paint.rain.lut;
      const rmin = paint.rain.min;
      const rtop = Math.sqrt(paint.rain.max);
      for (let y = y0; y <= y1; y++) {
        const fr = rows[y];
        const line = y * width;
        for (let x = x0; x <= x1; x++) {
          const fc = cols[x];
          const c = cloud(fr, fc);
          const o = c === c ? Math.max(0, Math.min(8, Math.ceil(c / paint.okta_step - 1e-9))) : 0;
          let [r, g, b, a] = oktas[o];
          const mm = rain(fr, fc);
          if (mm === mm && mm >= rmin) {
            const tone = lut[Math.min(255, ((Math.sqrt(mm) / rtop) * 255) | 0)];
            const ar = Math.max(0.25, Math.min(1, (mm - rmin) / 1.2)) * 245 / 255;
            const ac = a / 255;
            const total = ar + ac * (1 - ar);
            r = (tone[0] * ar + r * ac * (1 - ar)) / total;
            g = (tone[1] * ar + g * ac * (1 - ar)) / total;
            b = (tone[2] * ar + b * ac * (1 - ar)) / total;
            a = total * 255;
          }
          out[line + x] = a ? pack(r | 0, g | 0, b | 0, a | 0) : 0;
        }
      }
      return;
    }

    if (paint.type === 'layers') {
      const layers = paint.layers.map((l) => ({ at: sampler(field, l.layer), rgb: l.rgb, most: l.most }));
      for (let y = y0; y <= y1; y++) {
        const fr = rows[y];
        const line = y * width;
        for (let x = x0; x <= x1; x++) {
          const fc = cols[x];
          let r = 0;
          let g = 0;
          let b = 0;
          let a = 0;
          for (const l of layers) {
            const cover = l.at(fr, fc);
            if (!(cover >= 12.5)) continue;
            const al = Math.min(1, cover / 100) * l.most;
            const total = al + a * (1 - al);
            r = (l.rgb[0] * al + r * a * (1 - al)) / total;
            g = (l.rgb[1] * al + g * a * (1 - al)) / total;
            b = (l.rgb[2] * al + b * a * (1 - al)) / total;
            a = total;
          }
          out[line + x] = a ? pack(r | 0, g | 0, b | 0, (a * 255) | 0) : 0;
        }
      }
    }
  }

  /* ------------------------------------------------------------ contours */

  /** Marching squares over the visible part of the line field, on a grid
      `fine` times the model's: segments in screen pixels, per level index. */
  function traceContours(field, project, width, height) {
    const spec = field.header.contours;
    if (!spec || !field.layers.lines) return [];
    const [south, west, north, east] = field.bbox;
    const ny = field.ny;
    const nx = field.nx;
    // The visible window of the grid, a cell of margin around it.
    const colOf = (x) => ((project.lon(x) - west) / (east - west)) * (nx - 1);
    const rowOf = (y) => ((north - project.lat(y)) / (north - south)) * (ny - 1);
    const c0 = Math.max(0, Math.floor(colOf(0)) - 1);
    const c1 = Math.min(nx - 1, Math.ceil(colOf(width)) + 1);
    const r0 = Math.max(0, Math.floor(rowOf(0)) - 1);
    const r1 = Math.min(ny - 1, Math.ceil(rowOf(height)) + 1);
    if (c1 - c0 < 1 || r1 - r0 < 1) return [];
    // Level of detail: about one sub-cell per 7 screen pixels.
    const cellPx = width / Math.max(1, colOf(width) - colOf(0));
    const fine = Math.max(1, Math.min(8, Math.round(cellPx / 7)));
    const gw = (c1 - c0) * fine + 1;
    const gh = (r1 - r0) * fine + 1;
    if (gw * gh > 1.6e6) return [];
    const at = sampler(field, 'lines');
    const grid = new Float32Array(gw * gh);
    for (let j = 0; j < gh; j++) {
      const fr = r0 + j / fine;
      for (let i = 0; i < gw; i++) grid[j * gw + i] = at(fr, c0 + i / fine);
    }
    // Screen position of every sub-grid column and row (lat is constant
    // along a row of the grid, lon down a column).
    const sx = new Float32Array(gw);
    const sy = new Float32Array(gh);
    for (let i = 0; i < gw; i++) sx[i] = project.x(west + ((c0 + i / fine) / (nx - 1)) * (east - west));
    for (let j = 0; j < gh; j++) sy[j] = project.y(north - ((r0 + j / fine) / (ny - 1)) * (north - south));
    let lo = Infinity;
    let hi = -Infinity;
    for (let k = 0; k < grid.length; k++) {
      const v = grid[k];
      if (v === v) {
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
    }
    const out = [];
    const levels = spec.levels;
    for (let li = 0; li < levels.length; li++) {
      const level = levels[li];
      if (level < lo || level > hi) continue;
      const segs = [];
      for (let j = 0; j < gh - 1; j++) {
        for (let i = 0; i < gw - 1; i++) {
          const k = j * gw + i;
          const a = grid[k];
          const b = grid[k + 1];
          const c = grid[k + gw + 1];
          const d = grid[k + gw];
          if (!(a === a && b === b && c === c && d === d)) continue;
          const code = (a > level ? 8 : 0) | (b > level ? 4 : 0) | (c > level ? 2 : 0) | (d > level ? 1 : 0);
          if (code === 0 || code === 15) continue;
          // Edge crossings: top (a-b), right (b-c), bottom (d-c), left (a-d).
          const xl = sx[i];
          const xr = sx[i + 1];
          const yt = sy[j];
          const yb = sy[j + 1];
          const top = () => [xl + ((level - a) / (b - a)) * (xr - xl), yt];
          const right = () => [xr, yt + ((level - b) / (c - b)) * (yb - yt)];
          const bottom = () => [xl + ((level - d) / (c - d)) * (xr - xl), yb];
          const left = () => [xl, yt + ((level - a) / (d - a)) * (yb - yt)];
          switch (code) {
            case 1: case 14: segs.push(left(), bottom()); break;
            case 2: case 13: segs.push(bottom(), right()); break;
            case 3: case 12: segs.push(left(), right()); break;
            case 4: case 11: segs.push(top(), right()); break;
            case 6: case 9: segs.push(top(), bottom()); break;
            case 7: case 8: segs.push(left(), top()); break;
            case 5: case 10: {
              // A saddle: the middle decides which corners join.
              const centre = (a + b + c + d) / 4 > level;
              if ((code === 5) === centre) segs.push(left(), top(), bottom(), right());
              else segs.push(left(), bottom(), top(), right());
              break;
            }
            default:
          }
        }
      }
      if (segs.length) out.push({ index: li, level, segs });
    }
    return out;
  }

  function labelText(level, spec, unitF) {
    let value = level;
    if (spec.temperature && unitF) value = (value * 9) / 5 + 32;
    const rounded = Math.round(value);
    return Math.abs(value - rounded) < 0.05 ? String(rounded) : value.toFixed(1).replace(/\.0$/, '');
  }

  function drawContours(ctx, traced, spec, unitF, width, height) {
    const every = Math.max(1, spec.label_every || 2);
    const emphasise = spec.emphasise;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    for (const line of traced) {
      const major = line.index % every === 0;
      const strong = emphasise !== null && emphasise !== undefined && Math.abs(line.level - emphasise) < 1e-9;
      ctx.beginPath();
      const s = line.segs;
      for (let k = 0; k < s.length; k += 2) {
        ctx.moveTo(s[k][0], s[k][1]);
        ctx.lineTo(s[k + 1][0], s[k + 1][1]);
      }
      ctx.strokeStyle = 'rgba(24, 28, 38, 0.82)';
      ctx.lineWidth = strong ? 2.6 : major ? 1.5 : 0.8;
      ctx.stroke();
    }
    // Labels along the labelled lines: one per 170-pixel cell, the point
    // nearest the cell's middle, never the same value twice side by side.
    const cell = 170;
    const taken = [];
    ctx.font = '700 12px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const best = new Map(); // cell -> {d, x, y, angle, line}
    for (const line of traced) {
      if (line.index % every !== 0) continue;
      const s = line.segs;
      for (let k = 0; k < s.length; k += 2) {
        const x = (s[k][0] + s[k + 1][0]) / 2;
        const y = (s[k][1] + s[k + 1][1]) / 2;
        if (x < 24 || y < 14 || x > width - 24 || y > height - 14) continue;
        const cx = Math.floor(x / cell);
        const cy = Math.floor(y / cell);
        const d = (x - (cx + 0.5) * cell) ** 2 + (y - (cy + 0.5) * cell) ** 2;
        const key = `${cx},${cy}`;
        const was = best.get(key);
        if (!was || d < was.d) {
          let angle = Math.atan2(s[k + 1][1] - s[k][1], s[k + 1][0] - s[k][0]);
          if (angle > Math.PI / 2) angle -= Math.PI;
          if (angle < -Math.PI / 2) angle += Math.PI;
          best.set(key, { d, x, y, angle, line });
        }
      }
    }
    for (const spot of best.values()) {
      if (taken.some((t) => t.level === spot.line.level && (t.x - spot.x) ** 2 + (t.y - spot.y) ** 2 < (cell * 0.9) ** 2)) continue;
      taken.push({ x: spot.x, y: spot.y, level: spot.line.level });
      const text = labelText(spot.line.level, spec, unitF);
      ctx.save();
      ctx.translate(spot.x, spot.y);
      ctx.rotate(spot.angle);
      ctx.lineWidth = 3.5;
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.92)';
      ctx.strokeText(text, 0, 0);
      ctx.fillStyle = 'rgb(24, 28, 38)';
      ctx.fillText(text, 0, 0);
      ctx.restore();
    }
  }

  /* ------------------------------------------------------------ arrows */

  function drawArrows(ctx, field, project, width, height) {
    if (!field.layers.u || !field.layers.v) return;
    const [south, west, north, east] = field.bbox;
    const u = sampler(field, 'u');
    const v = sampler(field, 'v');
    const spacing = 56;
    // A map that leaves its lowest step clear (the jet stream) draws arrows
    // only where it draws colour.
    const paint = field.header.paint;
    const floor = paint.type === 'bands' && paint.clear_below ? paint.edges[0] : 0;
    ctx.lineCap = 'round';
    const strokes = [];
    for (let py = spacing / 2; py < height; py += spacing) {
      const fr = ((north - project.lat(py)) / (north - south)) * (field.ny - 1);
      for (let px = spacing / 2; px < width; px += spacing) {
        const fc = ((project.lon(px) - west) / (east - west)) * (field.nx - 1);
        const ue = u(fr, fc);
        const vn = v(fr, fc);
        if (!(ue === ue && vn === vn)) continue;
        const speed = Math.hypot(ue, vn);
        if (speed < 0.5) continue; // calm: a direction would be noise
        if (floor && speed * 3.6 < floor) continue; // the jet: only where there is one
        const length = Math.min(spacing * 0.44, 9 + speed * 1.5);
        const dx = (ue / speed) * length;
        const dy = (-vn / speed) * length;
        strokes.push([px - dx / 2, py - dy / 2, px + dx / 2, py + dy / 2, Math.atan2(dy, dx)]);
      }
    }
    const path = () => {
      ctx.beginPath();
      for (const [x0, y0, x1, y1, angle] of strokes) {
        ctx.moveTo(x0, y0);
        ctx.lineTo(x1, y1);
        for (const off of [2.5, -2.5]) {
          ctx.moveTo(x1, y1);
          ctx.lineTo(x1 + Math.cos(angle + off) * 6.5, y1 + Math.sin(angle + off) * 6.5);
        }
      }
    };
    path();
    ctx.strokeStyle = 'rgba(20, 24, 34, 0.55)';
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.92)';
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  /* ------------------------------------------------------------ the ground */

  const GROUND = '/vendor/basemap/';
  function groundFile(path) {
    return fetch(GROUND + path).then((r) => {
      if (!r.ok) throw new Error(`${path} ${r.status}`);
      return r.json();
    });
  }

  function decodeLines(json) {
    const out = {};
    for (const name of Object.keys(json.layers || {})) {
      out[name] = json.layers[name].map((enc) => {
        const pts = new Float32Array(enc.length);
        let x = 0;
        let y = 0;
        for (let k = 0; k < enc.length; k += 2) {
          x = k === 0 ? enc[0] : x + enc[k];
          y = k === 0 ? enc[1] : y + enc[k + 1];
          pts[k] = x / 1000;
          pts[k + 1] = y / 1000;
        }
        return pts;
      });
    }
    return out;
  }

  // The world since 2026-11-28 (tools/build_basemap.py): l0 one file, l1
  // and l2 in tiles with an index each.
  const ground = { l0: null, index: {}, tiles: new Map(), waiting: new Set(), redraw: new Set() };

  function once(key, path, store) {
    if (ground.waiting.has(key)) return;
    ground.waiting.add(key);
    groundFile(path).then((json) => {
      store(json);
      ground.waiting.delete(key);
      for (const redraw of ground.redraw) redraw();
    }, () => {
      // Tried again on the next move rather than never.
      setTimeout(() => ground.waiting.delete(key), 30000);
    });
  }

  /** The level's pieces on screen: { sets, complete }. */
  function level(name, view) {
    if (name === 'l0') {
      if (!ground.l0) once('l0', 'l0.json', (json) => { ground.l0 = decodeLines(json); });
      return { sets: ground.l0 ? [ground.l0] : [], complete: Boolean(ground.l0) };
    }
    const index = ground.index[name];
    if (!index) {
      once(`${name}.index`, `${name}.index.json`, (json) => {
        ground.index[name] = { size: json.tile, have: new Set(json.tiles.map((t) => `${t[0]}_${t[1]}`)) };
      });
      return { sets: [], complete: false };
    }
    const size = index.size;
    const sets = [];
    let complete = true;
    const west = Math.max(-180, view.west);
    const east = Math.min(180, view.east);
    for (let tx = Math.floor(west / size); tx <= Math.floor(east / size); tx++) {
      for (let ty = Math.floor(Math.max(-85, view.south) / size); ty <= Math.floor(Math.min(85, view.north) / size); ty++) {
        const key = `${tx}_${ty}`;
        if (!index.have.has(key)) continue; // open sea
        const tile = ground.tiles.get(`${name}/${key}`);
        if (tile) sets.push(tile);
        else {
          complete = false;
          once(`${name}/${key}`, `${name}/${key}.json`, (json) => ground.tiles.set(`${name}/${key}`, decodeLines(json)));
        }
      }
    }
    return { sets, complete };
  }

  /** What the zoom wants; a coarser level until its tiles are in. */
  function groundFor(zoom, view, redraw) {
    ground.redraw.add(redraw); // several maps on a page (static/minimaps.js)
    const order = zoom < 5 ? ['l0'] : zoom < 7 ? ['l1', 'l0'] : ['l2', 'l1', 'l0'];
    for (const name of order) {
      const got = level(name, view);
      if (got.complete || name === 'l0') return got.sets;
    }
    return [];
  }

  /** Land filled, the lakes cut out of it: under the field. */
  function drawLand(ctx, sets, project, colours) {
    const ring = (pts) => {
      ctx.moveTo(project.x(pts[0]), project.y(pts[1]));
      for (let k = 2; k < pts.length; k += 2) ctx.lineTo(project.x(pts[k]), project.y(pts[k + 1]));
      ctx.closePath();
    };
    ctx.beginPath();
    for (const set of sets) for (const pts of set.land || []) ring(pts);
    ctx.fillStyle = colours.land;
    ctx.fill('evenodd');
    ctx.beginPath();
    for (const set of sets) for (const pts of set.lake || []) ring(pts);
    ctx.fillStyle = colours.water;
    ctx.fill('evenodd');
  }

  function themeColours() {
    const css = getComputedStyle(document.documentElement);
    return {
      land: css.getPropertyValue('--map-land').trim() || '#191919',
      water: css.getPropertyValue('--map-bg').trim() || '#0d1117',
    };
  }

  const GROUND_STYLE = [
    // name, halo, ink, width, from zoom, dash
    ['lake', 'rgba(255,255,255,0.25)', 'rgba(40, 92, 160, 0.75)', 0.8, 5, null],
    ['river', null, 'rgba(40, 92, 160, 0.7)', 0.8, 6, null],
    ['state', null, 'rgba(24, 28, 38, 0.55)', 0.7, 7, [3, 3]],
    ['coast', 'rgba(255,255,255,0.35)', 'rgba(24, 28, 38, 0.8)', 1.0, 0, null],
    ['border', 'rgba(255,255,255,0.35)', 'rgba(24, 28, 38, 0.85)', 1.2, 0, null],
  ];

  function drawGround(ctx, sets, project, zoom) {
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    for (const [name, halo, ink, width, from, dash] of GROUND_STYLE) {
      if (zoom < from) continue;
      ctx.beginPath();
      let any = false;
      for (const set of sets) {
        for (const pts of set[name] || []) {
          any = true;
          ctx.moveTo(project.x(pts[0]), project.y(pts[1]));
          for (let k = 2; k < pts.length; k += 2) ctx.lineTo(project.x(pts[k]), project.y(pts[k + 1]));
        }
      }
      if (!any) continue;
      ctx.setLineDash(dash || []);
      if (halo) {
        ctx.strokeStyle = halo;
        ctx.lineWidth = width + 2;
        ctx.stroke();
      }
      ctx.strokeStyle = ink;
      ctx.lineWidth = width;
      ctx.stroke();
    }
    ctx.setLineDash([]);
  }

  /* ------------------------------------------------------------ the layer */

  function pane(map, name, z) {
    if (!map.getPane(name)) {
      const p = map.createPane(name);
      p.style.zIndex = String(z);
      p.style.pointerEvents = 'none';
    }
    return map.getPane(name);
  }

  function canvasIn(host) {
    const canvas = document.createElement('canvas');
    canvas.className = 'fw-field-canvas leaflet-zoom-animated';
    canvas.style.position = 'absolute';
    canvas.style.left = '0';
    canvas.style.top = '0';
    host.append(canvas);
    return canvas;
  }

  const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];

  function create(map, options) {
    const opts = Object.assign({ lines: true, unitF: false, ground: true, land: true, readout: true, format: null, label: null }, options || {});
    // The land under it all (the basemap.de tiles over Germany, 200, sit on
    // it), the colours, the borders and lines over them, the city names
    // (europe.js, 380) above it all.
    const land = opts.land ? canvasIn(pane(map, 'fwland', 140)) : null;
    const colours = canvasIn(pane(map, 'fwfield', 350));
    const ink = canvasIn(pane(map, 'fwink', 360));
    const canvases = land ? [land, colours, ink] : [colours, ink];
    let field = null;
    let wanted = '';
    let frame = 0;
    let topLeft = null;
    let image = null;
    let drawnZoom = null; // the zoom the canvases were painted at
    let moving = false; // a pan, pinch or zoom under way: keep the picture, paint after

    function place() {
      const size = map.getSize();
      const corner = map.containerPointToLayerPoint([0, 0]);
      topLeft = map.containerPointToLatLng([0, 0]);
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      for (const c of canvases) {
        L.DomUtil.setPosition(c, corner);
        c.style.width = `${size.x}px`;
        c.style.height = `${size.y}px`;
      }
      // The colours at screen pixels (they are steps, not detail); the ink
      // at the display's own resolution, so text and lines stay crisp.
      if (colours.width !== size.x || colours.height !== size.y) {
        colours.width = size.x;
        colours.height = size.y;
        image = null;
      }
      for (const c of land ? [ink, land] : [ink]) {
        if (c.width !== Math.round(size.x * dpr) || c.height !== Math.round(size.y * dpr)) {
          c.width = Math.round(size.x * dpr);
          c.height = Math.round(size.y * dpr);
        }
      }
      return { width: size.x, height: size.y, dpr };
    }

    function draw() {
      frame = 0;
      // Mid-gesture the picture already painted rides along with the map
      // (follow, zoomAnim); a fresh one comes when the hand lets go (moveend).
      if (moving) return;
      const { width, height, dpr } = place();
      if (!width || !height) return;
      const project = projector(map);
      const zoom = map.getZoom();
      drawnZoom = zoom;
      const cctx = colours.getContext('2d');
      if (field) {
        if (!image || image.width !== width || image.height !== height) image = cctx.createImageData(width, height);
        paintField(field, project, width, height, image);
        cctx.putImageData(image, 0, 0);
      } else {
        cctx.clearRect(0, 0, width, height);
      }
      const ctx = ink.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const b = map.getBounds();
      const view = { west: b.getWest(), east: b.getEast(), south: b.getSouth(), north: b.getNorth() };
      const sets = opts.ground || land ? groundFor(zoom, view, schedule) : [];
      if (land) {
        const lctx = land.getContext('2d');
        lctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        lctx.clearRect(0, 0, width, height);
        drawLand(lctx, sets, project, themeColours());
      }
      if (opts.ground) drawGround(ctx, sets, project, zoom);
      if (field) {
        if (opts.lines && field.header.contours) {
          drawContours(ctx, traceContours(field, project, width, height), field.header.contours, opts.unitF, width, height);
        }
        drawArrows(ctx, field, project, width, height);
      }
    }

    function schedule() {
      if (!frame) frame = requestAnimationFrame(draw);
    }

    /* The picture on show stays glued to the ground while the map moves
       (2026-12-07). On a phone every move is a two-finger pinch, and Leaflet
       does not move its panes for a pinch: each layer places itself on every
       'zoom' event. The canvases did not, so the map slid away under a
       picture that stood still, and at the end it was scaled from the pinch's
       zoom rather than the one it was painted at, so it jumped. Both now
       count from the zoom it was painted at. */
    function glue(zoom, offset) {
      if (!topLeft || drawnZoom === null) return;
      const scale = map.getZoomScale(zoom, drawnZoom);
      for (const c of canvases) L.DomUtil.setTransform(c, offset, scale);
    }

    function follow(event) {
      if (event && (event.pinch || event.flyTo)) glue(map.getZoom(), map.latLngToLayerPoint(topLeft || [0, 0]));
    }

    function zoomAnim(event) {
      glue(event.zoom, map._latLngToNewLayerPoint(topLeft || [0, 0], event.zoom, event.center));
    }

    map.on('movestart zoomstart', () => { moving = true; });
    map.on('moveend', () => {
      moving = false;
      schedule();
    });
    map.on('zoomend resize viewreset', schedule);
    map.on('zoom', follow);
    if (map.options.zoomAnimation && L.Browser.any3d) map.on('zoomanim', zoomAnim);

    /* The value under the pointer (2026-11-28): beside the pointer, with
       the place's coordinates; a tap shows it on a touch screen. */
    let tip = null;
    let last = null;
    function valueAt(latlng) {
      if (!field) return '';
      const [south, west, north, east] = field.bbox;
      const fr = ((north - latlng.lat) / (north - south)) * (field.ny - 1);
      const fc = ((latlng.lng - west) / (east - west)) * (field.nx - 1);
      const kind = field.header.kind;
      if (kind === 'clouds') {
        const c = sampler(field, 'cloud')(fr, fc);
        const r = sampler(field, 'rain')(fr, fc);
        if (c !== c) return '';
        return `${Math.round(c)} %, ${Math.ceil(Math.max(0, c) / 12.5 - 1e-9)}/8${r === r && r >= 0.05 ? `, ${window.EFW_I18N ? EFW_I18N.rain(r) : `${r.toFixed(1)} mm`}/h` : ''}`;
      }
      if (kind === 'layers') {
        const parts = ['low', 'mid', 'high'].map((n) => sampler(field, n)(fr, fc));
        if (parts[0] !== parts[0]) return '';
        return `L ${Math.round(parts[0])} / M ${Math.round(parts[1])} / H ${Math.round(parts[2])} %`;
      }
      const v = sampler(field, 'value')(fr, fc);
      if (v !== v) return '';
      let text = opts.format ? opts.format(v, field) : `${v.toFixed(1)} ${field.header.unit || ''}`;
      if (field.layers.u) {
        const ue = sampler(field, 'u')(fr, fc);
        const vn = sampler(field, 'v')(fr, fc);
        // Where it comes FROM, as weather people say it, in degrees too.
        const from = (Math.atan2(-ue, -vn) / RAD + 360) % 360;
        text += ` from ${COMPASS[Math.round(from / 22.5) % 16]} (${String(Math.round(from) % 360).padStart(3, '0')}°)`;
      }
      return text;
    }
    function showTip(latlng, point) {
      const value = valueAt(latlng);
      if (!value) {
        tip.hidden = true;
        return;
      }
      const lat = `${Math.abs(latlng.lat).toFixed(2)}°${latlng.lat >= 0 ? 'N' : 'S'}`;
      const lng = ((((latlng.lng + 180) % 360) + 360) % 360) - 180;
      const lon = `${Math.abs(lng).toFixed(2)}°${lng >= 0 ? 'E' : 'W'}`;
      tip.firstChild.textContent = value;
      tip.lastChild.textContent = `${opts.label ? `${opts.label()}, ` : ''}${lat} ${lon}`;
      tip.hidden = false;
      // Beside the pointer, flipped near the right and bottom edges.
      const size = map.getSize();
      const w = tip.offsetWidth;
      const h = tip.offsetHeight;
      const x = point.x + 16 + w > size.x ? point.x - 16 - w : point.x + 16;
      const y = point.y + 18 + h > size.y ? point.y - 12 - h : point.y + 18;
      tip.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    }
    if (opts.readout) {
      tip = L.DomUtil.create('div', 'fw-tip', map.getContainer());
      tip.append(document.createElement('b'), document.createElement('small'));
      tip.hidden = true;
      map.on('mousemove click', (e) => {
        last = e;
        showTip(e.latlng, e.containerPoint);
      });
      map.on('mouseout movestart zoomstart', () => {
        tip.hidden = true;
        last = null;
      });
    }
    // A new hour under a still pointer: its value, not the old one.
    const refreshTip = () => { if (tip && last && !tip.hidden) showTip(last.latlng, last.containerPoint); };

    schedule();

    return {
      show(url, fetchOptions) {
        wanted = url;
        return load(url, fetchOptions).then((got) => {
          if (wanted !== url) return got; // a newer one was asked for meanwhile
          field = got;
          draw();
          refreshTip();
          return got;
        });
      },
      prefetch(urls, fetchOptions) {
        for (const url of urls) load(url, fetchOptions).catch(() => {});
      },
      clear() {
        wanted = '';
        field = null;
        schedule();
      },
      lines(on) { opts.lines = Boolean(on); schedule(); },
      unitF(on) { opts.unitF = Boolean(on); schedule(); },
      ground(on) { opts.ground = Boolean(on); schedule(); },
      hidden(on) { for (const c of canvases) c.hidden = Boolean(on); },
      field: () => field,
      redraw: schedule,
    };
  }

  /* ------------------------------------------------------------ full screen */

  /**
   * A button in the map's corner that gives the whole card the screen: the
   * picker on top, the map in the middle, the hours below. The browser's own
   * full screen where it has one for any element (not iPhone Safari), the
   * window otherwise. Esc or the button again leaves it. The wheel zooms
   * while it is full; on the page it scrolls the page.
   * words: { enter(), leave(), fit() -> bounds to show on the way in and out }
   */
  function fullScreen(map, card, words) {
    if (!card) return null;
    let full = false;
    let button = null;
    const Control = L.Control.extend({
      onAdd() {
        button = L.DomUtil.create('button', 'fw-full-btn');
        button.type = 'button';
        button.innerHTML = '<span aria-hidden="true">⛶</span>';
        L.DomEvent.disableClickPropagation(button);
        L.DomEvent.on(button, 'click', () => toggle(!full));
        label();
        return button;
      },
    });
    function label() {
      if (!button) return;
      const text = full ? words.leave() : words.enter();
      button.title = text;
      button.setAttribute('aria-label', text);
      button.setAttribute('aria-pressed', String(full));
    }
    function settle() {
      map.invalidateSize();
      const bounds = words.fit && words.fit();
      // Filling the screen, not fitted inside it: no bare edges of the box.
      if (bounds) {
        const box = L.latLngBounds(bounds);
        map.setView(box.getCenter(), map.getBoundsZoom(box, true));
      }
    }
    function toggle(on) {
      if (on === full) return;
      full = on;
      card.classList.toggle('is-full', on);
      document.documentElement.classList.toggle('fw-map-full', on);
      if (on) map.scrollWheelZoom.enable();
      else map.scrollWheelZoom.disable();
      const native = document.fullscreenElement;
      if (on && card.requestFullscreen && !native) {
        card.requestFullscreen().catch(() => {}); // the window will do
      } else if (!on && native === card) {
        document.exitFullscreen().catch(() => {});
      }
      label();
      requestAnimationFrame(settle);
    }
    document.addEventListener('fullscreenchange', () => {
      // Left with the browser's own Esc or gesture: follow it.
      if (full && document.fullscreenElement !== card) toggle(false);
      else requestAnimationFrame(settle);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && full) toggle(false);
    });
    map.addControl(new Control({ position: 'topright' }));
    return { toggle, isFull: () => full };
  }

  /* ------------------------------------------------------------ watermark */

  /** "Weatherfur" in the map's bottom-left corner (2026-11-28): on every
      weather map of the site, so a screenshot says where it is from. Part
      of the page, so it is in a screenshot of the full screen too. */
  function watermark(map) {
    const Mark = L.Control.extend({
      onAdd() {
        const box = L.DomUtil.create('div', 'fw-watermark');
        box.setAttribute('aria-hidden', 'true');
        const logo = document.createElement('img');
        logo.src = '/icon.svg';
        logo.alt = '';
        logo.width = 18;
        logo.height = 18;
        const name = document.createElement('span');
        name.innerHTML = 'Weather<b>fur</b>';
        box.append(logo, name);
        return box;
      },
    });
    const mark = new Mark({ position: 'bottomleft' });
    map.addControl(mark);
    return mark;
  }

  /** The con as a dot, the same as on the radar and the small maps, above the
      field, its lines and the city names. The pointer reads the value under it. */
  function place(map, latitude, longitude) {
    return L.circleMarker([latitude, longitude], {
      radius: 6, color: '#f13ca3', weight: 2, fillColor: '#fff', fillOpacity: 1, interactive: false, pane: 'markerPane',
    }).addTo(map);
  }

  window.FW_FIELD = { create, decode, load, fullScreen, watermark, place };
})();
