/* The next hour or two of rain, under the radar (2026-12-27).

   DWD's radar layer is its RV product: the newest composite and DWD's own
   forecast from it, two hours ahead in 5-minute steps. The browser asks DWD for
   the picture of any of those times, so no map is fetched or kept on our server.
   Only the numbers at the event come from there (app/dwd/raincast.py): DWD
   needs seconds to answer that, so the server asks once for everybody.

   One button per ten minutes, its bar the rain at the event: the row says when
   it rains and is the way to that time on the map. Without the numbers (DWD
   slow or away) the buttons still move the map.

   After it, where the admin has that on too, ICON-RUC to six hours ahead
   (app/dwd/ruc.py): bars only, since DWD draws no maps of that model.

   Outside Germany the server names the times itself (`frames`): Europe's from
   the scan moved along (app/mapping/operacast.py), the US's from Canada's service
   (app/mapping/geomet.py). Each frame says how the map gets its picture.

   The admin switches both on: Maps, "Rain forecast on the radar" (off by
   default; the source then carries `forecast_minutes` and `later`,
   app/dwd/radar.py). */
(function () {
  'use strict';

  const STEP_MIN = 10;
  const FIVE = 5 * 60 * 1000;
  /* A product is out about 4 minutes after its time, so the last ten of the
     120 minutes may not exist yet, counted from now: ask for none of those. */
  const LATE_MIN = 10;
  /* Rain in ten minutes that counts as rain: 0.1 mm/h. */
  const WET_MM = 0.1 / 6;
  /* The bar is full at 10 mm/h, square-rooted like the rain on the model maps. */
  const FULL_MM_H = 10;
  const PENDING_MS = 4000;

  const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, '.000Z');

  /** The times on offer: now, then every full ten minutes of the clock. */
  function timesFrom(now, minutes) {
    const base = Math.floor(now / FIVE) * FIVE;
    const ten = STEP_MIN * 60000;
    const out = [base];
    for (let t = (Math.floor(base / ten) + 1) * ten; t <= base + (minutes - LATE_MIN) * 60000; t += ten) out.push(t);
    return out;
  }

  /** mm in the ten minutes before each time, from [unix time, mm in 5 minutes]
      pairs; null where either half is missing. */
  function tenMinutes(pairs, times) {
    const five = new Map();
    for (const [at, mm] of pairs || []) if (mm !== null) five.set(at * 1000, mm);
    return times.map((t) => (five.has(t) && five.has(t - FIVE) ? five.get(t) + five.get(t - FIVE) : null));
  }

  /** What the row says in words: [i18n key, the time it names]. */
  function summary(all, times) {
    // The server's numbers may be one product older than the clock: the last
    // time or two are then still unknown, and the words stop before them.
    let known = all.length;
    while (known && all[known - 1] === null) known -= 1;
    const values = all.slice(0, known);
    if (known < 2 || values.includes(null)) return null;
    const wet = values.map((v) => v >= WET_MM);
    const last = times[known - 1];
    if (!wet.includes(true)) return ['radar.fcDry', last];
    if (!wet[0]) return ['radar.fcFrom', times[wet.indexOf(true)]];
    // Ten dry minutes between two showers are not the end of the rain.
    const stops = wet.findIndex((now, i) => !now && !wet[i + 1]);
    return stops < 0 ? ['radar.fcLasts', last] : ['radar.fcUntil', times[stops]];
  }

  const barHeight = (mm) => (mm >= WET_MM ? `${Math.round(Math.sqrt(Math.min(mm * 6, FULL_MM_H) / FULL_MM_H) * 100)}%` : '0');

  /** The row in `host`; `pick(ms or null)` is told which time the map shows
      (null: now, the radar itself). */
  function create(host, { minutes, url, later, frames, scan, pick }) {
    const T = EFW_I18N.T;
    const clock = (ms) => EFW_I18N.time(new Date(ms));
    let times = [];
    let pictures = []; // one per time, where the server names them
    let values = [];
    let after = []; // [ms, mm in ten minutes] from the model
    let chosen = 0;
    let asked = 0;

    host.innerHTML = '<div class="rc-part"><p class="rc-says" aria-live="polite"></p><div class="rc-row" role="group"></div></div>'
      + '<div class="rc-part is-later" hidden><p class="rc-says"></p><div class="rc-row" role="img"></div></div>';
    const [says, row] = host.firstElementChild.children;
    const laterPart = host.lastElementChild;
    const [laterSays, laterRow] = laterPart.children;

    function draw() {
      row.setAttribute('aria-label', T('radar.fcRow'));
      const words = summary(values, times);
      says.textContent = words ? T(words[0], { time: clock(words[1]) }) : '';
      while (row.children.length > times.length) row.lastElementChild.remove();
      times.forEach((t, i) => {
        let button = row.children[i];
        if (!button) {
          button = document.createElement('button');
          button.type = 'button';
          button.innerHTML = '<span class="rc-bar"><i></i></span><span class="rc-time"></span>';
          button.addEventListener('click', () => choose(i));
          row.append(button);
        }
        const mm = values[i];
        const known = mm !== null && mm !== undefined;
        // OPERA's newest scan is a quarter of an hour old: it says so.
        const name = i || scan ? clock(t) : T('radar.fcNow');
        button.querySelector('i').style.height = barHeight(known ? mm : 0);
        button.querySelector('.rc-time').textContent = name;
        button.title = known ? T('radar.fcAmount', { time: name, amount: EFW_I18N.rain(mm) }) : name;
        button.setAttribute('aria-label', button.title);
        button.setAttribute('aria-pressed', i === chosen ? 'true' : 'false');
      });
      drawLater();
    }

    /** The model's bars, from where the radar forecast ends; the full hours
        carry their time. */
    function drawLater() {
      const from = times[times.length - 1];
      const shown = after.filter(([at]) => at > from);
      laterPart.hidden = !shown.length;
      if (!shown.length) return;
      laterSays.textContent = T('radar.fcLater', { model: later });
      laterRow.innerHTML = '';
      let sum = 0;
      for (const [at, mm] of shown) {
        sum += mm;
        const cell = document.createElement('span');
        cell.className = 'rc-cell';
        cell.innerHTML = '<span class="rc-bar"><i></i></span><span class="rc-time"></span>';
        cell.querySelector('i').style.height = barHeight(mm);
        if (at % 3600000 === 0) cell.querySelector('.rc-time').textContent = clock(at);
        cell.title = T('radar.fcAmount', { time: clock(at), amount: EFW_I18N.rain(mm) });
        laterRow.append(cell);
      }
      laterRow.setAttribute('aria-label', T('radar.fcLaterSum', { time: clock(shown[shown.length - 1][0]), amount: EFW_I18N.rain(sum) }));
    }

    function choose(index) {
      chosen = index;
      draw();
      tell();
    }

    const tell = () => pick(chosen ? times[chosen] : null, pictures[chosen]);

    /** The numbers for the times on show; again shortly while the server is
        still waiting for DWD. */
    function ask(mine, tries) {
      fetch(url)
        .then((response) => (response.ok ? response.json() : Promise.reject(new Error(`HTTP ${response.status}`))))
        .then((body) => {
          if (mine !== asked) return;
          if (frames) {
            takeFrames(body.frames);
            // Straight away once more: a new scan is being worked out.
            if (body.pending && tries > 0) setTimeout(() => { if (mine === asked) ask(mine, tries - 1); }, PENDING_MS / 2);
            return;
          }
          values = tenMinutes(body.values, times);
          after = ((body.later && body.later.values) || []).map(([at, mm]) => [at * 1000, mm]);
          draw();
          if ((body.pending || (body.later && body.later.pending)) && tries > 0 && !host.hidden) setTimeout(() => { if (mine === asked) ask(mine, tries - 1); }, PENDING_MS);
        })
        .catch(() => { /* no bars: the buttons still move the map */ });
    }

    /** The server's own times. None (dry data gap, rain without a direction):
        no row, and the map is the radar alone. The time on the map stays, if it
        is still on offer. */
    function takeFrames(list) {
      const before = chosen ? times[chosen] : null;
      const was = pictures[chosen];
      times = list.map((frame) => frame.t * 1000);
      values = list.map((frame) => frame.mm);
      pictures = list;
      chosen = Math.max(0, times.indexOf(before));
      host.hidden = !list.length;
      if (list.length) draw();
      if (before && (!chosen || was.tiles !== pictures[chosen].tiles)) tell();
    }

    /** New times and numbers, at most once per 5-minute product. */
    function refresh() {
      if (frames) {
        if (times.length) draw(); // the language may have changed
        asked += 1;
        ask(asked, 20);
        return;
      }
      const next = timesFrom(Date.now(), minutes);
      if (next[0] === times[0]) { draw(); return; } // the language may have changed
      times = next;
      values = [];
      draw();
      if (chosen) pick(times[chosen]);
      asked += 1;
      ask(asked, 20);
    }

    return {
      refresh,
      draw,
      // A map put up anew starts at now.
      show() { host.hidden = Boolean(frames); chosen = 0; refresh(); },
      // Nothing still on its way may bring the row back.
      hide() { host.hidden = true; chosen = 0; asked += 1; times = []; },
    };
  }

  window.FW_RAINCAST = { create, timesFrom, tenMinutes, summary, iso };
})();
