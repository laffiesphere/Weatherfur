/* Settings to a field's header: what app/mapping/maps.py does (_paint, _overview_paint,
   OVERVIEW_LINES, _line_field, smooth_km), in the page. With the site's own
   settings the header comes out as the server's (check.py). */
(function () {
  'use strict';

  /* ------------------------------------------------ settings to header */

  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const rgba = (hex, a) => `rgba(${rgb(hex).join(', ')}, ${a})`;
  const byte = (a) => Math.round(a * 255);

  /** More or less colour (1 = as it is) and lighter or darker (-0.5 to 0.5). */
  function tint([r, g, b], saturation, lightness) {
    if (saturation === 1 && lightness === 0) return [r, g, b];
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

  /* app/mapping/maps.py blur and smooth_km: three moving averages. */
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

  function smooth(values, ny, nx, bbox, km, square) {
    const [south, west, north, east] = bbox;
    const across = ((east - west) / (nx - 1)) * 111.2 * Math.cos(((south + north) / 2) * (Math.PI / 180));
    // The overview smooths over km both ways, the other maps over as many
    // cells down as across (_line_field).
    const down = square ? across : ((north - south) / (ny - 1)) * 111.2;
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

  function smoothed(field, name, km, square) {
    if (!field.raw) field.raw = Object.assign({ done: {} }, field.layers);
    const key = `${name} ${km}`;
    if (!field.raw.done[key]) field.raw.done[key] = smooth(field.raw[name], field.ny, field.nx, field.bbox, km, square);
    return field.raw.done[key];
  }

  /* ------------------------------------------------ the maps in one ramp */

  const round6 = (v) => Math.round(v * 1e6) / 1e6;

  /** The edges a map's settings ask for, or null if they make no sense:
      from, to and step, or a list as typed. */
  function edgesOf(c) {
    let out = [];
    if (typeof c.edges === 'string') out = c.edges.split(/[\s,;]+/).filter(Boolean).map(Number);
    else if (c.step > 0 && (c.to - c.from) / c.step <= 120) {
      const count = Math.round((c.to - c.from) / c.step);
      for (let i = 0; i <= count; i++) out.push(round6(c.from + i * c.step));
    }
    const fine = out.length > 1 && out.every((v, i) => Number.isFinite(v) && (!i || v > out[i - 1]));
    return fine ? out : null;
  }

  /** app/mapping/maps.py between_stored: midway between two stored values. */
  const between = (edge, step) => (step ? round6((Math.ceil(edge / step - 1e-9) - 0.5) * step) : edge);

  /** icon.ramp_lookup at the middle of step i of n. */
  function rampColour(stops, i, n) {
    const x = Math.floor(((i + 0.5) / n) * 255) / 255;
    let k = 1;
    while (k < stops.length - 1 && stops[k][0] < x) k++;
    const [a, from] = stops[k - 1];
    const [b, to] = stops[k];
    const share = Math.max(0, Math.min(1, (x - a) / (b - a)));
    return from.map((c, j) => Math.floor(c + (to[j] - c) * share + 1e-9));
  }

  function rampPaint(c, now, fixed) {
    const edges = edgesOf(c.scale) || edgesOf(now.scale);
    const n = edges.length - 1;
    const stops = [];
    for (const s of c.colours.stops) {
      for (const at of s.at) stops.push([at, tint(rgb(s.colour), c.colours.saturation, c.colours.lightness)]);
    }
    stops.sort((a, b) => a[0] - b[0]);
    const colors = [];
    for (let i = 0; i < n; i++) colors.push([...rampColour(stops, i, n), c.colours.show ? byte(c.colours.opacity) : 0]);
    return {
      type: 'bands', edges: edges.map((e) => between(e, fixed.stored_step)), shown: edges, colors,
      clear_below: fixed.clear_below, clear_above: fixed.clear_above,
    };
  }

  /** The single set of dark lines most maps have. */
  function contours(l, now, was) {
    let levels = typeof l.levels === 'string' ? edgesOf({ edges: l.levels }) || edgesOf({ edges: now.levels }) : [];
    if (typeof l.levels !== 'string') {
      for (let v = Math.ceil(l.from / l.step - 1e-9) * l.step; v <= l.to + 1e-9; v += l.step) levels.push(round6(v));
      // Another step than the site's: numbers on the round multiples.
      const round = l.step * Math.max(1, l.label_every);
      if (l.step !== now.step) while (levels.length > 1 && Math.abs(levels[0] / round - Math.round(levels[0] / round)) > 1e-6) levels.shift();
    }
    levels = levels.slice(0, 400);
    return {
      levels, label_every: l.label_every, emphasise: was.emphasise, temperature: was.temperature,
      ink: rgba(l.ink, l.alpha), text: l.ink, minor: l.thin, major: l.thick, size: l.label_size, cell: l.label_cell,
    };
  }

  /* ------------------------------------------------------- every map */

  function overviewHeader(field, c) {
    const h = field.header;
    if (!h.found) h.found = h.centres;
    h.paint = {
      type: 'overview', paper: c.paper.colour,
      temperature: temperaturePaint(c.temperature),
      clouds: cloudPaint(c.clouds),
      precip: {
        layer: 'precip', snow: 'snow',
        rain: wetBands(TUNER.rain_edges, c.precip.rain_colours, c.precip.from_mm, c.precip.show ? c.precip.rain_alpha : 0),
        snow_bands: wetBands(TUNER.snow_edges, c.precip.snow_colours, c.precip.from_mm, c.precip.show ? c.precip.snow_alpha : 0),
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
  }

  function cloudsHeader(field, c) {
    const cloud = (look) => ({ ...cloudPaint({ show: c.clouds.show, from_eighths: c.clouds.from_eighths, ...look }), layer: undefined });
    const rain = wetBands(TUNER.rain_edges, c.precip.colours, c.precip.from_mm, 1);
    const skipped = c.precip.colours.length - rain.colors.length;
    rain.colors = rain.colors.map((col, i) => [col[0], col[1], col[2],
      c.precip.show ? byte(Math.min(1, TUNER.rain_alphas[i + skipped] * c.precip.strength)) : 0]);
    field.header.paint = {
      type: 'clouds', okta_step: 12.5, rain,
      cloud: JSON.parse(JSON.stringify({ day: cloud(c.day), night: cloud(c.night) })),
    };
  }

  function layersHeader(field, c) {
    const { some, much, thin } = c.steps;
    field.header.paint = {
      type: 'layers',
      layers: ['high', 'mid', 'low'].map((name) => ({
        layer: name, edges: [some, Math.max(some + 1, much), 101],
        colors: [thin, 1].map((share) => [...rgb(c[name].colour), byte(c[name].show ? share * c[name].alpha : 0)]),
        clear_below: true, clear_above: false,
      })),
    };
  }

  /** The field's header as app/mapping/maps.py would write it for these settings.
      key: the map; all, now: every map's settings, and the site's own. */
  function apply(field, key, all, now) {
    const c = all[key];
    if (key === 'overview') overviewHeader(field, c);
    else if (key === 'clouds') cloudsHeader(field, c);
    else if (key === 'layers') layersHeader(field, c);
    else {
      const h = field.header;
      h.paint = rampPaint(c, now[key], TUNER.fixed[key]);
      if (c.lines) {
        if (!field.lines) field.lines = h.contours;
        h.contours = c.lines.show ? contours(c.lines, now[key].lines, field.lines) : null;
        field.layers.lines = smoothed(field, 'lines', c.lines.smooth_km, true);
      }
    }
    window.TUNE = { ground: ground(all.all.borders, now.all.borders), arrows: c.arrows };
  }

  window.TUNE_RESOLVE = { apply, rgb, edgesOf };
})();
