/* The colours of a model map, painted by the graphics chip (2027-01-01,
   docs/adr/0003-maps-painted-by-the-graphics-chip.md).

   The same picture as paintField in fieldlayer.js, worked out by a WebGL 2
   shader: the value at each screen pixel between four grid cells, its step, and
   a one-pixel smooth edge between two steps. Change one painter and change the
   other: tests/test_field_painters.py compares them.

   FW_FIELDGL.paint(ctx, field, plan, screen) -> true when it is done
     ctx     the 2D context of the map's canvas, which gets the picture
     plan    { paper: [r, g, b] or null, layers } from fieldlayer.js planOf,
             bottom first: { layer, bands } or, for rain that turns to snow,
             { layer, bands, snow, snowBands }
     screen  { width, height, rows, cols }: the grid row and column of each
             pixel row and column
   false: no usable graphics chip, or it failed; the page paints for itself.
   FW_FIELDGL.allowSlow: also without a real chip (the test).

   One hidden canvas serves all maps of a page: browsers allow only a few
   WebGL contexts. ES2018. */
window.FW_FIELDGL = (function () {
  'use strict';

  const NONE = '-9e9'; // no value: NaN is not reliable in a shader
  const KEPT = 24; // fields whose numbers stay on the chip
  const me = { paint, allowSlow: false };

  let gl = null;
  let off = false; // it does not work here: never again on this page
  let programs = new Map();
  let numbers = new Map(); // field -> { layer: texture }
  let axes = null; // the textures of rows and cols

  function start() {
    const canvas = document.createElement('canvas');
    gl = canvas.getContext('webgl2', { antialias: false, depth: false, failIfMajorPerformanceCaveat: !me.allowSlow });
    if (!gl) return false;
    canvas.addEventListener('webglcontextlost', () => { off = true; });
    axes = [gl.createTexture(), gl.createTexture()];
    return true;
  }

  const VERTEX = `#version 300 es
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2. - 1., 0, 1); }`;

  const COMMON = `
struct Spot { float v, e, w, s, n; }; // the value at a pixel and its four neighbours
ivec2 P;
float one(sampler2D t, ivec2 q) {
  if (q.x < 0 || q.y < 0 || q.x >= int(size.x) || q.y >= int(size.y)) return NONE;
  float r = texelFetch(rows, ivec2(q.y, 0), 0).r, c = texelFetch(cols, ivec2(q.x, 0), 0).r;
  if (r < 0. || c < 0. || r > grid.y - 1. || c > grid.x - 1.) return NONE;
  ivec2 a = min(ivec2(c, r), ivec2(grid) - 2);
  vec2 f = vec2(c, r) - vec2(a);
  vec4 v = vec4(texelFetch(t, a, 0).r, texelFetch(t, a + ivec2(1, 0), 0).r, texelFetch(t, a + ivec2(0, 1), 0).r, texelFetch(t, a + ivec2(1, 1), 0).r);
  vec4 has = vec4(greaterThan(v, vec4(-1e9)));
  vec4 k = vec4((1. - f.y) * (1. - f.x), (1. - f.y) * f.x, f.y * (1. - f.x), f.y * f.x) * has;
  float weight = k.x + k.y + k.z + k.w;
  return weight > .5 ? dot(v * has, k) / weight : NONE;
}
float or(float a, float v) { return a > -1e9 ? a : v; }
Spot around(sampler2D t) {
  Spot r;
  r.v = one(t, P);
  r.e = or(one(t, P + ivec2(1, 0)), r.v);
  r.w = or(one(t, P - ivec2(1, 0)), r.v);
  r.s = or(one(t, P + ivec2(0, 1)), r.v);
  r.n = or(one(t, P - ivec2(0, 1)), r.v);
  return r;
}
float grad(Spot r) { return max(length(vec2(r.e - r.w, r.s - r.n) * .5), 1e-12); }
vec4 mixed(vec4 a, vec4 b, float t) {
  float x = a.a * (1. - t), y = b.a * t, s = x + y;
  return s > 0. ? vec4((a.rgb * x + b.rgb * y) / s, s) : vec4(0);
}
vec4 over(vec4 p, vec4 c) {
  if (c.a <= 0.) return p;
  float t = c.a + p.a * (1. - c.a);
  return vec4((c.rgb * c.a + p.rgb * p.a * (1. - c.a)) / t, t);
}
float part(float snow, float all) { return all > .02 ? snow / all : 0.; }`;

  /** steppedColour of fieldlayer.js for band set `id`. Its colours: [0] below
      the first edge, [k + 1] step k, [n + 1] above the last. */
  const stepped = (id, n) => `
uniform float edge${id}[${n + 1}];
uniform vec4 colour${id}[${n + 2}];
vec4 step${id}(Spot r) {
  if (r.v <= -1e9) return vec4(0);
  int lo = 0, hi = ${n + 1};
  while (lo < hi) { int m = (lo + hi) >> 1; if (r.v >= edge${id}[m]) lo = m + 1; else hi = m; }
  int k = lo - 1;
  vec4 own = colour${id}[k + 1];
  float g = grad(r);
  float down = k >= 0 ? (r.v - edge${id}[k]) / g : 1e9, up = k < ${n} ? (edge${id}[k + 1] - r.v) / g : 1e9;
  if (down < .5 && down <= up) return mixed(colour${id}[k], own, .5 + down);
  if (up < .5) return mixed(colour${id}[k + 2], own, .5 + up);
  return own;
}`;

  const count = (bands) => bands.edges.length - 1;

  function shader(layers) {
    const sets = [];
    const body = [];
    let t = 0;
    layers.forEach((l, j) => {
      sets.push(stepped(`A${j}`, count(l.bands)));
      if (!l.snow) {
        body.push(`p = over(p, stepA${j}(around(field[${t++}])));`);
        return;
      }
      sets.push(stepped(`B${j}`, count(l.snowBands)));
      body.push(`{
  Spot r = around(field[${t++}]);
  Spot s = around(field[${t++}]);
  vec4 wet = stepA${j}(r);
  if (wet.a > 0.) {
    s = Spot(part(s.v, r.v), part(s.e, r.e), part(s.w, r.w), part(s.s, r.s), part(s.n, r.n));
    float snowy = s.v <= 0. ? 0. : s.v >= 1. ? 1. : clamp(.5 + (s.v - .5) / grad(s), 0., 1.);
    p = over(p, snowy <= 0. ? wet : mixed(wet, stepB${j}(r), snowy));
  }
}`);
    });
    return `#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
#define NONE ${NONE}
uniform sampler2D rows, cols, field[${t}];
uniform vec2 size, grid;
uniform vec4 paper;
out vec4 result;
${COMMON}
${sets.join('\n')}
void main() {
  P = ivec2(gl_FragCoord.x, size.y - gl_FragCoord.y);
  vec4 p = paper;
  ${body.join('\n  ')}
  float a = p.a > .002 ? floor(p.a * 255.) / 255. : 0.;
  result = vec4(floor(p.rgb + .002) / 255. * a, a);
}`;
  }

  function compiled(kind, source) {
    const one = gl.createShader(kind);
    gl.shaderSource(one, source);
    gl.compileShader(one);
    if (!gl.getShaderParameter(one, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(one));
    return one;
  }

  /** One program per make-up of a map: how many layers, of how many steps. */
  function programFor(layers) {
    const key = layers.map((l) => [count(l.bands), l.snow ? count(l.snowBands) : '']).join('|');
    let found = programs.get(key);
    if (found) return found;
    const program = gl.createProgram();
    gl.attachShader(program, compiled(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, compiled(gl.FRAGMENT_SHADER, shader(layers)));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    const places = new Map();
    found = {
      program,
      at(name) {
        if (!places.has(name)) places.set(name, gl.getUniformLocation(program, name));
        return places.get(name);
      },
    };
    programs.set(key, found);
    return found;
  }

  function fill(texture, width, height, values) {
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, width, height, 0, gl.RED, gl.FLOAT, values);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  }

  function textureOf(field, name) {
    const mine = numbers.get(field) || {};
    numbers.delete(field); // most recent last
    numbers.set(field, mine);
    if (!mine[name]) {
      mine[name] = gl.createTexture();
      fill(mine[name], field.nx, field.ny, field.layers[name].map((v) => (v === v ? v : Number(NONE))));
    }
    while (numbers.size > KEPT) {
      const [oldest, its] = numbers.entries().next().value;
      Object.values(its).forEach((texture) => gl.deleteTexture(texture));
      numbers.delete(oldest);
    }
    return mine[name];
  }

  function setBands(at, id, bands) {
    const clear = [0, 0, 0, 0];
    const colours = bands.colors.map((c) => [c[0], c[1], c[2], c[3] / 255]);
    const all = [bands.clear_below ? clear : colours[0], ...colours, bands.clear_above ? clear : colours[colours.length - 1]];
    gl.uniform1fv(at(`edge${id}[0]`), bands.edges);
    gl.uniform4fv(at(`colour${id}[0]`), [].concat(...all));
  }

  function draw(ctx, field, plan, screen) {
    const { width, height } = screen;
    const canvas = gl.canvas;
    // Only ever larger: the maps of a page share it.
    if (canvas.width < width) canvas.width = width;
    if (canvas.height < height) canvas.height = height;
    const { program, at } = programFor(plan.layers);
    gl.useProgram(program);
    gl.viewport(0, 0, width, height);
    gl.activeTexture(gl.TEXTURE0);
    const textures = [];
    for (const l of plan.layers) {
      textures.push(textureOf(field, l.layer));
      if (l.snow) textures.push(textureOf(field, l.snow));
    }
    gl.uniform1iv(at('field[0]'), textures.map((texture, i) => i));
    gl.uniform1i(at('rows'), textures.length);
    gl.uniform1i(at('cols'), textures.length + 1);
    fill(axes[0], height, 1, screen.rows);
    fill(axes[1], width, 1, screen.cols);
    [...textures, ...axes].forEach((texture, i) => {
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, texture);
    });
    gl.uniform2f(at('size'), width, height);
    gl.uniform2f(at('grid'), field.nx, field.ny);
    gl.uniform4fv(at('paper'), plan.paper ? [...plan.paper, 1] : [0, 0, 0, 0]);
    plan.layers.forEach((l, j) => {
      setBands(at, `A${j}`, l.bands);
      if (l.snow) setBands(at, `B${j}`, l.snowBands);
    });
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (gl.getError() || gl.isContextLost()) throw new Error('the graphics chip gave up');
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(canvas, 0, canvas.height - height, width, height, 0, 0, width, height);
  }

  function paint(ctx, field, plan, screen) {
    if (off || !plan.layers.length) return false;
    try {
      if (!gl && !start()) {
        off = true;
        return false;
      }
      draw(ctx, field, plan, screen);
      return true;
    } catch (error) {
      console.warn('map painted without the graphics chip:', error);
      off = true;
      return false;
    }
  }

  return me;
})();
