/* Settings to a field's header: what app/maps.py does for the overview
   (_overview_paint, OVERVIEW_LINES, smooth_km), in the page. With the site's
   own settings the header comes out as the server's (check.py). */
(function () {
  'use strict';

  /* ------------------------------------------------ settings to header */

  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const rgba = (hex, a) => `rgba(${rgb(hex).join(', ')}, ${a})`;
  const byte = (a) => Math.round(a * 255);

  /** More or less colour (1 = as it is) and lighter or darker (-0.5 to 0.5). */
  function tint([r, g, b], saturation, lightness) {
    const grey = 0.299 * r + 0.587 * g + 0.114 * b;
    return [r, g, b].map((c) => {
      const v = Math.max(0, Math.min(255, grey + (c - grey) * saturation));
      return lightness >= 0 ? v + (255 - v) * lightness : v * (1 + lightness);
    });
  }

  function temperaturePaint(t) {
    const edges = [];
    for (let e = Math.ceil(-24 / t.step) * t.step; e <= 36; e += t.step) edges.push(e);
    const stops = t.stops.map(([at, hex]) => [at, tint(rgb(hex), t.saturation, t.lightness)]);
    const colors = edges.slice(1).map((e, i) => {
      const middle = (e + edges[i]) / 2;
      let k = 1;
      while (k < stops.length - 1 && stops[k][0] < middle) k++;
      const [a, from] = stops[k - 1];
      const [b, to] = stops[k];
      const share = Math.max(0, Math.min(1, (middle - a) / (b - a)));
      return [...from.map((c, j) => Math.round(c + (to[j] - c) * share)), byte(t.show ? t.alpha : 0)];
    });
    return { layer: 't2m', edges, colors, clear_below: false, clear_above: false };
  }

  function cloudPaint(c) {
    // The steps stay in order whatever the sliders say.
    const from = [];
    c.from_eighths.forEach((n, i) => from.push(i ? Math.max(n, from[i - 1] + 0.01) : n));
    return {
      layer: 'cloud',
      edges: [...from.map((n) => (n - 0.5) * 12.5), 101],
      colors: c.colours.map((hex, i) => [...rgb(hex), byte(c.show ? c.alphas[i] : 0)]),
      clear_below: true, clear_above: false,
    };
  }

  /** Painted midway between the models' 0.1 mm steps (between_stored). */
  function wetBands(edges, colours, from, alpha) {
    const first = Math.max(0, edges.findIndex((e, i) => edges[i + 1] > from + 1e-9));
    const kept = [Math.max(from, edges[first]), ...edges.slice(first + 1)];
    return {
      edges: kept.map((e) => Math.round((e - 0.05) * 1e6) / 1e6),
      colors: colours.slice(first).map((hex) => [...rgb(hex), byte(alpha)]),
      clear_below: true, clear_above: false,
    };
  }

  function lineSet(layer, s, lo, hi, anchor) {
    const levels = [];
    const every = s.label_every;
    // 4 is what the site has, counted from the lowest level. Any other step
    // goes through the anchor (1000 hPa, 552 gpdm), and that line has its number.
    for (let v = s.step === 4 ? lo : anchor - Math.floor((anchor - lo) / s.step) * s.step; v <= hi; v += s.step) levels.push(v);
    if (s.step !== 4 && every > 1) while (Math.round((anchor - levels[0]) / s.step) % every) levels.shift();
    const light = rgb(s.ink).reduce((a, b) => a + b, 0) > 384;
    return {
      layer, levels, label_every: every, label_cell: s.label_cell, text_size: s.label_size,
      ink: s.ink, width: s.width, dash: s.dash ? [7, 5] : null,
      halo: s.halo_alpha > 0 ? rgba(s.halo, s.halo_alpha) : null, halo_width: s.halo_width,
      text: s.ink, text_halo: light ? 'rgba(16, 20, 28, 0.85)' : 'rgba(255, 255, 255, 0.9)',
    };
  }

  /** The base map's lines; as fieldlayer.js has them until a slider moves. */
  function ground(b, was) {
    if (JSON.stringify(b) === JSON.stringify(was)) return null;
    return FW_GROUND_STYLE.map(([name, halo, ink, width, from, dash]) => {
      if (!['coast', 'border', 'state'].includes(name)) return [name, halo, ink, width, from, dash];
      const own = Number(/([\d.]+)\)$/.exec(ink)[1]);
      return [name, halo && b.halo_alpha > 0 ? `rgba(255,255,255,${b.halo_alpha})` : null,
        rgba(b.ink, Math.min(1, (own * b.alpha) / was.alpha).toFixed(3)), (width * b.width) / was.width, from, dash];
    });
  }

  /* app/maps.py blur and smooth_km: three moving averages. */
  function box(data, ny, nx, r, rows) {
    const out = new Float64Array(data.length);
    const count = rows ? ny : nx;
    const step = rows ? nx : 1;
    for (let line = 0; line < (rows ? nx : ny); line++) {
      const base = rows ? line : line * nx;
      const at = (i) => data[base + Math.max(0, Math.min(count - 1, i)) * step];
      let sum = 0;
      for (let i = -r; i <= r; i++) sum += at(i);
      for (let i = 0; i < count; i++) {
        out[base + i * step] = sum;
        sum += at(i + r + 1) - at(i - r);
      }
    }
    return out;
  }

  function smooth(values, ny, nx, bbox, km) {
    const [south, west, north, east] = bbox;
    const down = ((north - south) / (ny - 1)) * 111.2;
    const across = ((east - west) / (nx - 1)) * 111.2 * Math.cos(((south + north) / 2) * (Math.PI / 180));
    const radius = (s) => (s >= 0.8 ? Math.max(1, Math.round(s * 0.87)) : 0);
    const ry = radius(km / down);
    const rx = radius(km / across);
    if (!ry && !rx) return values;
    let data = Float64Array.from(values, (v) => (v === v ? v : 0));
    let weight = Float64Array.from(values, (v) => (v === v ? 1 : 0));
    for (let n = 0; n < 3; n++) {
      for (const [r, rows] of [[ry, true], [rx, false]]) {
        if (!r) continue;
        data = box(data, ny, nx, r, rows);
        weight = box(weight, ny, nx, r, rows);
      }
    }
    const full = ((ry ? 2 * ry + 1 : 1) * (rx ? 2 * rx + 1 : 1)) ** 3;
    return Float32Array.from(values, (v, i) => (v === v && weight[i] / full > 0.985 ? data[i] / weight[i] : NaN));
  }

  function smoothed(field, name, km) {
    if (!field.raw) field.raw = { pmsl: field.layers.pmsl, z500: field.layers.z500, done: {} };
    const key = `${name} ${km}`;
    if (!field.raw.done[key]) field.raw.done[key] = smooth(field.raw[name], field.ny, field.nx, field.bbox, km);
    return field.raw.done[key];
  }

  /** The field's header as app/maps.py would write it for these settings. */
  function apply(field, c, now, edges) {
    const h = field.header;
    if (!h.found) h.found = h.centres;
    h.paint = {
      type: 'overview', paper: c.paper,
      temperature: temperaturePaint(c.temperature),
      clouds: cloudPaint(c.clouds),
      precip: {
        layer: 'precip', snow: 'snow',
        rain: wetBands(edges.rain, c.precip.rain_colours, c.precip.from_mm, c.precip.show ? c.precip.rain_alpha : 0),
        snow_bands: wetBands(edges.snow, c.precip.snow_colours, c.precip.from_mm, c.precip.show ? c.precip.snow_alpha : 0),
      },
    };
    field.layers.pmsl = smoothed(field, 'pmsl', c.isobars.smooth_km);
    field.layers.z500 = smoothed(field, 'z500', c.heights.smooth_km);
    h.isolines = [];
    if (c.isobars.show) h.isolines.push(lineSet('pmsl', c.isobars, 920, 1064, 1000));
    if (c.heights.show) h.isolines.push(lineSet('z500', c.heights, 468, 604, 552));
    h.centres = c.centres.show ? h.found : [];
    h.centre_colours = { H: c.centres.high, L: c.centres.low };
    h.centre_size = c.centres.size;
    window.TUNE = { ground: ground(c.borders, now.borders) };
  }

  window.TUNE_RESOLVE = { apply, rgb };
})();
