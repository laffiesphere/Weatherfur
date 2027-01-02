/* Shared helpers for the hourly Fursuiting Index bars.
   Used by both the main page (app.js) and the ConOps display (display.js). */

window.EFW = (function () {
  const HOUR_MS = 3600 * 1000;

  /* Fallback scale, replaced by setBands() with the one the API publishes so
     the colours are defined in exactly one place (app/weather/fsi.py). */
  let SCALE = [
    { min: 8.5, key: 'excellent', color: '#40ad3e', label: 'Excellent' },
    { min: 7.0, key: 'good', color: '#7cc243', label: 'Good' },
    { min: 5.0, key: 'fair', color: '#ffd633', label: 'Okay' },
    { min: 3.0, key: 'poor', color: '#ff8a3d', label: 'Poor' },
    { min: 0.0, key: 'bad', color: '#f13ca3', label: 'Bad' },
  ];

  function setBands(bands) {
    if (Array.isArray(bands) && bands.length) SCALE = bands;
  }

  function scoreColor(score) {
    for (const band of SCALE) if (score >= band.min) return band.color;
    return SCALE[SCALE.length - 1].color;
  }

  function scoreLabel(score) {
    return band(score).label;
  }

  /** The whole band a score falls in: key, label, colour and advice. */
  function band(score) {
    for (const entry of SCALE) if (score >= entry.min) return entry;
    return SCALE[SCALE.length - 1];
  }

  function bands() {
    return SCALE;
  }

  const DARK_INK = '#10161d';

  /* #abc or #aabbcc, in either case, with or without the hash. Anything else --
     a named colour, an rgb() string, a field that never arrived -- is not
     something this file can measure, and it must say so rather than hand back
     numbers built out of NaN. */
  function normaliseHex(color) {
    if (typeof color !== 'string') return null;
    const hex = color.trim().replace(/^#/, '');
    if (/^[0-9a-f]{3}$/i.test(hex)) return hex.replace(/./g, (c) => c + c);
    return /^[0-9a-f]{6}$/i.test(hex) ? hex : null;
  }

  /** Relative luminance per WCAG 2.1, or NaN if the colour cannot be read. */
  function luminance(color) {
    const hex = normaliseHex(color);
    if (!hex) return NaN;
    const rgb = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
    const [r, g, b] = rgb.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  /**
   * Ink colour for a filled panel: whichever of near-black or white contrasts
   * better against the fill. The index colours run from hot pink through amber
   * to green, and amber in particular is unreadable under white text, so this
   * has to be measured rather than assumed.
   *
   * An unreadable colour returns dark ink, and the reason matters: every colour
   * on the index scale is a light one, so dark is the safe answer for all of
   * them. It used to be the opposite by accident -- luminance() came back NaN,
   * every comparison against NaN is false, and the function fell through to
   * white. That put white text on a pale panel, the one result this whole
   * function exists to prevent, and it did it silently.
   */
  function contrastText(color) {
    const l = luminance(color);
    if (!Number.isFinite(l)) {
      console.warn('EFW: cannot read panel colour %o, using dark ink', color);
      return DARK_INK;
    }
    const onDark = (l + 0.05) / 0.05; // contrast against #000
    const onLight = 1.05 / (l + 0.05); // contrast against #fff
    return onDark >= onLight ? DARK_INK : '#ffffff';
  }

  /**
   * The start of the hour an ISO timestamp (or Date) falls in, as epoch milliseconds.
   *
   * Rounded with the UTC offset in force at that instant, not with
   * setMinutes(0): on the night the clocks go back, 02:00-03:00 happens twice,
   * and setMinutes turns 02:25 CET into "02:00 local", which JavaScript reads as
   * the first 02:00 (CEST). Both 02:00 forecasts then shared one key, the second
   * one's slot was drawn empty and the now line sat an hour early.
   */
  function hourStart(iso) {
    const at = new Date(iso).getTime();
    // The page's clock (EFW_I18N.setZone), so a half-hour zone's hours start
    // at :30 UTC where the place starts them.
    const ahead = window.EFW_I18N && EFW_I18N.offsetAt
      ? EFW_I18N.offsetAt(at)
      : -new Date(at).getTimezoneOffset() * 60 * 1000;
    return Math.floor((at + ahead) / HOUR_MS) * HOUR_MS - ahead;
  }

  /** Longest run of missing hours worth drawing rather than skipping over. */
  const MAX_GAP_MS = 48 * HOUR_MS;

  /**
   * Fill any hour the payload skips with an empty slot.
   *
   * Every bar stands for the same span of time, so a missing hour has to keep
   * its place: dropped instead, 14:00 ends up drawn against 16:00 and the row
   * of hour labels below reads 12, 14, 16 at uneven distances -- the chart
   * quietly lies about how far apart the bars are, and the now line vanishes
   * whenever the hour it belongs in is the missing one. The day cards already
   * pad this way (fullDay in app.js); this makes every strip agree with them.
   */
  function contiguous(series) {
    const out = [];
    for (const entry of series) {
      const at = hourStart(entry.time);
      // Guard the loop on a bad timestamp: pad a gap, never a whole calendar.
      const previous = out.length ? hourStart(out[out.length - 1].time) : at;
      if (at - previous <= MAX_GAP_MS) {
        for (let slot = previous + HOUR_MS; slot < at; slot += HOUR_MS) {
          out.push({ time: new Date(slot).toISOString(), score: null });
        }
      }
      out.push(entry);
    }
    return out;
  }

  /**
   * Cut a scored series down to what a chart should show: a little of the day
   * that has already gone by, then the hours ahead.
   *
   * The API keeps the elapsed hours so they can be drawn greyed out behind the
   * "now" line, but they are context rather than forecast -- without a cap the
   * strip would have grown to 47 bars by late evening.
   *
   * Padded first, so `ahead` and `behind` count hours rather than however many
   * entries the payload happened to carry.
   */
  function outlook(series, ahead = 24, behind = 6) {
    if (!series || !series.length) return [];
    const hours = contiguous(series);
    const now = hourStart(Date.now());
    const first = hours.findIndex((entry) => hourStart(entry.time) >= now);
    if (first === -1) return hours.slice(-ahead); // every hour we have is past
    return hours.slice(Math.max(0, first - behind), first + ahead);
  }

  /**
   * Render a row of hourly bars into `host`.
   *
   * @param host      container element (cleared first)
   * @param series    [{time, score, color?, label?, temperature?, icon?}]
   * An entry with a null score is an hour we have no forecast for. It still
   * takes a slot -- a day the forecast only half covers has to draw bars the
   * same width as every other day, or two charts cannot be read against each
   * other -- but it draws as an empty outline and cannot be picked.
   *
   * @param options   labelEvery - show the hour under every Nth bar
   *                  markNow    - grey out elapsed hours and draw the now line
   *                  icons      - draw the weather icon above each bar; 'svg' for
   *                               the site's own pictures instead of emoji
   *                  onSelect   - called with (entry, index) when a bar is picked
   *                  selected   - ISO time of the bar to show as picked
   *                  emptyLabel - tooltip for an hour with no forecast
   *                  tempLine   - draw the temperature over the bars
   *                  formatTemp - degrees -> label for that line ("5°")
   */
  function renderStrip(host, series, options = {}) {
    const {
      labelEvery = 3,
      markNow = false,
      icons = true,
      onSelect = null,
      selected = null,
      emptyLabel = 'No data',
    } = options;
    host.innerHTML = '';
    if (!series || !series.length) {
      host.innerHTML = '<p class="empty">No forecast for this period.</p>';
      return;
    }

    // Emoji need roughly 22px to stay legible; below that thin them out rather
    // than letting them collide into a smear.
    const perBar = (host.clientWidth || 700) / series.length;
    const iconEvery = perBar >= 26 ? 1 : perBar >= 16 ? 2 : 3;
    host.classList.toggle('has-icons', icons);
    host.classList.toggle('is-pickable', Boolean(onSelect));

    const now = Date.now();
    const nowHour = hourStart(Date.now());
    const columns = [];

    series.forEach((entry, index) => {
      const time = new Date(entry.time);
      const startsAt = hourStart(entry.time);
      const hour = window.EFW_I18N && EFW_I18N.hourOf ? EFW_I18N.hourOf(time) : time.getHours();
      const score = entry.score;
      const missing = score === null || score === undefined;

      const column = document.createElement('div');
      column.className = missing ? 'hour is-empty' : 'hour';
      if (!missing) column.style.setProperty('--c', entry.color || scoreColor(score));
      column.dataset.time = entry.time;

      // An hour that has gone by stays on the chart as context, drawn grey. The
      // hour we are in is not past yet -- the now line sits partway through it.
      if (markNow && startsAt + HOUR_MS <= now) column.classList.add('is-past');
      if (markNow && startsAt === nowHour) column.classList.add('is-now');
      if (selected && entry.time === selected) column.classList.add('is-selected');

      const temperature =
        entry.temperature === null || entry.temperature === undefined
          ? ''
          : `, ${window.EFW_I18N ? EFW_I18N.temp(entry.temperature, 0) : `${Math.round(entry.temperature)} °C`}`;
      const clock = `${String(hour).padStart(2, '0')}:00`;
      column.title = missing
        ? `${clock}: ${emptyLabel}`
        : `${clock}: ${score.toFixed(1)} ${entry.label || scoreLabel(score)}${temperature}`;

      if (onSelect && !missing) {
        column.tabIndex = 0;
        column.setAttribute('role', 'button');
        column.setAttribute('aria-label', column.title);
        column.addEventListener('click', () => onSelect(entry, index));
        column.addEventListener('keydown', (event) => {
          if (event.key !== 'Enter' && event.key !== ' ') return;
          event.preventDefault();
          onSelect(entry, index);
        });
      }

      // Label sparsely so the axis stays readable on a phone.
      column.dataset.label = hour % labelEvery === 0 ? String(hour).padStart(2, '0') : '';

      if (icons && entry.icon && index % iconEvery === 0) {
        const glyph = document.createElement('span');
        glyph.className = 'wx';
        if (icons === 'svg') paintSky(glyph, entry.icon);
        else glyph.textContent = entry.icon;
        column.append(glyph);
      }

      const bar = document.createElement('span');
      bar.className = 'fsi-bar';
      // An empty slot is drawn as the full height of the chart so it reads as
      // "we do not know", not as a score of nearly zero.
      bar.style.height = missing ? '100%' : `${Math.max(4, score * 10)}%`;

      if (options.values && !missing) {
        const value = document.createElement('b');
        value.className = 'fsi-value';
        // A perfect hour is "10", not "10.0": four characters do not fit in a
        // bar a 28-hour chart leaves room for.
        value.textContent = score >= 9.95 ? '10' : score.toFixed(1);
        // Ink measured against the bar colour: the scale runs from green
        // through amber to pink, and amber needs dark text.
        value.style.color = contrastText(entry.color || scoreColor(score));
        // A very short bar has no room inside, so the number sits above it.
        if ((score / 10) * (host.clientHeight || 300) < 30) {
          value.classList.add('outside');
          value.style.color = '';
        }
        bar.append(value);
      }

      column.append(bar);
      host.append(column);
      columns.push(column);
    });

    // Warnings sit above the bars, best/worst below: two separate concerns.
    delete host.dataset.warnRows;
    host.style.removeProperty('--warn-rows');
    host.style.removeProperty('--range-rows');

    // Only reserve room for the warning track if one was actually drawn -- a
    // warning that covers no hour we are showing should cost no space.
    const warned =
      options.warnings && options.warnings.length && drawRanges(host, series, options.warnings, 'warn-track');
    if (options.ranges && options.ranges.length) drawRanges(host, series, options.ranges, 'ranges');
    host.classList.toggle('has-warnings', Boolean(warned));

    // The temperature line and the "now" mark measure the bars, so they come
    // last: the warning track above pushes the bars down, and a line drawn
    // before it stayed where the bars had been (2026-11-24).
    if (options.tempLine) drawTempLine(host, columns, series, options.formatTemp);
    if (markNow) drawNowLine(columns, series);
  }

  /**
   * The temperature over the bars, as one thin line: where the score dips,
   * the line shows whether the warmth did it. On a scale of its own, at
   * least four degrees tall so a flat day draws a flat line, and coloured by
   * the temperature. Labelled at its warmest and its coldest hour. A gap in
   * the forecast is a gap in the line.
   */
  function drawTempLine(host, columns, series, formatTemp) {
    const label = formatTemp || ((t) => `${Math.round(t)}°`);
    if (!host.clientHeight) return; // hidden: nothing to measure against
    const points = columns.map((column, index) => {
      const t = series[index] && series[index].temperature;
      if (typeof t !== 'number' || !Number.isFinite(t)) return null;
      return { x: column.offsetLeft + column.offsetWidth / 2, top: column.offsetTop, h: column.offsetHeight, t };
    });
    const known = points.filter(Boolean);
    if (known.length < 2) return;

    let lo = Math.min.apply(null, known.map((p) => p.t));
    let hi = Math.max.apply(null, known.map((p) => p.t));
    const mid = (lo + hi) / 2;
    const range = Math.max(hi - lo, 4);
    lo = mid - range / 2;
    hi = mid + range / 2;
    for (const p of known) p.y = p.top + p.h * (0.14 + 0.62 * (1 - (p.t - lo) / (hi - lo)));

    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'temp-line');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('width', String(host.scrollWidth));
    svg.setAttribute('height', String(host.clientHeight));

    // Coloured along its length by the temperature at each hour.
    const first = known[0].x;
    const last = known[known.length - 1].x;
    const gradientId = `temp-${(tempLineSeq += 1)}`;
    const gradient = document.createElementNS(NS, 'linearGradient');
    gradient.setAttribute('id', gradientId);
    gradient.setAttribute('gradientUnits', 'userSpaceOnUse');
    gradient.setAttribute('x1', String(first));
    gradient.setAttribute('x2', String(last > first ? last : first + 1));
    gradient.setAttribute('y1', '0');
    gradient.setAttribute('y2', '0');
    for (const p of known) {
      const stop = document.createElementNS(NS, 'stop');
      stop.setAttribute('offset', String(last > first ? (p.x - first) / (last - first) : 0));
      stop.setAttribute('stop-color', tempColor(p.t));
      gradient.append(stop);
    }
    const defs = document.createElementNS(NS, 'defs');
    defs.append(gradient);
    svg.append(defs);

    // One path per unbroken run of hours.
    let d = '';
    let pen = false;
    for (const p of points) {
      if (!p) {
        pen = false;
        continue;
      }
      d += `${pen ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)} `;
      pen = true;
    }
    for (const cls of ['halo', 'stroke']) {
      const path = document.createElementNS(NS, 'path');
      path.setAttribute('class', cls);
      path.setAttribute('d', d.trim());
      if (cls === 'stroke') path.setAttribute('stroke', `url(#${gradientId})`);
      svg.append(path);
    }
    host.append(svg);

    // The warmest hour above the line, the coldest under it.
    const warm = known.reduce((a, b) => (b.t > a.t ? b : a));
    const cold = known.reduce((a, b) => (b.t < a.t ? b : a));
    const marks = Math.round(warm.t) === Math.round(cold.t) ? [[warm, 'is-high']] : [[warm, 'is-high'], [cold, 'is-low']];
    for (const [p, cls] of marks) {
      const tag = document.createElement('span');
      tag.className = `temp-tag ${cls}`;
      tag.textContent = label(p.t);
      tag.style.left = `${p.x}px`;
      tag.style.top = `${p.y}px`;
      host.append(tag);
    }
  }
  let tempLineSeq = 0;

  /**
   * A red line at the current minute.
   *
   * Drawn inside the column the moment falls in, so it lands in the right place
   * without this having to know anything about the chart's own padding.
   */
  function drawNowLine(columns, series) {
    const now = Date.now();
    const index = series.findIndex((entry) => {
      const startsAt = hourStart(entry.time);
      return now >= startsAt && now < startsAt + HOUR_MS;
    });
    if (index === -1 || !columns[index]) return; // the chart does not cover now

    const line = document.createElement('span');
    line.className = 'now-line';
    line.style.left = `${((now - hourStart(series[index].time)) / HOUR_MS) * 100}%`;
    columns[index].append(line);
  }

  /**
   * Mark spans of hours on the chart -- the best/worst stretches and any active
   * warning belong on the bars they describe, not in a panel of their own.
   *
   * @param ranges   [{start, end, kind, labels, hatched, color}] with ISO start/end
   * @param maxRows  overlapping ranges each need a row, and every row makes the
   *                 panel taller; past this many the rest becomes a "+n" chip
   */
  function drawRanges(host, series, ranges, trackClass, maxRows = 3) {
    const track = document.createElement('div');
    track.className = trackClass;

    // Work out which bars each range covers first, so overlapping ranges can be
    // given their own row instead of being drawn on top of each other.
    const placed = [];
    for (const range of ranges) {
      if (!range) continue;
      const from = new Date(range.start).getTime();
      // An open-ended warning runs to the end of what we are showing.
      const to = range.end ? new Date(range.end).getTime() : Infinity;

      const covered = series
        .map((entry, index) => ({ index, at: new Date(entry.time).getTime() }))
        .filter((item) => item.at >= from && item.at < to)
        .map((item) => item.index);
      if (!covered.length) continue;

      placed.push({ range, first: Math.min(...covered), last: Math.max(...covered) });
    }
    if (!placed.length) return false; // in force, but not over any hour we show

    // Greedy row packing: first row that has space at those hours.
    const rows = [];
    const overflow = [];
    for (const item of placed) {
      let row = rows.findIndex(
        (occupied) => !occupied.some((o) => item.first <= o.last && item.last >= o.first)
      );
      if (row === -1) {
        // Every extra row pushes the whole panel taller. Past a few of them the
        // annotations dwarf the bars they annotate, so the rest is counted
        // rather than drawn -- the warning list still carries all of them.
        if (rows.length >= maxRows) {
          overflow.push(item);
          continue;
        }
        rows.push([]);
        row = rows.length - 1;
      }
      rows[row].push(item);
      item.row = row;
    }

    const rowElements = rows.map(() => {
      const element = document.createElement('div');
      element.className = 'row';
      track.append(element);
      return element;
    });

    // In the DOM before the labels go in: fitting them needs real measurements.
    host.append(track);

    for (const { range, first, last, row } of placed) {
      if (row === undefined) continue;
      const span = document.createElement('span');
      span.className = `range ${range.kind || ''}${range.hatched ? ' hatched' : ''}`;
      const left = (first / series.length) * 100;
      const width = ((last + 1 - first) / series.length) * 100;
      span.style.left = `${left}%`;
      span.style.width = `${width}%`;
      if (range.color) span.style.setProperty('--c', range.color);
      if (range.title) span.title = range.title;
      rowElements[row].append(span);
      fitLabel(span, rowElements[row], range, left, width);
    }

    if (overflow.length) {
      const chip = document.createElement('span');
      chip.className = 'range more';
      chip.textContent = `+${overflow.length}`;
      chip.title = overflow
        .map(({ range }) => range.title || (range.labels || [])[0] || '')
        .filter(Boolean)
        .join('\n');
      rowElements[rowElements.length - 1].append(chip);
    }

    // The chart tells the stylesheet how many rows it drew, and the padding is
    // calculated from that -- three hard-coded steps used to leave a fourth row
    // of warnings lying across the bars.
    const drawn = String(rows.length);
    track.dataset.rows = drawn;
    host.style.setProperty(trackClass === 'warn-track' ? '--warn-rows' : '--range-rows', drawn);
    if (trackClass === 'warn-track') host.dataset.warnRows = drawn;
    return true;
  }

  /**
   * Fit a range's label to the band it sits in.
   *
   * A two-hour stretch is a sliver of a 24-hour chart and has no room for
   * "BEST 14:00 (2 PM) – 16:00 (4 PM)"; centred inside it, the text was clipped
   * at both ends and read as nothing at all. Try the variants longest first,
   * and if none of them fits, hang the label off whichever side has space.
   */
  function fitLabel(span, row, range, leftPct, widthPct) {
    const variants = range.labels && range.labels.length ? range.labels : [range.label || ''];
    const fits = () => span.scrollWidth <= span.clientWidth + 1;

    // Nothing to measure against (a chart drawn while its page is still
    // hidden): keep the full wording rather than banishing every label.
    if (!row.clientWidth) {
      span.textContent = variants[0];
      return;
    }

    for (const text of variants) {
      span.textContent = text;
      if (fits()) return;
    }

    span.textContent = ''; // even the shortest overflowed; the colour carries it
    span.classList.add('is-tight');

    const label = document.createElement('span');
    label.className = `range-label ${range.kind || ''}`;
    label.textContent = range.outsideLabel || variants[Math.min(1, variants.length - 1)];
    if (range.color) label.style.setProperty('--c', range.color);
    if (range.title) label.title = range.title;

    // Whichever side of the band has more room; the label is clamped to it so a
    // long one truncates instead of running off the end of the chart.
    const rightRoom = 100 - (leftPct + widthPct);
    if (rightRoom >= leftPct) {
      label.style.left = `calc(${leftPct + widthPct}% + 0.3em)`;
      label.style.maxWidth = `calc(${rightRoom}% - 0.6em)`;
    } else {
      label.style.right = `calc(${100 - leftPct}% + 0.3em)`;
      label.style.maxWidth = `calc(${leftPct}% - 0.6em)`;
    }
    row.append(label);
  }

  /**
   * Whether a warning is a danger to someone in a suit. Fog is not: DWD warns
   * for it because of traffic, and on foot in a fursuit it is cool, still and
   * dry. The server says so per warning (`hazard`); a payload from before that
   * field existed is judged by its kind.
   */
  function isHazard(warning) {
    if (!warning) return false;
    if (warning.hazard === false) return false;
    return warning.kind !== 'fog';
  }

  /**
   * Whether an official warning that is a real hazard is in force at any point
   * of [from, to) -- the hour the index panel is showing. An advance notice
   * (Vorabinformation) does not count: it is DWD saying severe weather is
   * possible, not that it is here. Neither does fog (see isHazard). A warning
   * without an end runs until DWD withdraws it.
   */
  function hazardDuring(warnings, from, to) {
    return (warnings || []).some((warning) => {
      if (warning.advance || !warning.start || !isHazard(warning)) return false;
      const start = new Date(warning.start).getTime();
      const end = warning.end ? new Date(warning.end).getTime() : Infinity;
      return start < to && end > from;
    });
  }

  /**
   * Turn warnings into chart ranges. A Vorabinformation is drawn hatched in red:
   * it is DWD flagging possible severe weather, not a warning in force, and the
   * two must not look alike.
   */
  function warningRanges(warnings, options = {}) {
    const { withLabel = true } = options;
    return (warnings || [])
      .filter((warning) => warning.start)
      .map((warning) => {
        const name = warning.event_en || warning.event;
        // Fog gets its own glyph rather than the alarm sign: listed, not raised.
        const mark = isHazard(warning) ? '⚠' : '≈';
        return {
          start: warning.start,
          end: warning.end,
          kind: 'warn',
          hatched: Boolean(warning.advance),
          // Harmless ones in the site's quiet lilac rather than DWD's yellow.
          color: warning.advance ? '#e53935' : isHazard(warning) ? warning.color : '#8f76f4',
          // Longest first; a one-hour warning keeps just the glyph, or moves
          // its wording out beside the band.
          labels: withLabel ? [`${mark} ${name}`, mark] : [''],
          outsideLabel: withLabel ? `${mark} ${name}` : '',
          title: [warning.event_en || warning.event, warning.headline].filter(Boolean).join('\n'),
        };
      });
  }

  /**
   * The furcasters' warnings as chart ranges (2026-11-21): on the same track
   * as DWD's, in their traffic light's colour with a dashed edge, so they
   * never pass for an official warning. Words only, no emojis.
   */
  function furcasterRanges(list, options = {}) {
    const { withLabel = true } = options;
    return (list || [])
      .filter((item) => item.start)
      .map((item) => ({
        start: item.start,
        end: item.end,
        kind: 'furcaster',
        color: item.color,
        labels: withLabel ? [item.title, 'Furcaster', ''] : [''],
        outsideLabel: withLabel ? item.title : '',
        title: `${item.title}\n${item.author}, furcaster`,
      }));
  }

  /* ------------------------------------------------------- one-line bars */

  /** Mix two #rrggbb colours, t = 0..1 of the way from a to b. */
  function mix(a, b, t) {
    const ha = normaliseHex(a);
    const hb = normaliseHex(b);
    if (!ha || !hb) return a;
    const out = [0, 2, 4].map((i) => {
      const x = parseInt(ha.slice(i, i + 2), 16);
      const y = parseInt(hb.slice(i, i + 2), 16);
      return Math.round(x + (y - x) * t)
        .toString(16)
        .padStart(2, '0');
    });
    return `#${out.join('')}`;
  }

  /* Temperature on the lab's colours: cold blue, cool mint, mild lime, warm
     amber, hot magenta. Fixed anchors in °C, so 20° is the same colour on every
     row and every day -- the scale says something on its own. */
  const TEMP_STOPS = [
    [-5, '#7fb2ff'],
    [6, '#07fdb3'],
    [15, '#c5f411'],
    [23, '#ffb02e'],
    [30, '#ff05cd'],
  ];

  function tempColor(celsius) {
    if (celsius === null || celsius === undefined || Number.isNaN(celsius)) return null;
    if (celsius <= TEMP_STOPS[0][0]) return TEMP_STOPS[0][1];
    for (let i = 1; i < TEMP_STOPS.length; i += 1) {
      const [hi, hiColor] = TEMP_STOPS[i];
      const [lo, loColor] = TEMP_STOPS[i - 1];
      if (celsius <= hi) return mix(loColor, hiColor, (celsius - lo) / (hi - lo));
    }
    return TEMP_STOPS[TEMP_STOPS.length - 1][1];
  }

  /* Rain chance as light blue whose strength is the chance itself: clear at 0,
     full from 80 % on -- by then it is a plan, not a possibility. */
  const RAIN_RGB = '124, 200, 255';
  const RAIN_FULL_AT = 80;

  function rainColor(percent) {
    if (percent === null || percent === undefined) return null;
    const alpha = Math.max(0, Math.min(1, percent / RAIN_FULL_AT));
    return `rgba(${RAIN_RGB}, ${alpha.toFixed(3)})`;
  }

  /**
   * A thick, rounded, one-line bar: one slot per hour, each its own colour.
   *
   * The same hours as a bar chart, folded into a single line -- the shape of a
   * day at a glance, small enough to sit in a row of a list or in somebody
   * else's sidebar. Hard edges between hours rather than a smooth fade: a fade
   * from green to amber passes through colours that are no band at all.
   *
   * @param host     element to draw into (cleared first)
   * @param slots    [{time, score?, ...}] one per hour, in order
   * @param options  color     - slot -> CSS colour, or null for "no data"
   *                 markNow   - dim the hours gone by and mark this minute
   *                 range     - {start, end} ISO: the hours that matter; the
   *                             rest is drawn as margin either side
   *                 title     - slot -> tooltip text for the whole bar's label
   *                 label     - accessible name for the bar
   */
  function renderPill(host, slots, options = {}) {
    const { color = (slot) => (slot.score === null || slot.score === undefined ? null : slot.color || scoreColor(slot.score)) } = options;
    host.innerHTML = '';
    host.classList.add('pill');
    if (!slots || !slots.length) return;

    const n = slots.length;
    const stops = [];
    slots.forEach((slot, index) => {
      const c = color(slot) || 'transparent';
      const a = ((index / n) * 100).toFixed(3);
      const b = (((index + 1) / n) * 100).toFixed(3);
      stops.push(`${c} ${a}%`, `${c} ${b}%`);
    });
    const fill = document.createElement('span');
    fill.className = 'pill-fill';
    fill.style.backgroundImage = `linear-gradient(90deg, ${stops.join(', ')})`;
    host.append(fill);

    const first = hourStart(slots[0].time);
    const span = n * HOUR_MS;
    const at = (ms) => Math.max(0, Math.min(100, ((ms - first) / span) * 100));

    if (options.range) {
      const left = at(new Date(options.range.start).getTime());
      const right = at(new Date(options.range.end).getTime());
      if (left > 0) {
        const before = document.createElement('span');
        before.className = 'pill-margin';
        before.style.left = '0';
        before.style.width = `${left}%`;
        host.append(before);
      }
      if (right < 100) {
        const after = document.createElement('span');
        after.className = 'pill-margin';
        after.style.left = `${right}%`;
        after.style.width = `${100 - right}%`;
        host.append(after);
      }
      const core = document.createElement('span');
      core.className = 'pill-range';
      core.style.left = `${left}%`;
      core.style.width = `${right - left}%`;
      host.append(core);
    }

    if (options.markNow) {
      const now = Date.now();
      if (now > first) {
        const past = document.createElement('span');
        past.className = 'pill-past';
        past.style.width = `${at(now)}%`;
        host.append(past);
      }
      if (now >= first && now < first + span) {
        const tick = document.createElement('span');
        tick.className = 'pill-now';
        tick.style.left = `${at(now)}%`;
        host.append(tick);
      }
    }
    if (options.label) {
      host.setAttribute('role', 'img');
      host.setAttribute('aria-label', options.label);
    }
  }

  /* The server names the sky with an emoji; every system draws those its own
     way. These are the same picture everywhere (Meteocons by Bas Milius, MIT,
     static/icons/weather). An emoji without one stays an emoji. */
  const SKY = {
    '☀': 'clear-day',
    '🌙': 'clear-night',
    '🌤': 'mostly-clear-day',
    '⛅': 'partly-cloudy-day',
    '☁': 'overcast',
    '🌫': 'fog',
    '🧊': 'sleet',
    '🌦': 'partly-cloudy-day-rain',
    '🌧': 'overcast-rain',
    '🌨': 'overcast-snow',
    '❄': 'snow',
    '⛈': 'thunderstorms-overcast-rain',
  };

  /* The Meteocons, as they come (settled 2026-12-21, ab.js "sky"; our own
     drawings from round 7 stay in static/icons/drawn, unused for the sky). */
  const skyPath = (name) => `/icons/weather/${name}.svg`;

  /* By night the moon (2026-12-21: at night "now" showed a sun, and December
     evenings suns). The server picks a moon by a fixed clock (06:00-21:00 is
     day); here the sun itself decides, at the place, so a winter evening
     is dark and a summer one light. The night icons with a cloud are put
     together from the set's own moon (static/icons/weather/LICENSE). */
  const NIGHT = {
    'clear-day': 'clear-night',
    'mostly-clear-day': 'mostly-clear-night',
    'partly-cloudy-day': 'partly-cloudy-night',
    'partly-cloudy-day-rain': 'partly-cloudy-night-rain',
  };
  const DAY = Object.keys(NIGHT).reduce((map, key) => Object.assign(map, { [NIGHT[key]]: key }), {});
  /* The sky by its weather code, by day: the server's night emoji lose the
     difference between a few clouds and many (code 2 is "overcast" by night). */
  const CODE_SKY = { 0: '☀', 1: '🌤', 2: '⛅', 61: '🌦', 80: '🌦' };

  let place = null; // {latitude, longitude} of the page's forecast
  function setPlace(where) {
    place = where && Number.isFinite(where.latitude) && Number.isFinite(where.longitude) ? where : null;
  }

  /** How high the sun stands, in degrees, at `ms` over a place: the low-precision
      solar position of SunCalc and NOAA (static/sun.js has the rise and set). */
  function sunAltitude(ms, latitude, longitude) {
    const RAD = Math.PI / 180;
    const d = ms / 86400000 - 0.5 + 2440588 - 2451545;
    const M = RAD * (357.5291 + 0.98560028 * d);
    const L = M + RAD * (1.9148 * Math.sin(M) + 0.02 * Math.sin(2 * M) + 0.0003 * Math.sin(3 * M)) + RAD * 102.9372 + Math.PI;
    const tilt = RAD * 23.4397;
    const dec = Math.asin(Math.sin(tilt) * Math.sin(L));
    const ra = Math.atan2(Math.sin(L) * Math.cos(tilt), Math.cos(L));
    const H = RAD * (280.16 + 360.9856235 * d) + RAD * longitude - ra;
    const phi = RAD * latitude;
    return Math.asin(Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(H)) / RAD;
  }

  /** Whether an hour is dark: the data's own is_day when it has one, else the
      sun at the middle of the hour. Null when neither can say. */
  function isDark(entry) {
    if (!entry) return null;
    if (typeof entry.is_day === 'boolean' || entry.is_day === 0 || entry.is_day === 1) return !entry.is_day;
    if (!place || !entry.time) return null;
    return sunAltitude(hourStart(entry.time) + HOUR_MS / 2, place.latitude, place.longitude) < -0.833;
  }

  /** The sky of an hour as the day would draw it: by its weather code where
      it has one, so hours by day and by night can be counted together. */
  function daySky(entry) {
    const code = entry && entry.weather && entry.weather.code;
    const icon = String((entry && (entry.icon || (entry.weather && entry.weather.icon))) || '').replace(/\uFE0F/g, '');
    if (CODE_SKY[code]) return CODE_SKY[code];
    return icon === '🌙' ? '☀' : icon;
  }

  /** The drop behind a chance of rain, drawn, never an emoji. */
  function drop() {
    const mark = document.createElement('span');
    mark.className = 'drop-mark';
    mark.setAttribute('aria-hidden', 'true');
    return mark;
  }

  /** Put the sky into ``host``; it is as large as the host's text. With
      ``night`` true the moon's version, with false the sun's; left out, the
      icon as it is. */
  function paintSky(host, icon, text, night) {
    if (!host) return host;
    host.textContent = '';
    let name = SKY[String(icon || '').replace(/\uFE0F/g, '')];
    if (name && night === true) name = NIGHT[name] || name;
    else if (name && night === false) name = DAY[name] || name;
    // has-sky / is-night-sky: the day theme puts each drawn sky on a small
    // block of sky blue (night icons on a deeper one); plain.css, 2026-12-21.
    host.classList.toggle('has-sky', !!name);
    // A night sky with no night drawing (overcast, snow) is still dark.
    host.classList.toggle('is-night-sky', !!name && (night === true || /night/.test(name)));
    if (!name) {
      host.textContent = icon || '';
      return host;
    }
    const img = document.createElement('img');
    img.className = 'sky-img';
    img.src = skyPath(name);
    img.alt = text || '';
    img.draggable = false;
    if (text) host.title = text;
    host.append(img);
    return host;
  }

  return {
    paintSky,
    setPlace,
    sunAltitude,
    isDark,
    daySky,
    drop,
    scoreColor,
    tempColor,
    rainColor,
    renderPill,
    isHazard,
    scoreLabel,
    band,
    contrastText,
    luminance,
    hourStart,
    outlook,
    renderStrip,
    warningRanges,
    furcasterRanges,
    hazardDuring,
    bands,
    setBands,
  };
})();
