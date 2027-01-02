/* The edge of a map (2026-12-26): nobody scrolls or zooms past the data.

   Each map knows a box of ground it has something to show for: the box its
   field is cut to, the part of it a regional model reaches (ICON-D2 ends
   east of Danzig and west of Paris), or what a radar sees. This keeps the
   view inside that box, at any size of the map:

   - the furthest zoom out is the one where the box just fills the map;
   - no pan, pinch or key goes past its edge;
   - a map that changes size (a turned phone, full screen) is held again;
   - it opens a little closer than the furthest, on the event.

   FW_MAPFENCE.keep(map, { latitude, longitude, zoom }) -> fence
     set(bounds)   [[south, west], [north, east]] from now on. A reader who has
                   not moved the map gets the opening view of the new box,
                   anyone else keeps theirs as far as it is still inside.
     home()        the opening view again: `zoom` if given, else CLOSER
                   than the furthest out; never outside the box.
     box(bounds, partly)  the model maps' set(): another box opens anew. With
                   `partly` the model has numbers for some of it only, and
     field(field)  says for which, once they are here (reach below).
   FW_MAPFENCE.world(map)     for maps of the whole world: no grey poles
   FW_MAPFENCE.reach(field, lat, lon) -> bounds
                   the best box around the place with numbers all over it

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_MAPFENCE = (function () {
  'use strict';

  /* How much closer than the furthest zoom out a map opens, in zoom levels. */
  const CLOSER = 0.35;
  /* Room wanted around the place, in degrees. The same as app/dwd/reach.py. */
  const ROOM_LAT = 1;
  const ROOM_LON = 2;
  /* Leaflet lets a view be a pixel out; the box is held this much smaller. */
  const INSET = 0.006;
  const EDGE = 85.05; // where a Web Mercator map ends

  function inset(bounds) {
    const [[south, west], [north, east]] = bounds;
    const dy = (north - south) * INSET;
    const dx = (east - west) * INSET;
    return L.latLngBounds([south + dy, west + dx], [north - dy, east - dx]);
  }

  /** The zoom at which the box just fills the map. Leaflet's own
      getBoundsZoom rounds to whole steps, which this must not. */
  function fills(map, box, heightOnly) {
    const size = map.getSize();
    if (!size.x || !size.y) return null;
    const a = map.project(box.getNorthWest(), 0);
    const b = map.project(box.getSouthEast(), 0);
    const tall = size.y / (b.y - a.y);
    return Math.max(0, Math.log2(heightOnly ? tall : Math.max(tall, size.x / (b.x - a.x))));
  }

  function hold(map, heightOnly, onHeld) {
    let box = null;
    let own = false; // a move of ours, not the reader's
    let moved = false; // the reader has moved the map

    map.options.maxBoundsViscosity = 1;
    map.options.bounceAtZoomLimits = false;
    map.on('movestart zoomstart', () => { if (!own) moved = true; });

    // Leaflet holds a drag and a zoom step at maxBounds, but a pinch only
    // once the fingers are off: until then the outside would show.
    const move = map._move;
    map._move = function (center, zoom, data, quiet) {
      const at = zoom === undefined ? this._zoom : zoom;
      return move.call(this, box ? this._limitCenter(center, at, box) : center, zoom, data, quiet);
    };

    // A map with whole zoom steps would round away from the furthest one,
    // which falls between two of them.
    const limit = map._limitZoom;
    map._limitZoom = function (zoom) {
      const min = this.options.minZoom || 0;
      return Math.abs(zoom - min) < 1e-6 ? min : limit.call(this, zoom);
    };

    function quietly(work) {
      const before = own;
      own = true;
      try { work(); } finally { own = before; }
    }

    // Leaflet pans a map that grew back inside its bounds. That is no move of
    // the reader's either, and it must be over before the next view is set.
    map._panInsideMaxBounds = function () {
      if (this._enforcingBounds) return;
      quietly(() => this.panInsideBounds(this.options.maxBounds, { animate: false }));
    };

    function apply() {
      const min = box && fills(map, box, heightOnly);
      if (min === null) return; // no box, or not on screen yet: the resize comes
      quietly(() => {
        map.options.minZoom = min;
        map.options.maxBounds = box;
        if (map._loaded) {
          map.setView(map.getCenter(), Math.max(min, map.getZoom()), { animate: false });
          map.fire('zoomlevelschange'); // the minus button greys at the end
        }
        map.setMaxBounds(box);
      });
      if (onHeld) onHeld(moved);
    }

    map.on('resize', apply);
    return {
      set(next) {
        box = next;
        apply();
      },
      min: () => map.options.minZoom || 0,
      view(center, zoom) {
        quietly(() => map.setView(center, zoom, { animate: false }));
        moved = false;
      },
    };
  }

  function keep(map, place) {
    const held = hold(map, false, (moved) => { if (!moved) home(); });
    let last = '';
    let lastBox = '';

    function home() {
      const min = held.min();
      held.view([place.latitude, place.longitude], place.zoom ? Math.max(min, place.zoom) : min + CLOSER);
    }

    function set(bounds) {
      if (String(bounds) === last) return;
      last = String(bounds);
      held.set(inset(bounds));
    }

    return {
      home,
      set,
      box(bounds, partly) {
        if (String(bounds) !== lastBox) {
          lastBox = String(bounds);
          set(bounds);
          home();
        } else if (!partly) {
          set(bounds); // after a model that ended earlier
        }
      },
      field: (field) => set(reach(field, place.latitude, place.longitude)),
    };
  }

  function world(map) {
    // The world repeats sideways, so only its top and bottom are edges.
    hold(map, true).set(L.latLngBounds([-EDGE, -36000], [EDGE, 36000]));
  }

  /* ------------------------------------------------- where a field has data */

  /** A regional model is empty past its own edge, which is a curve on the
      map. Of all boxes around the place with a number in every cell, the
      largest one that leaves the place some room. The whole field when it is
      full, or when the place itself has no number. */
  function reach(field, latitude, longitude) {
    const [south, west, north, east] = field.bbox;
    const whole = [[south, west], [north, east]];
    const { nx, ny } = field;
    // 'lines' are smoothed and end a little earlier than the colours.
    const layers = Object.keys(field.layers).filter((name) => name !== 'lines').map((name) => field.layers[name]);
    const has = (row, col) => layers.every((values) => !Number.isNaN(values[row * nx + col]));
    const within = (v, most) => Math.max(0, Math.min(most, Math.round(v)));
    const latStep = (north - south) / (ny - 1);
    const lonStep = (east - west) / (nx - 1);
    const row0 = within((north - latitude) / latStep, ny - 1);
    const col0 = within((longitude - west) / lonStep, nx - 1);
    if (!has(row0, col0)) return whole;

    // How far left and right of the place each row runs without a gap,
    // narrowed on the way out from the place's own row.
    const run = (row) => {
      if (!has(row, col0)) return null;
      let left = col0;
      let right = col0;
      while (left > 0 && has(row, left - 1)) left--;
      while (right < nx - 1 && has(row, right + 1)) right++;
      return [left, right];
    };
    const outward = (step) => {
      const out = [];
      let left = 0;
      let right = nx - 1;
      for (let row = row0; row >= 0 && row < ny; row += step) {
        const cells = run(row);
        if (!cells) break;
        left = Math.max(left, cells[0]);
        right = Math.min(right, cells[1]);
        out.push([row, left, right]);
      }
      return out;
    };
    const downward = outward(1);
    let best = null;
    let most = -1;
    for (const [top, l0, r0] of outward(-1)) {
      for (const [bottom, l1, r1] of downward) {
        const left = Math.max(l0, l1);
        const right = Math.min(r0, r1);
        const roomLat = Math.min(row0 - top, bottom - row0) * latStep;
        const roomLon = Math.min(col0 - left, right - col0) * lonStep;
        const room = Math.min(1, roomLat / ROOM_LAT) * Math.min(1, roomLon / ROOM_LON);
        const score = (bottom - top) * (right - left) * room * room;
        if (score > most) {
          most = score;
          best = [[north - bottom * latStep, west + left * lonStep], [north - top * latStep, west + right * lonStep]];
        }
      }
    }
    return most > 0 ? best : whole;
  }

  return { keep, world, reach };
})();
