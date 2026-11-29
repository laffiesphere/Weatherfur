/* The world: one globe, drawn on a canvas, that is both the events map and
   the turning earth of "Your con" (2026-11-20).

   Orthographic, like static/stillmap.js, so seen from close up it is exactly
   that map, and pulled back it is the whole planet. Opaque: an ocean lit from
   the upper left, the land on it, the countries' borders, a faint graticule,
   the events' cities as glowing pins.

   Land: Natural Earth 1:110m for the world (static/vendor/world.land.json)
   and 1:50m countries for Europe (static/vendor/europe.geo.json), both public
   domain and served by the site itself.

   Fast enough to draw every frame of a scroll: every point is turned into a
   3D unit vector once, at load, so a frame is a few multiplications per
   point and no trigonometry; Europe's detail is only drawn while the globe is
   large enough to show it; the colours are read once per theme (refresh()).

   FW_WORLD.load() -> Promise (both files).
   FW_WORLD.refresh() reads the colours again (after a theme switch).
   FW_WORLD.draw(ctx, view, options) draws the globe:
     view    { lon0, lat0 } in degrees: the point facing the viewer;
             { cx, cy, radius } in canvas pixels: where the sphere is.
     options { pins: [{lon, lat, color}], pinAlpha, gridAlpha, dpr,
               sea: 0 the page's ground (the map) to 1 the ocean (the globe),
               fade: { cx, cy, rx, ry, stop } the edges faded into the page }
   ES2018, no build step. */
