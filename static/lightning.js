/* Lightning over the rain radar (2026-12-04): the flashes of the last quarter
   of an hour as small bolts, newest strongest. Which service sees the event is
   the server's to say (app/lightning.py); the pictures come straight from it.

   The services paint areas in yellows and reds, the rain's own colours, and
   their patches hid the radar under them. So their tiles are only read here:
   wherever one shows lightning, a bolt is drawn, at most one per CELL.

   Both services let a browser keep a tile for long (EUMETSAT: a week), and
   both answer a time they do not have yet with an older picture. So the newest
   time is read from the service first and every tile names its time exactly.

   FW_LIGHTNING.layer(map, source, onState) -> { show, hide, refresh }
   onState({ until: Date, minutes }) or onState({ failed: true }).
   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_LIGHTNING = (function () {
  'use strict';

  /* Newest first: how strongly each picture's bolts show. */
  const FADE = [1, 0.65, 0.4];
  /* Older than this is no longer "now", and is not shown as if it were. */
  const MAX_AGE_MS = 60 * 60 * 1000;
  const PANE = 'lightning';
  const TILE = 256;
  /* Bolts per tile side: one every 21 pixels at most. */
  const CELLS = 12;
  const CELL = TILE / CELLS;
  /* A bolt around 0,0, the same shape as the mark beside the switch. */
  const BOLT = [[1.5, -7], [-4, 1], [-0.5, 1], [-1.5, 7], [4, -1.5], [0.5, -1.5]];

  function newestTime(xml) {
    const match = /<Dimension[^>]*name="time"[^>]*default="([^"]+)"/.exec(xml);
    const time = match ? new Date(match[1]) : null;
    return time && !Number.isNaN(time.getTime()) ? time : null;
  }

  function wmsTime(ms) {
    return new Date(ms).toISOString().replace(/\.\d+Z$/, 'Z');
  }

  /* Where one picture shows lightning: the middle of the lit pixels per cell. */
  function litCells(image) {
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
        const cell = cells.get(key) || { x: 0, y: 0, n: 0 };
        cell.x += x;
        cell.y += y;
        cell.n += 1;
        cells.set(key, cell);
      }
    }
    return cells;
  }

  function drawBolt(ctx, x, y, strength) {
    ctx.globalAlpha = strength;
    ctx.beginPath();
    BOLT.forEach((point, i) => {
      if (i) ctx.lineTo(x + point[0], y + point[1]);
      else ctx.moveTo(x + point[0], y + point[1]);
    });
    ctx.closePath();
    ctx.stroke();
    ctx.fill();
  }

  function drawTile(canvas, pictures) {
    const ctx = canvas.getContext('2d');
    ctx.scale(canvas.width / TILE, canvas.height / TILE);
    ctx.lineJoin = 'round';
    ctx.lineWidth = 3;
    ctx.strokeStyle = '#5b12d6';
    ctx.fillStyle = '#fff';
    const taken = new Set();
    pictures.forEach((image, age) => {
      if (!image) return;
      litCells(image).forEach((cell, key) => {
        if (taken.has(key)) return; // a newer flash is already there
        taken.add(key);
        // Kept off the tile's edge, where the next tile would cut it.
        const inside = (value) => Math.min(TILE - 9, Math.max(9, value / cell.n));
        drawBolt(ctx, inside(cell.x), inside(cell.y), FADE[age] || FADE[FADE.length - 1]);
      });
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

  const Bolts = L.TileLayer.WMS.extend({
    createTile(coords, done) {
      const canvas = document.createElement('canvas');
      const scale = window.devicePixelRatio > 1 ? 2 : 1;
      canvas.width = TILE * scale;
      canvas.height = TILE * scale;
      canvas.complete = false; // what Leaflet asks an <img> tile on zooming
      const newest = this.wmsParams.time;
      const urls = this.options.times.map((time) => {
        this.wmsParams.time = time;
        return this.getTileUrl(coords);
      });
      this.wmsParams.time = newest;
      Promise.all(urls.map(picture)).then((pictures) => {
        canvas.complete = true;
        try { drawTile(canvas, pictures); } catch (e) { /* an unreadable picture: no bolts */ }
        done(null, canvas);
      });
      return canvas;
    },
  });

  function layer(map, source, onState) {
    const step = source.step_minutes * 60 * 1000;
    let bolts = null;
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
      if (bolts) map.removeLayer(bolts);
      bolts = null;
      newest = 0;
    }

    function draw(time) {
      if (time === newest) return;
      newest = time;
      const times = [];
      for (let i = 0; i < source.frames; i += 1) times.push(wmsTime(time - i * step));
      if (bolts) {
        bolts.options.times = times;
        bolts.setParams({ time: times[0] });
        return;
      }
      bolts = new Bolts(source.url, {
        layers: source.layer,
        format: 'image/png',
        transparent: true,
        version: '1.3.0',
        time: times[0],
        pane: PANE,
        attribution: source.attribution,
      });
      bolts.options.times = times; // an option given above would end up in the address
      bolts.addTo(map);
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
