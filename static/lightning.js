/* Lightning over the rain radar (2026-12-04): the flashes of the last quarter
   of an hour as flashing points, newest strongest (2026-12-27, the owner;
   small bolts before). Which service sees the event is
   the server's to say (app/mapping/lightning.py); the pictures come straight from it.

   The services paint areas in yellows and reds, the rain's own colours, and
   their patches hid the radar under them. So their tiles are only read here:
   wherever one shows lightning, points are drawn, spread out so that they never fill the map.

   A tile is a stack of canvases: the points themselves, which always show,
   and WAVES more with only their glow. Those light up one after the other
   (style.css .lightning-tile), so the points flash out of step, a storm of
   them costs no more than a few, and nowhere do more than three flashes come
   in a second. A reader who asked for less motion sees the points stand still.

   Both services let a browser keep a tile for long (EUMETSAT: a week), and
   both answer a time they do not have yet with an older picture. So the newest
   time is read from the service first and every tile names its time exactly.

   FW_LIGHTNING.layer(map, source, onState) -> { show, hide, refresh }
   onState({ until: Date, minutes }) or onState({ failed: true }).
   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_LIGHTNING = (function () {
  'use strict';

  /* Newest first: how strongly each picture's points show. */
  const FADE = [1, 0.65, 0.4];
  /* Older than this is no longer "now", and is not shown as if it were. */
  const MAX_AGE_MS = 60 * 60 * 1000;
  const PANE = 'lightning';
  const TILE = 256;
  /* One point looked for in every CELL, and none closer than APART to another. */
  const CELLS = 16;
  const CELL = TILE / CELLS;
  const APART = 24;
  const WAVES = 5;
  const CORE = 2.2;
  const GLOW = 15; // also how far a canvas reaches over its tile, so no glow is cut

  function newestTime(xml) {
    const match = /<Dimension[^>]*name="time"[^>]*default="([^"]+)"/.exec(xml);
    const time = match ? new Date(match[1]) : null;
    return time && !Number.isNaN(time.getTime()) ? time : null;
  }

  function wmsTime(ms) {
    return new Date(ms).toISOString().replace(/\.\d+Z$/, 'Z');
  }

  /* A number for a pixel that looks random but is the same at every refresh,
     so the points do not jump about. */
  function scatter(x, y, seed) {
    let h = Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263) ^ Math.imul(seed + 1, 1274126177);
    h = Math.imul(h ^ (h >>> 13), 1103515245);
    return (h ^ (h >>> 16)) >>> 0;
  }

  /* Where one picture shows lightning: a lit pixel per cell. Any one of them
     will do, and the middle would turn a large storm into a grid. */
  function litPoints(image, seed) {
    const canvas = document.createElement('canvas');
    canvas.width = TILE;
    canvas.height = TILE;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, 0, TILE, TILE);
    const data = ctx.getImageData(0, 0, TILE, TILE).data;
    const cells = new Map();
    for (let y = 0; y < TILE; y += 1) {
      for (let x = 0; x < TILE; x += 1) {
        if (data[(y * TILE + x) * 4 + 3] < 100) continue;
        const key = Math.floor(y / CELL) * CELLS + Math.floor(x / CELL);
        const rank = scatter(x, y, seed);
        if (!cells.has(key) || rank < cells.get(key).rank) cells.set(key, { x, y, rank });
      }
    }
    return Array.from(cells.values()).sort((a, b) => a.rank - b.rank);
  }

  function drawPoint(ctx, x, y, strength) {
    ctx.globalAlpha = strength;
    ctx.beginPath();
    ctx.arc(x, y, CORE, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.fill();
  }

  function drawGlow(ctx, x, y, strength) {
    const light = ctx.createRadialGradient(x, y, 0, x, y, GLOW);
    light.addColorStop(0, '#fff');
    light.addColorStop(0.3, '#fff');
    light.addColorStop(0.42, 'rgba(130, 60, 255, 0.95)');
    light.addColorStop(1, 'rgba(91, 18, 214, 0)');
    ctx.globalAlpha = strength;
    ctx.fillStyle = light;
    ctx.fillRect(x - GLOW, y - GLOW, 2 * GLOW, 2 * GLOW);
  }

  function drawTile(tile, pictures, seed) {
    const scale = window.devicePixelRatio > 1 ? 2 : 1;
    const layers = {};
    const layerOf = (name) => {
      if (!layers[name]) {
        const canvas = document.createElement('canvas');
        canvas.width = (TILE + 2 * GLOW) * scale;
        canvas.height = (TILE + 2 * GLOW) * scale;
        canvas.className = name;
        layers[name] = canvas.getContext('2d');
        layers[name].scale(scale, scale);
        layers[name].translate(GLOW, GLOW);
        tile.append(canvas);
      }
      return layers[name];
    };
    const drawn = [];
    pictures.forEach((image, age) => {
      if (!image) return;
      for (const point of litPoints(image, seed)) {
        // One there already, or a newer flash: a storm stays readable, and so
        // does the map under it.
        if (drawn.some((other) => Math.hypot(other.x - point.x, other.y - point.y) < APART)) continue;
        drawn.push(point);
        const strength = FADE[age] || FADE[FADE.length - 1];
        const core = layerOf('core');
        core.lineWidth = 2;
        core.strokeStyle = '#5b12d6';
        core.fillStyle = '#fff';
        drawPoint(core, point.x, point.y, strength);
        drawGlow(layerOf(`glow wave-${point.rank % WAVES}`), point.x, point.y, strength);
      }
    });
  }

  /* A picture, or null when it does not come: the others still count. */
  function picture(url) {
    return new Promise((resolve) => {
      const image = new Image();
      image.crossOrigin = 'anonymous'; // both services allow it; without it the pixels are unreadable
      image.onload = () => resolve(image);
      image.onerror = () => resolve(null);
      image.src = url;
    });
  }

  const Points = L.TileLayer.WMS.extend({
    createTile(coords, done) {
      const tile = document.createElement('div');
      tile.className = 'lightning-tile';
      tile.complete = false; // what Leaflet asks an <img> tile on zooming
      const newest = this.wmsParams.time;
      const urls = this.options.times.map((time) => {
        this.wmsParams.time = time;
        return this.getTileUrl(coords);
      });
      this.wmsParams.time = newest;
      Promise.all(urls.map(picture)).then((pictures) => {
        tile.complete = true;
        try { drawTile(tile, pictures, coords.x * 31 + coords.y); } catch (e) { /* an unreadable picture: no points */ }
        done(null, tile);
      });
      return tile;
    },
  });

  function layer(map, source, onState) {
    const step = source.step_minutes * 60 * 1000;
    let points = null;
    let shown = false;
    let newest = 0;
    let asking = false;

    // Above the radar and the warnings, under the venue's marker.
    if (!map.getPane(PANE)) {
      const pane = map.createPane(PANE);
      pane.style.zIndex = 350;
      pane.style.pointerEvents = 'none';
    }

    function clear() {
      if (points) map.removeLayer(points);
      points = null;
      newest = 0;
    }

    function draw(time) {
      if (time === newest) return;
      newest = time;
      const times = [];
      for (let i = 0; i < source.frames; i += 1) times.push(wmsTime(time - i * step));
      if (points) {
        points.options.times = times;
        points.setParams({ time: times[0] });
        return;
      }
      points = new Points(source.url, {
        layers: source.layer,
        format: 'image/png',
        transparent: true,
        version: '1.3.0',
        time: times[0],
        pane: PANE,
        attribution: source.attribution,
      });
      points.options.times = times; // an option given above would end up in the address
      points.addTo(map);
    }

    function refresh() {
      if (!shown || asking) return;
      asking = true;
      fetch(source.info)
        .then((response) => {
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          return response.text();
        })
        .then((xml) => {
          if (!shown) return; // switched off meanwhile
          const time = newestTime(xml);
          if (!time || Date.now() - time.getTime() > MAX_AGE_MS) throw new Error('no recent picture');
          draw(time.getTime());
          onState({
            until: new Date(time.getTime() + source.ends_after * 60 * 1000),
            minutes: source.frames * source.step_minutes,
          });
        })
        .catch(() => {
          if (!shown) return;
          // An old picture without its time would read as "now".
          clear();
          onState({ failed: true });
        })
        .then(() => { asking = false; });
    }

    return {
      show() {
        shown = true;
        refresh();
      },
      hide() {
        shown = false;
        clear();
      },
      refresh,
    };
  }

  return { layer };
})();
