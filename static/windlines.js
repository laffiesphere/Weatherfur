/* Lines that move with the wind (2027-01-01), over the arrows of a wind map.

   Each is a point that the wind carries along, with a fading tail. All move
   in proportion to the wind, so a strong wind is seen as a fast one.

   FW_WINDLINES.create(canvas) -> lines
     show(wind, width, height, dpr)   wind(x, y, out) puts the wind at a screen
                  pixel into out: [east, north] in m/s, false where there is
                  none or the map draws none
     stop()       nothing drawn: the map moves, or has no wind

   Still for readers who ask for less motion, and while nobody sees the map.
   ES2018. */
window.FW_WINDLINES = (function () {
  'use strict';

  const FRAME_MS = 33; // 30 a second is smooth enough and spares the battery
  const ROOM = 1100; // screen pixels (squared) for each line
  const MOST = 1400;
  const TOP = 120; // pixels a second for the strongest wind on the screen...
  const CALM = 12; // ...or for this many m/s, when the strongest is weaker
  const LIFE = 2.6; // seconds, each a little different
  const TAIL = 0.92; // how much of a tail is left a frame later

  const quiet = window.matchMedia('(prefers-reduced-motion: reduce)');

  function create(canvas) {
    const ctx = canvas.getContext('2d');
    const at = [0, 0]; // the wind just asked for
    let wind = null;
    let width = 0;
    let height = 0;
    let scale = 1; // pixels a second for 1 m/s
    let points = [];
    let frame = 0;
    let last = 0;
    let seen = true;

    function put(p, age) {
      p.x = Math.random() * width;
      p.y = Math.random() * height;
      p.left = LIFE * (0.5 + Math.random()) * age;
    }

    function strongest() {
      let most = CALM;
      for (let y = 20; y < height; y += 40) {
        for (let x = 20; x < width; x += 40) if (wind(x, y, at)) most = Math.max(most, Math.hypot(at[0], at[1]));
      }
      return most;
    }

    function step(now) {
      frame = requestAnimationFrame(step);
      if (now - last < FRAME_MS - 4) return;
      const seconds = Math.min(0.1, (now - last) / 1000);
      last = now;
      ctx.globalCompositeOperation = 'destination-in';
      ctx.fillStyle = `rgba(0, 0, 0, ${TAIL})`;
      ctx.fillRect(0, 0, width, height);
      ctx.globalCompositeOperation = 'source-over';
      ctx.beginPath();
      for (const p of points) {
        p.left -= seconds;
        if (p.left <= 0 || p.x < 0 || p.y < 0 || p.x > width || p.y > height || !wind(p.x, p.y, at)) {
          put(p, 1);
          continue;
        }
        ctx.moveTo(p.x, p.y);
        p.x += at[0] * scale * seconds;
        p.y -= at[1] * scale * seconds;
        ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    }

    function run() {
      const on = Boolean(wind) && seen && !quiet.matches;
      if (on && !frame) {
        last = performance.now();
        frame = requestAnimationFrame(step);
      } else if (!on && frame) {
        cancelAnimationFrame(frame);
        frame = 0;
      }
    }

    function stop() {
      wind = null;
      run();
      ctx.clearRect(0, 0, width, height);
    }

    // A browser stops the frames of a hidden tab itself, not of a map that
    // is scrolled away or folded.
    const watch = window.IntersectionObserver && new IntersectionObserver((entries) => {
      seen = entries[entries.length - 1].isIntersecting;
      run();
    });
    if (watch) watch.observe(canvas);
    const still = () => {
      if (quiet.matches) ctx.clearRect(0, 0, width, height);
      run();
    };
    quiet.addEventListener('change', still);

    return {
      show(next, w, h, dpr) {
        wind = next;
        // Another hour of the same view: the lines go on and turn with it.
        if (w !== width || h !== height || !frame) {
          width = w;
          height = h;
          canvas.width = Math.round(w * dpr); // also clears it
          canvas.height = Math.round(h * dpr);
          points = Array.from({ length: Math.min(MOST, Math.round((w * h) / ROOM)) }, () => ({}));
          points.forEach((p) => put(p, Math.random()));
        }
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)';
        ctx.lineWidth = 1.3;
        ctx.lineCap = 'round';
        scale = TOP / strongest();
        run();
      },
      stop,
      remove() {
        stop();
        if (watch) watch.disconnect();
        quiet.removeEventListener('change', still);
      },
    };
  }

  return { create };
})();
