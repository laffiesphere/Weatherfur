/* Stars behind the night sky of the front page (2026-11-20).

   Very faint dots that glimmer the way stars do through moving air: each one
   flickers on its own, a little and quickly, rather than pulsing in step.
   Drawn on one canvas inside the fixed .backdrop, so it sits behind every
   section and never moves with the page.

   Now and then a shooting star (2026-11-21): one short streak in the upper
   sky, every 15 to 45 seconds, gone in under a second. While one falls the
   canvas draws every frame so it moves smoothly; otherwise about 20 frames
   a second, and none while the tab is hidden.

   Only at night: with data-theme="light" (static/theme.js) the canvas fades
   out and stops drawing. With reduced motion the stars stand still and none
   fall. ES2018. */
(function () {
  'use strict';

  const host = document.querySelector('.backdrop');
  if (!host || !window.HTMLCanvasElement) return;

  const canvas = document.createElement('canvas');
  canvas.className = 'stars';
  canvas.setAttribute('aria-hidden', 'true');
  host.append(canvas);
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const root = document.documentElement;
  const still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const FRAME_MS = 50;
  let stars = [];
  let width = 0;
  let height = 0;
  let ratio = 1;
  let frame = 0;
  let last = 0;
  let meteor = null;
  let nextMeteor = 0;

  const later = (now) => now + 15000 + Math.random() * 30000;

  /** A streak starting somewhere in the upper sky, heading down and to one
      side at a shallow angle. */
  function launch(now) {
    const leftward = Math.random() < 0.5;
    const angle = (0.18 + Math.random() * 0.3) * Math.PI / 2;
    const speed = Math.max(width, 600) * (0.35 + Math.random() * 0.25); // px a second
    meteor = {
      x: width * (0.15 + Math.random() * 0.7),
      y: height * Math.random() * 0.35,
      dx: Math.cos(angle) * (leftward ? -1 : 1),
      dy: Math.sin(angle),
      speed,
      tail: 70 + Math.random() * 90,
      born: now,
      life: 550 + Math.random() * 400,
    };
  }

  function drawMeteor(now) {
    const age = (now - meteor.born) / meteor.life;
    if (age >= 1) {
      meteor = null;
      nextMeteor = later(now);
      return;
    }
    const run = meteor.speed * (now - meteor.born) / 1000;
    const hx = meteor.x + meteor.dx * run;
    const hy = meteor.y + meteor.dy * run;
    // Brightest a third of the way in, then fading out as it burns up.
    const glow = age < 0.3 ? age / 0.3 : 1 - (age - 0.3) / 0.7;
    const tail = meteor.tail * (0.4 + 0.6 * Math.min(1, age * 3));
    const tx = hx - meteor.dx * tail;
    const ty = hy - meteor.dy * tail;
    const line = ctx.createLinearGradient(hx, hy, tx, ty);
    line.addColorStop(0, `rgba(255,255,255,${(0.75 * glow).toFixed(3)})`);
    line.addColorStop(1, 'rgba(200,220,255,0)');
    ctx.strokeStyle = line;
    ctx.lineWidth = 1.3;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(hx, hy);
    ctx.lineTo(tx, ty);
    ctx.stroke();
    ctx.fillStyle = `rgba(255,255,255,${(0.9 * glow).toFixed(3)})`;
    ctx.beginPath();
    ctx.arc(hx, hy, 1.1, 0, 6.283);
    ctx.fill();
  }

  const isNight = () => root.getAttribute('data-theme') !== 'light';

  /** A sky's worth for this window: about one star per 9000 px², most of
      them tiny and dim, a few a little brighter. */
  function seed() {
    ratio = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    const count = Math.min(240, Math.round((width * height) / 9000));
    stars = [];
    for (let n = 0; n < count; n += 1) {
      const bright = Math.random() < 0.08;
      stars.push({
        x: Math.random() * width,
        // Thinner towards the bottom, as near a horizon.
        y: Math.pow(Math.random(), 1.35) * height,
        r: bright ? 0.9 + Math.random() * 0.5 : 0.35 + Math.random() * 0.5,
        a: bright ? 0.32 + Math.random() * 0.18 : 0.08 + Math.random() * 0.2,
        // Two quick wobbles each, out of step with every other star.
        f1: 0.7 + Math.random() * 2.2,
        f2: 2.5 + Math.random() * 4,
        p1: Math.random() * Math.PI * 2,
        p2: Math.random() * Math.PI * 2,
        depth: 0.3 + Math.random() * 0.4,
        // White, a few a touch blue or warm.
        hue: Math.random() < 0.2 ? '200,220,255' : Math.random() < 0.1 ? '255,236,210' : '255,255,255',
      });
    }
  }

  function draw(now) {
    const t = now / 1000;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    for (const s of stars) {
      const flicker = still ? 1 : 1 - s.depth * (0.5 + 0.3 * Math.sin(t * s.f1 * 6.283 + s.p1) + 0.2 * Math.sin(t * s.f2 * 6.283 + s.p2));
      const alpha = Math.max(0, s.a * flicker);
      if (alpha < 0.015) continue;
      ctx.fillStyle = `rgba(${s.hue},${alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, 6.283);
      ctx.fill();
    }
    if (meteor) drawMeteor(now);
  }

  function tick(now) {
    frame = 0;
    if (!isNight() || document.hidden) return;
    if (!nextMeteor) nextMeteor = now + 4000 + Math.random() * 12000;
    if (!meteor && now >= nextMeteor) launch(now);
    if (meteor || now - last >= FRAME_MS) {
      last = now;
      draw(now);
    }
    frame = requestAnimationFrame(tick);
  }

  function start() {
    if (!isNight()) return;
    if (still) {
      draw(0);
      return;
    }
    if (!frame) frame = requestAnimationFrame(tick);
  }

  seed();
  start();

  let resizeTimer = 0;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      seed();
      if (still && isNight()) draw(0);
    }, 200);
  });
  document.addEventListener('visibilitychange', () => {
    // Back on the tab: no streak caught halfway, and the next one a while off.
    meteor = null;
    nextMeteor = 0;
    if (!document.hidden) start();
  });
  window.addEventListener('fw-theme', start);
})();