(function () {
  'use strict';

  const RAD = Math.PI / 180;
  let world = null; // a Float32Array of x,y,z per ring
  let europe = null; // the same, each with .cut: 1 where a segment is a cut edge
  let grid = null;
  let colours = null;
  let pending = null;

  /** A ring of [lon, lat] as unit vectors: x = cosφ sinλ, y = sinφ, z = cosφ cosλ. */
  function vectors(ring) {
    const out = new Float32Array(ring.length * 3);
    for (let i = 0; i < ring.length; i += 1) {
      const l = ring[i][0] * RAD;
      const p = ring[i][1] * RAD;
      const cp = Math.cos(p);
      out[i * 3] = cp * Math.sin(l);
      out[i * 3 + 1] = Math.sin(p);
      out[i * 3 + 2] = cp * Math.cos(l);
    }
    return out;
  }

  function load() {
    if (world && europe) return Promise.resolve();
    if (!pending) {
      const get = (url) => fetch(url).then((r) => {
        if (!r.ok) throw new Error(`${url} ${r.status}`);
        return r.json();
      });
      pending = Promise.all([get('/vendor/world.land.json'), get('/vendor/europe.geo.json')])
        .then((parts) => {
          world = parts[0].rings.map(vectors);
          europe = [];
          for (const feature of parts[1].features) {
            const g = feature.geometry;
            if (g.type !== 'Polygon' && g.type !== 'MultiPolygon') continue;
            const polygons = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
            for (const polygon of polygons) {
              for (const ring of polygon) {
                const v = vectors(ring);
                // The Europe file is cut out of the world along a box: those
                // cut edges (long, exactly on a meridian or a parallel) are
                // not borders and are not stroked.
                const cut = new Uint8Array(ring.length);
                for (let i = 1; i < ring.length; i += 1) {
                  const a = ring[i - 1];
                  const b = ring[i];
                  if ((a[0] === b[0] && Math.abs(a[1] - b[1]) > 1) || (a[1] === b[1] && Math.abs(a[0] - b[0]) > 1)) cut[i] = 1;
                }
                v.cut = cut;
                europe.push(v);
              }
            }
          }
          // The graticule, every 30 degrees, as lines of vectors.
          grid = [];
          for (let lon = -180; lon < 180; lon += 30) {
            const line = [];
            for (let lat = -90; lat <= 90; lat += 3) line.push([lon, lat]);
            grid.push(vectors(line));
          }
          for (let lat = -60; lat <= 60; lat += 30) {
            const line = [];
            for (let lon = -180; lon <= 180; lon += 3) line.push([lon, lat]);
            grid.push(vectors(line));
          }
        })
        .catch((error) => {
          pending = null;
          throw error;
        });
    }
    return pending;
  }

  function refresh() {
    const style = getComputedStyle(document.body);
    const get = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
    colours = {
      ground: get('--bg', '#0e1116'),
      oceanHi: get('--globe-ocean-hi', '#1d2b42'),
      ocean: get('--globe-ocean', '#0f1724'),
      land: get('--globe-land', '#232b36'),
      border: get('--globe-border', '#4a4f57'),
      grid: get('--globe-grid', '#5b7fbf'),
      shade: parseFloat(get('--globe-shade', '0.35')) || 0,
    };
  }

  /** Two colours (#rgb / #rrggbb) mixed, t from 0 (a) to 1 (b). */
  function mix(a, b, t) {
    const parse = (hex) => {
      let h = String(hex).trim().replace('#', '');
      if (h.length === 3) h = h.split('').map((c) => c + c).join('');
      const n = parseInt(h.slice(0, 6), 16);
      return Number.isNaN(n) ? null : [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    };
    const x = parse(a);
    const y = parse(b);
    if (!x || !y) return t < 0.5 ? a : b;
    const c = x.map((v, i) => Math.round(v + (y[i] - v) * t));
    return `rgb(${c[0]},${c[1]},${c[2]})`;
  }

  /** The turn for one view: its sines and cosines, worked out once a frame. */
  function turn(view) {
    const l0 = view.lon0 * RAD;
    const p0 = view.lat0 * RAD;
    return { sl: Math.sin(l0), cl: Math.cos(l0), sp: Math.sin(p0), cp: Math.cos(p0), cx: view.cx, cy: view.cy, r: view.radius };
  }

  /** A ring (or line) as a path. Closed rings lay their far-side points on
      the rim, so land running over the edge ends there; open lines (borders,
      the graticule) simply break where they go round the back. */
  function trace(ctx, v, t, closed, cut) {
    const n = v.length / 3;
    let on = false;
    for (let i = 0; i < n; i += 1) {
      const x = v[i * 3];
      const y = v[i * 3 + 1];
      const z = v[i * 3 + 2];
      const x1 = x * t.cl - z * t.sl;
      const z1 = x * t.sl + z * t.cl;
      const front = t.sp * y + t.cp * z1;
      let px = t.cx + t.r * x1;
      let py = t.cy - t.r * (t.cp * y - t.sp * z1);
      if (front < 0) {
        if (!closed) { on = false; continue; }
        const dx = px - t.cx;
        const dy = py - t.cy;
        const d = Math.sqrt(dx * dx + dy * dy) || 1;
        px = t.cx + (dx / d) * t.r;
        py = t.cy + (dy / d) * t.r;
      }
      if (cut && cut[i]) on = false;
      if (on) ctx.lineTo(px, py);
      else ctx.moveTo(px, py);
      on = true;
    }
    if (closed) ctx.closePath();
  }

  function draw(ctx, view, options) {
    if (!colours) refresh();
    const opts = options || {};
    const dpr = opts.dpr || 1;
    const t = turn(view);
    const r = view.radius;
    const sea = opts.sea === undefined ? 1 : opts.sea;

    // The ocean, lit from the upper left. Close up it is the page's own
    // ground, so only the land shows; pulled back it becomes the ocean.
    const ocean = ctx.createRadialGradient(view.cx - r * 0.35, view.cy - r * 0.4, r * 0.05, view.cx, view.cy, r);
    ocean.addColorStop(0, mix(colours.ground, colours.oceanHi, sea));
    ocean.addColorStop(1, mix(colours.ground, colours.ocean, sea));
    ctx.save();
    ctx.beginPath();
    ctx.arc(view.cx, view.cy, r, 0, Math.PI * 2);
    ctx.fillStyle = ocean;
    ctx.fill();
    ctx.clip();

    if (grid && (opts.gridAlpha || 0) > 0.01) {
      ctx.globalAlpha = opts.gridAlpha;
      ctx.strokeStyle = colours.grid;
      ctx.lineWidth = dpr;
      ctx.beginPath();
      for (const line of grid) trace(ctx, line, t, false);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // The land: the world coarsely; Europe's countries in detail while the
    // globe is large enough to show them (by its radius in CSS pixels).
    const size = r / dpr;
    const detail = Math.max(0, Math.min(1, (size - 600) / 900));
    ctx.fillStyle = colours.land;
    if (world) {
      ctx.beginPath();
      for (const ring of world) trace(ctx, ring, t, true);
      ctx.fill('evenodd');
    }
    if (europe && detail > 0) {
      ctx.beginPath();
      for (const ring of europe) trace(ctx, ring, t, true);
      ctx.fill('nonzero');
      ctx.globalAlpha = detail;
      ctx.strokeStyle = colours.border;
      ctx.lineWidth = Math.max(0.6, Math.min(1.2, size / 2500)) * dpr;
      ctx.beginPath();
      for (const ring of europe) trace(ctx, ring, t, false, ring.cut);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    ctx.restore();

    // A soft shade on the far edge so it reads as a ball, and the rim.
    if (sea > 0.01) {
      const shade = ctx.createRadialGradient(view.cx - r * 0.3, view.cy - r * 0.35, r * 0.6, view.cx, view.cy, r * 1.02);
      shade.addColorStop(0, 'rgba(0,0,0,0)');
      shade.addColorStop(1, `rgba(0,0,0,${(colours.shade * sea).toFixed(3)})`);
      ctx.beginPath();
      ctx.arc(view.cx, view.cy, r, 0, Math.PI * 2);
      ctx.fillStyle = shade;
      ctx.fill();
      ctx.strokeStyle = `rgba(255,255,255,${(0.14 * sea).toFixed(3)})`;
      ctx.lineWidth = dpr;
      ctx.stroke();
    }

    // The events' cities.
    const alpha = opts.pinAlpha === undefined ? 1 : opts.pinAlpha;
    if (alpha > 0.01) {
      for (const pin of opts.pins || []) {
        const l = pin.lon * RAD;
        const p = pin.lat * RAD;
        const vx = Math.cos(p) * Math.sin(l);
        const vy = Math.sin(p);
        const vz = Math.cos(p) * Math.cos(l);
        const x1 = vx * t.cl - vz * t.sl;
        const z1 = vx * t.sl + vz * t.cl;
        const front = t.sp * vy + t.cp * z1;
        if (front < 0.05) continue;
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.shadowColor = pin.color;
        ctx.shadowBlur = 12 * dpr;
        ctx.fillStyle = pin.color;
        ctx.beginPath();
        ctx.arc(t.cx + r * x1, t.cy - r * (t.cp * vy - t.sp * z1), (3.5 + front * 2) * dpr, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    // The edges faded into the page, in the canvas itself: much cheaper than
    // a CSS mask changed every frame. An ellipse, opaque out to `stop` (a
    // share of its radius), nothing at its edge.
    const f = opts.fade;
    if (f) {
      const W = ctx.canvas.width;
      const H = ctx.canvas.height;
      const k = f.ry / Math.max(1, f.rx);
      ctx.save();
      ctx.globalCompositeOperation = 'destination-in';
      ctx.translate(f.cx, f.cy);
      ctx.scale(1, k);
      const g = ctx.createRadialGradient(0, 0, 0, 0, 0, f.rx);
      g.addColorStop(0, 'rgba(0,0,0,1)');
      g.addColorStop(Math.min(0.999, Math.max(0, f.stop)), 'rgba(0,0,0,1)');
      g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g;
      ctx.fillRect(-f.cx - W, (-f.cy - H) / k, W * 3, (H * 3) / k);
      ctx.restore();
    }
  }

  window.FW_WORLD = { load, draw, refresh };
})();
