/* The model field drawn by the page itself (2026-11-28).

   Until now each map was a PNG the server drew once at 720 pixels and the
   page stretched over the map: zoom in and it went soft, its contour lines
   got thick, its arrows and labels stayed where they were, and it covered
   the coastlines. Now the server sends the numbers (/api/map.field, the
   format in app/mapping/maps.py) and this paints them for exactly what is on screen:

   - the colours per screen pixel, in the same steps and shades as the PNG,
     projected properly (the PNG was a lat/lon picture on a Mercator map);
     every colour in steps with one-pixel smooth edges (2026-12-13);
   - the contours traced from the numbers, on a finer grid the closer you
     zoom (level of detail), labelled along the line; the overview chart
     (2026-12-13) has several sets, each with its own ink, and its highs
     and lows as letters (painterFor, drawIsolines, drawPressureCentres);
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
     picture(scale) -> canvas             the map on show, without city names
   FW_FIELD.decode(arrayBuffer) -> field
   FW_FIELD.steps(urls, options)        the other hours in the background,
                                        nearest first (see steps below)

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
  const CACHE_MOST = 120; // the desk's four maps, some 25 hours each, and a few more
  const decoded = new Set(); // the urls in the cache whose field has arrived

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
      .then(decode)
      .then((field) => {
        if (cache.get(url) === pending) decoded.add(url);
        return field;
      });
    pending.catch(() => cache.delete(url));
    cache.set(url, pending);
    while (cache.size > CACHE_MOST) {
      const oldest = cache.keys().next().value;
      cache.delete(oldest);
      decoded.delete(oldest);
    }
    return pending;
  }

  /** Fetched and decoded, waiting in the cache: showing it is only painting. */
  const isReady = (url) => decoded.has(url) && cache.has(url);

  /**
   * The hours of one map, loaded in the background (2026-12-13), so the page
   * comes up on one field and the others follow while the reader looks.
   *
   * The order: the hour on show first (the caller's show() asks for it; the
   * cache shares the one request), then the others nearest to it first, the
   * later before the earlier at the same distance, since playing goes
   * forward. Two at a time: the server makes the hours of a run from one
   * model download, so two keep it busy without queueing in front of an hour
   * the reader clicks. from(i) moves the centre (a step picked, a frame
   * played): what is near it comes next.
   *
   * An hour is 'ready' once fetched AND decoded (its numbers sit in typed
   * arrays in the cache), so showing it is only the painting. cancel() when
   * the model or the parameter changes: nothing new starts; the one or two
   * under way finish into the cache.
   *
   * steps(urls, { first, fetchOptions, onChange(index), concurrency })
   *   -> { state(i): 'waiting' | 'loading' | 'ready' | 'failed', from(i), cancel() }
   */
  function steps(urls, options) {
    const o = Object.assign({ first: 0, concurrency: 2, fetchOptions: undefined, onChange() {} }, options || {});
    const states = urls.map(() => 'waiting');
    let centre = Math.max(0, Math.min(urls.length - 1, o.first));
    let running = 0;
    let stopped = false;

    function nearestWaiting() {
      for (let d = 0; d < urls.length; d++) {
        for (const i of d ? [centre + d, centre - d] : [centre]) {
          if (i < 0 || i >= urls.length || states[i] !== 'waiting') continue;
          if (isReady(urls[i])) states[i] = 'ready'; // in the cache already (an earlier visit)
          else return i;
        }
      }
      return -1;
    }

    function settle(i, state) {
      states[i] = state;
      running -= 1;
      if (stopped) return;
      o.onChange(i);
      pump();
    }

    function pump() {
      while (!stopped && running < o.concurrency) {
        const i = nearestWaiting();
        if (i < 0) return;
        states[i] = 'loading';
        running += 1;
        load(urls[i], o.fetchOptions).then(() => settle(i, 'ready'), () => settle(i, 'failed'));
      }
    }

    pump();
    return {
      // Whoever loaded it (this queue, or show() for the hour picked) and as
      // long as the cache holds it (the last 120 fields).
      state(i) {
        if (i < 0 || i >= urls.length) return 'failed';
        if (isReady(urls[i])) return 'ready';
        return states[i] === 'ready' ? 'waiting' : states[i];
      },
      from(i) {
        centre = Math.max(0, Math.min(urls.length - 1, i));
        // Pushed out of the cache since: back in the queue.
        states.forEach((s, k) => { if (s === 'ready' && !isReady(urls[k])) states[k] = 'waiting'; });
        pump();
      },
      cancel() { stopped = true; },
    };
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

  /* Colours in steps with clean edges (2026-12-13, round 2).

     Every field is painted in steps, each step a colour the key under the
     map names: a band set {edges, colors: [[r, g, b, a 0..255]],
     clear_below, clear_above}, step k from edges[k] to edges[k + 1]
     (app/mapping/maps.py band_paint). Round 1 painted clouds and rain as smooth
     fades; the owner found that washed out and asked for clear lines of
     definition, as on a forecaster's chart.

     The one softening is at the edge between two steps, and only by a
     pixel, as a line is anti-aliased: the value is known at every screen
     pixel, so is how much it changes from one pixel to the next (the
     gradient); the distance to the edge in pixels is the distance in value
     over the gradient, and a pixel within half a pixel of the edge is mixed
     from the two colours by how much of it lies on each side. */

  const CLEAR = { r: 0, g: 0, b: 0, a: 0 };

  /** A band set ready to paint: colour(k) for k from -1 (below the first
      edge) to n (at or above the last). */
  function bandSet(spec) {
    const edges = spec.edges;
    const n = edges.length - 1;
    const colours = spec.colors.map((c) => ({ r: c[0], g: c[1], b: c[2], a: c[3] / 255 }));
    const below = spec.clear_below ? CLEAR : colours[0];
    const above = spec.clear_above ? CLEAR : colours[colours.length - 1];
    return { edges, n, colour: (k) => (k < 0 ? below : k >= n ? above : colours[k]) };
  }

  /** Which step v is in: -1 below the first edge, n at or above the last. */
  function bandOf(edges, v) {
    if (v < edges[0]) return -1;
    let lo = 0;
    let hi = edges.length - 1;
    if (v >= edges[hi]) return hi;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (v >= edges[mid]) lo = mid;
      else hi = mid;
    }
    return lo;
  }

  /** a and b mixed, a share t of b, into out. Premultiplied, so a clear
      side thins the colour out rather than darkening it. */
  function mix(a, b, t, out) {
    const wa = a.a * (1 - t);
    const wb = b.a * t;
    out.a = wa + wb;
    if (out.a > 0) {
      out.r = (a.r * wa + b.r * wb) / out.a;
      out.g = (a.g * wa + b.g * wb) / out.a;
      out.b = (a.b * wa + b.b * wb) / out.a;
    }
    return out;
  }

  /** How much V changes per screen pixel at i (from its four neighbours;
      one with no value, or off the screen, counts as v itself). It runs for
      every pixel of every layer, so no Math.hypot (slow) and no closures:
      w - w === 0 is false for NaN and for undefined alike. */
  function gradientAt(V, i, width) {
    const v = V[i];
    let e = V[i + 1];
    let w = V[i - 1];
    let s = V[i + width];
    let n = V[i - width];
    if (!(e - e === 0)) e = v;
    if (!(w - w === 0)) w = v;
    if (!(s - s === 0)) s = v;
    if (!(n - n === 0)) n = v;
    const gx = (e - w) / 2;
    const gy = (s - n) / 2;
    return Math.sqrt(gx * gx + gy * gy) || 1e-12;
  }

  /** The band set's colour at screen pixel i of the values V (their steps
      in K, screenBands), its edge anti-aliased (see above); null where there
      is no value. */
  function steppedColour(V, K, i, width, set, out) {
    const k = K[i];
    if (k === NO_VALUE) return null;
    const own = set.colour(k);
    // All four neighbours in its own step (or without a value): no edge
    // within half a pixel, so no gradient needed. (Were one within half a
    // pixel, the neighbour across it along the steeper axis, at least 0.71
    // pixel off along the gradient, would be in the next step.) Most pixels
    // end here: it is what keeps playing quick.
    const e = K[i + 1];
    const w = K[i - 1];
    const s = K[i + width];
    const n = K[i - width];
    if ((e === k || !(e > NO_VALUE)) && (w === k || !(w > NO_VALUE)) && (s === k || !(s > NO_VALUE)) && (n === k || !(n > NO_VALUE))) {
      return own;
    }
    const v = V[i];
    const g = gradientAt(V, i, width);
    const down = k >= 0 ? (v - set.edges[k]) / g : Infinity; // pixels to the edge below
    const up = k < set.n ? (set.edges[k + 1] - v) / g : Infinity; // and above
    if (down < 0.5 && down <= up) return mix(set.colour(k - 1), own, 0.5 + down, out);
    if (up < 0.5) return mix(set.colour(k + 1), own, 0.5 + up, out);
    return own;
  }

  /** Lay colour c over the colour so far (px; straight alpha 0..1). */
  function over(px, c) {
    if (!c || !(c.a > 0)) return;
    const total = c.a + px.a * (1 - c.a);
    const keep = (px.a * (1 - c.a)) / total;
    const add = c.a / total;
    px.r = c.r * add + px.r * keep;
    px.g = c.g * add + px.g * keep;
    px.b = c.b * add + px.b * keep;
    px.a = total;
  }

  const packed = (px) => (px.a > 0.002 ? pack(px.r | 0, px.g | 0, px.b | 0, Math.min(255, (px.a * 255) | 0)) : 0);

  /** By day the map is light: white cloud would vanish on it. */
  const isDay = () => document.documentElement.getAttribute('data-theme') === 'light';

  // One buffer per role, kept between paints: a value per screen pixel.
  const buffers = new Map();

  /** A layer's value at every screen pixel the field covers (NaN elsewhere). */
  function screenValues(field, name, screen, slot) {
    const size = screen.width * screen.height;
    let V = buffers.get(slot);
    if (!V || V.length !== size) {
      V = new Float32Array(size);
      buffers.set(slot, V);
    }
    V.fill(NaN);
    // sampler() inlined, with each column's grid cell and fraction worked
    // out once per paint (screen.c0, screen.tc), not once per pixel and layer.
    const data = field.layers[name];
    const nx = field.nx;
    const ny = field.ny;
    const { c0: cells, tc: fracs } = screen;
    for (let y = screen.y0; y <= screen.y1; y++) {
      const fr = screen.rows[y];
      const r0 = Math.min(ny - 2, Math.floor(fr));
      const tr = fr - r0;
      const base = r0 * nx;
      const line = y * screen.width;
      for (let x = screen.x0; x <= screen.x1; x++) {
        const tc = fracs[x];
        const i = base + cells[x];
        const v00 = data[i];
        const v01 = data[i + 1];
        const v10 = data[i + nx];
        const v11 = data[i + nx + 1];
        const w00 = (1 - tr) * (1 - tc);
        const w01 = (1 - tr) * tc;
        const w10 = tr * (1 - tc);
        const w11 = tr * tc;
        if (v00 === v00 && v01 === v01 && v10 === v10 && v11 === v11) {
          V[line + x] = v00 * w00 + v01 * w01 + v10 * w10 + v11 * w11;
          continue;
        }
        let sum = 0;
        let weight = 0;
        if (v00 === v00) { sum += v00 * w00; weight += w00; }
        if (v01 === v01) { sum += v01 * w01; weight += w01; }
        if (v10 === v10) { sum += v10 * w10; weight += w10; }
        if (v11 === v11) { sum += v11 * w11; weight += w11; }
        V[line + x] = weight > 0.5 ? sum / weight : NaN;
      }
    }
    return V;
  }

  const NO_VALUE = -32768; // a pixel without a value, in a step buffer

  /** Every pixel's step in the band set (bandOf), NO_VALUE where there is
      no value: worked out once, read by the pixel and its four neighbours. */
  function screenBands(V, set, screen, slot) {
    let K = buffers.get(slot);
    if (!K || K.length !== V.length) {
      K = new Int16Array(V.length);
      buffers.set(slot, K);
    }
    K.fill(NO_VALUE);
    for (let y = screen.y0; y <= screen.y1; y++) {
      const line = y * screen.width;
      for (let x = screen.x0; x <= screen.x1; x++) {
        const v = V[line + x];
        if (v === v) K[line + x] = bandOf(set.edges, v);
      }
    }
    return K;
  }

  /** One field in steps: (px, i) lays its colour at pixel i over px. */
  function steppedPainter(field, name, spec, screen, slot) {
    const V = screenValues(field, name, screen, slot);
    const set = bandSet(spec);
    const K = screenBands(V, set, screen, `${slot}:steps`);
    const out = { r: 0, g: 0, b: 0, a: 0 };
    return (px, i) => over(px, steppedColour(V, K, i, screen.width, set, out));
  }

  /** Rain in its steps, snow in its own (pink to purple) where at least
      half of it is snow (app/mapping/maps.py snow_part). The line between the two
      is anti-aliased like any edge: across the snow's share passing 0.5. */
  function paintPrecip(field, spec, screen) {
    const P = screenValues(field, spec.layer, screen, 'precip');
    const share = screenValues(field, spec.snow, screen, 'share');
    for (let i = 0; i < share.length; i++) share[i] = P[i] > 0.02 ? share[i] / P[i] : 0;
    const rain = bandSet(spec.bands);
    const snow = bandSet(spec.snowBands);
    const rainSteps = screenBands(P, rain, screen, 'precip:rain');
    const snowSteps = screenBands(P, snow, screen, 'precip:snow');
    const width = screen.width;
    const outRain = { r: 0, g: 0, b: 0, a: 0 };
    const outSnow = { r: 0, g: 0, b: 0, a: 0 };
    const out = { r: 0, g: 0, b: 0, a: 0 };
    return (px, i) => {
      const wet = steppedColour(P, rainSteps, i, width, rain, outRain);
      // Dry (rain and snow start at the same edge): nothing more to do here.
      if (!wet || !(wet.a > 0)) return;
      // All rain or all snow: no rain/snow line within a pixel (the share
      // changes by at most 0.71 a pixel, so 0 and 1 are never on it).
      const s = share[i];
      if (s <= 0) return over(px, wet);
      const white = steppedColour(P, snowSteps, i, width, snow, outSnow);
      if (s >= 1) return over(px, white);
      const t = Math.max(0, Math.min(1, 0.5 + (s - 0.5) / gradientAt(share, i, width)));
      over(px, t <= 0 ? wet : t >= 1 ? white : mix(wet, white, t, out));
    };
  }

  /** What a field's colours are made of, bottom first: for both painters,
      the one here and the graphics chip's (fieldgl.js). */
  function planOf(field) {
    const paint = field.header.paint;
    const paper = paperColour(paint.paper);
    return { paper: paper && [paper.r, paper.g, paper.b], layers: layersOf(paint) };
  }

  function layersOf(paint) {
    if (paint.type === 'bands') return [{ layer: 'value', bands: paint }];
    if (paint.type === 'clouds') {
      return [{ layer: 'cloud', bands: isDay() ? paint.cloud.day : paint.cloud.night }, { layer: 'rain', bands: paint.rain }];
    }
    // High first, so the lowest is on top.
    if (paint.type === 'layers') return paint.layers.map((l) => ({ layer: l.layer, bands: l }));
    if (paint.type === 'overview') {
      // The ground is the 2 m temperature in 2 °C steps, saturated, no lines
      // (850 hPa lost the A/B "ov-temp", 2026-12-13); clouds from 1/8.
      const { temperature, clouds, precip } = paint;
      return [
        { layer: temperature.layer, bands: temperature },
        { layer: clouds.layer, bands: clouds },
        { layer: precip.layer, bands: precip.rain, snow: precip.snow, snowBands: precip.snow_bands },
      ];
    }
    return [];
  }

  /** The painters of a plan's layers, bottom first. */
  const paintersFor = (field, plan, screen) => plan.layers.map((l) => (
    l.snow ? paintPrecip(field, l, screen) : steppedPainter(field, l.layer, l.bands, screen, l.layer)
  ));

  /** Paint the colours into a canvas of the container's size; true when the
      graphics chip did it. */
  function paintField(field, project, width, height, ctx) {
    const [south, west, north, east] = field.bbox;
    const ny = field.ny;
    const nx = field.nx;
    // Grid position of every column and row of the screen.
    const cols = new Float32Array(width);
    const rows = new Float32Array(height);
    for (let x = 0; x < width; x++) cols[x] = ((project.lon(x + 0.5) - west) / (east - west)) * (nx - 1);
    for (let y = 0; y < height; y++) rows[y] = ((north - project.lat(y + 0.5)) / (north - south)) * (ny - 1);
    const plan = planOf(field);
    if (window.FW_FIELDGL && FW_FIELDGL.paint(ctx, field, plan, { width, height, rows, cols })) return true;
    const image = ctx.createImageData(width, height);
    paintHere(field, plan, rows, cols, image);
    ctx.putImageData(image, 0, 0);
    return false;
  }

  /** The same without the graphics chip (docs/adr/0003). */
  function paintHere(field, plan, rows, cols, image) {
    const { nx, ny } = field;
    const { width, height } = image;
    const out = new Uint32Array(image.data.buffer);
    let x0 = 0;
    while (x0 < width && cols[x0] < 0) x0++;
    let x1 = width - 1;
    while (x1 >= 0 && cols[x1] > nx - 1) x1--;
    let y0 = 0;
    while (y0 < height && rows[y0] < 0) y0++;
    let y1 = height - 1;
    while (y1 >= 0 && rows[y1] > ny - 1) y1--;
    if (x1 < x0 || y1 < y0) return;
    // Each screen column's grid cell and its fraction across it (screenValues).
    const c0 = new Int32Array(width);
    const tc = new Float32Array(width);
    for (let x = x0; x <= x1; x++) {
      c0[x] = Math.min(nx - 2, Math.floor(cols[x]));
      tc[x] = cols[x] - c0[x];
    }
    const screen = { rows, cols, c0, tc, x0, x1, y0, y1, width, height };
    const painters = paintersFor(field, plan, screen);
    // A chart on paper (the overview): the whole view white first, by day
    // and by night, the layers over it; coasts and borders come on top.
    const paper = plan.paper && { r: plan.paper[0], g: plan.paper[1], b: plan.paper[2] };
    if (paper) out.fill(pack(paper.r, paper.g, paper.b, 255));
    const px = { r: 0, g: 0, b: 0, a: 0 };
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        const i = y * width + x;
        if (paper) { px.r = paper.r; px.g = paper.g; px.b = paper.b; px.a = 1; } else { px.r = 0; px.g = 0; px.b = 0; px.a = 0; }
        for (const paintOne of painters) paintOne(px, i);
        out[i] = packed(px);
      }
    }
  }

  /** "#rrggbb" -> {r, g, b}, or null for no paper. */
  function paperColour(hex) {
    if (!hex || !/^#[0-9a-f]{6}$/i.test(hex)) return null;
    const n = parseInt(hex.slice(1), 16);
    return { r: n >> 16, g: (n >> 8) & 255, b: n & 255 };
  }

  /* ------------------------------------------------------------ contours */

  /** Marching squares over the visible part of a field's layer (the old
      single set: 'lines'), on a grid `fine` times the model's: segments in
      screen pixels, per level index. */
  function traceContours(field, project, width, height, layer, levels) {
    if (!levels || !field.layers[layer]) return [];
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
    const at = sampler(field, layer);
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

  /** Marching squares gives a line as loose pieces, one per grid cell.
      Joined where they meet (two neighbouring cells compute the same
      crossing on their shared side), the line is drawn as one: a dash
      pattern runs along it instead of restarting on every short piece, and
      its bends are joins, not overlapping caps. -> [[x, y], ...] lists. */
  function chain(segs) {
    const key = (p) => `${Math.round(p[0] * 16)},${Math.round(p[1] * 16)}`;
    const count = segs.length / 2;
    const ends = new Map(); // point -> the pieces that end there
    for (let s = 0; s < count; s++) {
      for (const p of [segs[2 * s], segs[2 * s + 1]]) {
        const k = key(p);
        if (!ends.has(k)) ends.set(k, []);
        ends.get(k).push(s);
      }
    }
    const used = new Uint8Array(count);
    // From a tip, take the unused piece that ends there and step to its far end.
    const grow = (tip, out) => {
      for (;;) {
        const next = (ends.get(key(tip)) || []).find((t) => !used[t]);
        if (next === undefined) return;
        used[next] = 1;
        const a = segs[2 * next];
        tip = key(a) === key(tip) ? segs[2 * next + 1] : a;
        out.push(tip);
      }
    };
    const lines = [];
    for (let s = 0; s < count; s++) {
      if (used[s]) continue;
      used[s] = 1;
      const ahead = [segs[2 * s], segs[2 * s + 1]];
      const behind = [];
      grow(ahead[1], ahead);
      grow(ahead[0], behind);
      lines.push(behind.reverse().concat(ahead));
    }
    return lines;
  }

  function labelText(level, spec, unitF) {
    let value = level;
    if (spec.temperature && unitF) value = (value * 9) / 5 + 32;
    const rounded = Math.round(value);
    return Math.abs(value - rounded) < 0.05 ? String(rounded) : value.toFixed(1).replace(/\.0$/, '');
  }

  /** Where the labels go: along the labelled lines (every `every`-th
      level), one per `cell`-pixel square, the point nearest the square's
      middle, never the same value twice side by side. */
  function labelSpots(traced, every, cell, width, height) {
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
    const taken = [];
    for (const spot of best.values()) {
      if (taken.some((t) => t.line.level === spot.line.level && (t.x - spot.x) ** 2 + (t.y - spot.y) ** 2 < (cell * 0.9) ** 2)) continue;
      taken.push(spot);
    }
    return taken;
  }

  /** A label written along its line, with a halo so it reads on any colour. */
  function labelAt(ctx, spot, text, ink, halo, haloWidth) {
    ctx.save();
    ctx.translate(spot.x, spot.y);
    ctx.rotate(spot.angle);
    ctx.lineWidth = haloWidth;
    ctx.strokeStyle = halo;
    ctx.strokeText(text, 0, 0);
    ctx.fillStyle = ink;
    ctx.fillText(text, 0, 0);
    ctx.restore();
  }

  /** The single set of lines of most maps: dark, thicker every few. */
  function drawContours(ctx, traced, spec, unitF, width, height) {
    const every = Math.max(1, spec.label_every || 2);
    const emphasise = spec.emphasise;
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    for (const line of traced) {
      const major = line.index % every === 0;
      const strong = emphasise !== null && emphasise !== undefined && Math.abs(line.level - emphasise) < 1e-9;
      ctx.beginPath();
      for (const points of chain(line.segs)) {
        ctx.moveTo(points[0][0], points[0][1]);
        for (let k = 1; k < points.length; k++) ctx.lineTo(points[k][0], points[k][1]);
      }
      ctx.strokeStyle = 'rgba(24, 28, 38, 0.82)';
      ctx.lineWidth = strong ? 2.6 : major ? 1.5 : 0.8;
      ctx.stroke();
    }
    ctx.font = '700 12px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (const spot of labelSpots(traced, every, 170, width, height)) {
      labelAt(ctx, spot, labelText(spot.line.level, spec, unitF), 'rgb(24, 28, 38)', 'rgba(255, 255, 255, 0.92)', 3.5);
    }
  }

  /** One of several sets of lines (2026-12-13, the overview): its own ink,
      width, dashes and halo, every level the same, labels along the line,
      set.label_cell pixels apart. set: {layer, levels, label_every,
      label_cell, ink, halo, halo_width, width, dash, text, text_halo}
      (app/mapping/maps.py OVERVIEW_LINES). */
  function drawIsolines(ctx, traced, set, width, height) {
    if (!traced.length) return;
    ctx.lineJoin = 'round';
    ctx.lineCap = set.dash ? 'butt' : 'round';
    ctx.beginPath();
    for (const line of traced) {
      for (const points of chain(line.segs)) {
        ctx.moveTo(points[0][0], points[0][1]);
        for (let k = 1; k < points.length; k++) ctx.lineTo(points[k][0], points[k][1]);
      }
    }
    ctx.setLineDash(set.dash || []);
    if (set.halo) {
      ctx.strokeStyle = set.halo;
      ctx.lineWidth = set.width + (set.halo_width || 1.6);
      ctx.stroke();
    }
    ctx.strokeStyle = set.ink;
    ctx.lineWidth = set.width;
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = '700 11px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (const spot of labelSpots(traced, Math.max(1, set.label_every || 1), set.label_cell || 300, width, height)) {
      labelAt(ctx, spot, String(Math.round(spot.line.level)), set.text, set.text_halo, 3);
    }
  }

  /** The highs and lows (app/mapping/maps.py pressure_centres finds them): a big
      letter on the centre, its pressure under it. H blue, L red; a reader in
      German gets T (Tief) for a low, as German charts write it. */
  function drawPressureCentres(ctx, field, project, width, height) {
    const centres = field.header.centres || [];
    if (!centres.length) return;
    const colours = field.header.centre_colours || {};
    const size = field.header.centre_size || 34;
    const under = 6 + size / 2; // from the letter's middle to the number's
    const german = window.EFW_I18N && EFW_I18N.getLang && EFW_I18N.getLang() === 'de';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)';
    for (const centre of centres) {
      const x = project.x(centre.lon);
      const y = project.y(centre.lat);
      if (x < -30 || y < -30 || x > width + 30 || y > height + 30) continue;
      ctx.fillStyle = colours[centre.type] || '#000';
      ctx.font = `800 ${size}px system-ui, sans-serif`;
      ctx.lineWidth = 5;
      const letter = centre.type === 'L' && german ? 'T' : centre.type;
      ctx.strokeText(letter, x, y);
      ctx.fillText(letter, x, y);
      ctx.font = '700 12px system-ui, sans-serif';
      ctx.lineWidth = 3.5;
      ctx.strokeText(String(centre.hpa), x, y + under);
      ctx.fillText(String(centre.hpa), x, y + under);
    }
  }

  /* ------------------------------------------------------------ arrows */

  /** The wind at a screen pixel, for the arrows and the moving lines
      (windlines.js): (x, y, out) puts m/s to the east and to the north into
      out, false where neither is drawn. Null for a map without wind. */
  function windOn(field, project) {
    if (!field || !field.layers.u || !field.layers.v) return null;
    const [south, west, north, east] = field.bbox;
    const u = sampler(field, 'u');
    const v = sampler(field, 'v');
    // A map that leaves its lowest step clear (the jet stream) shows the wind
    // only where it draws colour.
    const paint = field.header.paint;
    const floor = paint.type === 'bands' && paint.clear_below ? paint.edges[0] : 0;
    return (x, y, out) => {
      const fr = ((north - project.lat(y)) / (north - south)) * (field.ny - 1);
      const fc = ((project.lon(x) - west) / (east - west)) * (field.nx - 1);
      out[0] = u(fr, fc);
      out[1] = v(fr, fc);
      const speed = Math.hypot(out[0], out[1]);
      return speed >= 0.5 && speed * 3.6 >= floor; // calm: a direction would be noise
    };
  }

  function drawArrows(ctx, field, project, width, height) {
    const wind = windOn(field, project);
    if (!wind) return;
    const at = [0, 0];
    const spacing = 56;
    ctx.lineCap = 'round';
    const strokes = [];
    for (let py = spacing / 2; py < height; py += spacing) {
      for (let px = spacing / 2; px < width; px += spacing) {
        if (!wind(px, py, at)) continue;
        const [ue, vn] = at;
        const speed = Math.hypot(ue, vn);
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
    ground.redraw.add(redraw); // several maps on a page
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
    const flow = window.FW_WINDLINES ? canvasIn(pane(map, 'fwflow', 365)) : null;
    const lines = flow && FW_WINDLINES.create(flow);
    const canvases = [land, colours, ink, flow].filter(Boolean);
    let field = null;
    let wanted = '';
    let frame = 0;
    let topLeft = null;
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
      if (moving || !map.getPane('mapPane')) return; // or the map is gone: another event
      const { width, height, dpr } = place();
      if (!width || !height) return;
      const project = projector(map);
      const zoom = map.getZoom();
      drawnZoom = zoom;
      const cctx = colours.getContext('2d');
      if (field) {
        paintField(field, project, width, height, cctx);
      } else {
        cctx.clearRect(0, 0, width, height);
      }
      const ctx = ink.getContext('2d');
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const sets = groundHere(zoom);
      if (land) {
        const lctx = land.getContext('2d');
        lctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        lctx.clearRect(0, 0, width, height);
        drawLand(lctx, sets, project, themeColours());
      }
      drawInk(ctx, sets, project, zoom, width, height);
      if (!lines) return;
      const wind = windOn(field, project);
      if (wind) lines.show(wind, width, height, dpr);
      else lines.stop();
    }

    function groundHere(zoom) {
      const b = map.getBounds();
      const view = { west: b.getWest(), east: b.getEast(), south: b.getSouth(), north: b.getNorth() };
      return opts.ground || land ? groundFor(zoom, view, schedule) : [];
    }

    /** Everything over the colours: borders, lines, arrows. */
    function drawInk(ctx, sets, project, zoom, width, height) {
      if (opts.ground) drawGround(ctx, sets, project, zoom);
      if (field) {
        const spec = field.header.contours;
        if (opts.lines && spec) {
          drawContours(ctx, traceContours(field, project, width, height, 'lines', spec.levels), spec, opts.unitF, width, height);
        }
        if (opts.lines && field.header.isolines) {
          for (const set of field.header.isolines) {
            drawIsolines(ctx, traceContours(field, project, width, height, set.layer, set.levels), set, width, height);
          }
          drawPressureCentres(ctx, field, project, width, height);
        }
        drawArrows(ctx, field, project, width, height);
      }
    }

    /** What is on show as a picture of its own (2026-12-31), its lines and
        numbers drawn afresh at `scale`, whatever the screen has. */
    function picture(scale) {
      draw();
      const { x: width, y: height } = map.getSize();
      const project = projector(map);
      const zoom = map.getZoom();
      const sets = groundHere(zoom);
      const paper = document.createElement('canvas');
      paper.width = Math.round(width * scale);
      paper.height = Math.round(height * scale);
      const ctx = paper.getContext('2d');
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      const ground = themeColours();
      ctx.fillStyle = ground.water;
      ctx.fillRect(0, 0, width, height);
      if (land) drawLand(ctx, sets, project, ground);
      ctx.drawImage(colours, 0, 0, width, height);
      drawInk(ctx, sets, project, zoom, width, height);
      return paper;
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

    map.on('movestart zoomstart', () => {
      moving = true;
      if (lines) lines.stop();
    });
    map.on('moveend', () => {
      moving = false;
      schedule();
    });
    map.on('zoomend resize viewreset', schedule);
    // Day and night paint clouds in different tones (2026-12-13).
    window.addEventListener('fw-theme', schedule);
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
      if (kind === 'overview') return overviewText(field, fr, fc);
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
    /** "6 °C, 7/8, 0.4 mm/h snow, 1013 hPa": what the overview shows there. */
    function overviewText(field, fr, fc) {
      const paint = field.header.paint;
      const words = (key, fallback) => {
        const text = window.EFW_I18N ? EFW_I18N.T(key) : key;
        return text === key ? fallback : text;
      };
      const t = sampler(field, 't2m')(fr, fc);
      if (t !== t) return '';
      const parts = [opts.unitF ? `${Math.round((t * 9) / 5 + 32)} °F` : `${Math.round(t)} °C`];
      const cloud = sampler(field, 'cloud')(fr, fc);
      if (cloud === cloud) parts.push(`${Math.ceil(Math.max(0, cloud) / 12.5 - 1e-9)}/8`);
      const mm = sampler(field, 'precip')(fr, fc);
      if (mm === mm && mm >= paint.precip.rain.edges[0]) {
        const snowy = sampler(field, 'snow')(fr, fc) / mm > 0.5;
        const amount = window.EFW_I18N ? `${EFW_I18N.rain(mm)}/h` : `${mm.toFixed(1)} mm/h`;
        parts.push(`${amount} ${snowy ? words('maps.readout.snow', 'snow') : words('maps.readout.rain', 'rain')}`);
      }
      const p = sampler(field, 'pmsl')(fr, fc);
      if (p === p) parts.push(`${Math.round(p)} hPa`);
      return parts.join(', ');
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

    // The map is gone (a tab closed, another event): nothing draws on it again.
    map.on('unload', () => {
      ground.redraw.delete(schedule);
      if (lines) lines.remove();
      window.removeEventListener('fw-theme', schedule);
    });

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
      picture,
    };
  }

  /* ------------------------------------------------------------ full screen */

  /**
   * A button in the map's corner that gives the whole card the screen: the
   * picker on top, the map in the middle, the hours below. The browser's own
   * full screen where it has one for any element (not iPhone Safari), the
   * window otherwise. Esc or the button again leaves it. The wheel zooms
   * while it is full; on the page it scrolls the page. Several maps can share
   * a card (the desk's side by side): each has the button, all go along.
   * words: { enter(), leave(), home() -> the view on the way in and out }
   */
  function fullScreen(map, card, words) {
    if (!card) return null;
    const isFull = () => card.classList.contains('is-full');
    let button = null;
    const Control = L.Control.extend({
      onAdd() {
        button = L.DomUtil.create('button', 'fw-full-btn');
        button.type = 'button';
        button.innerHTML = '<span aria-hidden="true">⛶</span>';
        L.DomEvent.disableClickPropagation(button);
        L.DomEvent.on(button, 'click', () => toggle(!isFull()));
        label();
        return button;
      },
    });
    function label() {
      if (!button) return;
      const text = isFull() ? words.leave() : words.enter();
      button.title = text;
      button.setAttribute('aria-label', text);
      button.setAttribute('aria-pressed', String(isFull()));
    }
    function settle() {
      if (!map.getPane('mapPane')) return; // closed in the meantime
      map.invalidateSize();
      if (words.home) words.home();
    }
    function toggle(on) {
      if (on === isFull()) return;
      card.classList.toggle('is-full', on);
      document.documentElement.classList.toggle('fw-map-full', on);
      const native = document.fullscreenElement;
      if (on && card.requestFullscreen && !native) {
        card.requestFullscreen().catch(() => {}); // the window will do
      } else if (!on && native === card) {
        document.exitFullscreen().catch(() => {});
      }
      card.dispatchEvent(new Event('fw-full'));
    }
    function wheel() {
      if (isFull()) map.scrollWheelZoom.enable();
      else map.scrollWheelZoom.disable();
    }
    const heard = [
      [card, 'fw-full', () => {
        wheel();
        label();
        requestAnimationFrame(settle);
      }],
      [document, 'fullscreenchange', () => {
        // Left with the browser's own Esc or gesture: follow it.
        if (isFull() && document.fullscreenElement !== card) toggle(false);
        else requestAnimationFrame(settle);
      }],
      [document, 'keydown', (event) => {
        if (event.key === 'Escape') toggle(false);
      }],
    ];
    for (const [where, what, run] of heard) where.addEventListener(what, run);
    map.on('unload', () => {
      for (const [where, what, run] of heard) where.removeEventListener(what, run);
    });
    map.addControl(new Control({ position: 'topright' }));
    wheel();
    return { toggle, isFull };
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

  window.FW_FIELD = { create, decode, paintField, load, steps, fullScreen, watermark, place };
})();
