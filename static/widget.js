/* The widget builder on /widget: turns the form into the widget's address,
   shows the real widget for it, and writes the two snippets.

   The preview can be resized by hand (2026-11-21): its right edge sets the
   width, its corner the width and the shape. The width goes into the Width
   setting and the snippet; squashing it flat makes it the banner strip,
   pulling it tall again the card.

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

(function () {
  const form = document.getElementById('builder');
  if (!form) return;
  const origin = location.protocol === 'file:' ? 'https://weatherfur.org' : location.origin;
  const where = form.where;
  const placeRow = form.querySelector('[data-place]');
  const rangedLabel = document.getElementById('ranged-label');

  const pad = (n) => (n < 10 ? '0' : '') + n;
  const localInput = (date) =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:00`;

  // A sensible first range: tomorrow afternoon.
  const t = new Date(Date.now() + 24 * 3600 * 1000);
  t.setHours(14, 0, 0, 0);
  form.start.value = localInput(t);
  t.setHours(18);
  form.end.value = localInput(t);

  function widgetUrl() {
    const q = new URLSearchParams();
    const choice = where.value;
    if (choice === 'place') {
      if (form.lat.value && form.lon.value) {
        q.set('lat', Number(form.lat.value).toFixed(4));
        q.set('lon', Number(form.lon.value).toFixed(4));
      }
    } else if (choice) {
      q.set('event', choice);
    }
    if (form.ranged.checked && form.start.value && form.end.value) {
      q.set('start', form.start.value);
      q.set('end', form.end.value);
      if (form.margin.value !== '4') q.set('margin', form.margin.value);
    }
    if (form.title.value.trim()) q.set('title', form.title.value.trim());
    q.set('lang', form.lang.value);
    if (form.theme.value !== 'dark') q.set('theme', form.theme.value);
    if (form.accentOn.checked) q.set('accent', form.accent.value.replace('#', ''));
    if (form.nobg.checked) q.set('bg', 'none');
    else if (form.bgOn.checked) q.set('bg', form.bg.value.replace('#', ''));
    if (form.layout.value !== 'card') q.set('layout', form.layout.value);
    if (form.units.value !== 'C') q.set('units', form.units.value);
    if (form.clock.value !== '24') q.set('clock', form.clock.value);
    if (!form.mascot.checked) q.set('mascot', '0');
    // Your own look (2026-11-29): only what differs from the default.
    if (form.font.value !== 'site') q.set('font', form.font.value);
    if (form.size.value !== 'm') q.set('size', form.size.value);
    if (form.density.value !== 'cozy') q.set('density', form.density.value);
    if (form.radius.value !== '20') q.set('radius', form.radius.value);
    if (!form.border.checked) q.set('border', '0');
    if (!form.pattern.checked) q.set('pattern', '0');
    const hidden = Array.prototype.filter.call(form.querySelectorAll('input[name="part"]'), (box) => !box.checked).map((box) => box.value);
    if (hidden.length) q.set('hide', hidden.join(','));
    q.set('id', 'efweather');
    return `${origin}/embed?${q.toString()}`;
  }

  /* The preview wears the design variants picked in the test panel
     (static/ab.js); the snippet never carries them. */
  function previewUrl(url) {
    const ab = window.FW_AB;
    if (!ab || !ab.testing) return url;
    const q = new URLSearchParams();
    q.set('ab', '');
    for (const exp of ab.EXPERIMENTS) {
      if (exp.pages && exp.pages.indexOf('/embed') !== -1) q.set(exp.key, ab.get(exp.key));
    }
    return `${url}&${q.toString()}`;
  }

  const box = document.getElementById('preview-box');
  const frame = document.getElementById('preview-frame');
  const sizeLabel = document.getElementById('preview-size');
  const MIN_WIDTH = 160;
  const MAX_WIDTH = 960;
  // Pulled flatter than this, a card becomes the strip; taller, a card again.
  const TO_BAR = 150;
  const TO_CARD = 210;

  const isBar = () => form.layout.value === 'bar';
  const isMini = () => form.layout.value === 'mini';
  const defaultWidth = () => (isBar() ? 760 : isMini() ? 220 : 480);
  const guessHeight = () => (isBar() ? 72 : isMini() ? 150 : 380);
  function chosenWidth() {
    const typed = Math.round(Number(form.width.value));
    return typed ? Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, typed)) : defaultWidth();
  }

  let timer = null;
  let shownLayout = null;
  let reported = null;
  let dragging = null;

  function showSize() {
    if (!sizeLabel) return;
    sizeLabel.innerHTML = '';
    const b = document.createElement('b');
    b.textContent = `${Math.round(box.offsetWidth)} × ${Math.round(frame.offsetHeight)} px`;
    sizeLabel.append(b);
  }

  function update() {
    const bar = isBar();
    const width = chosenWidth();
    form.width.placeholder = String(defaultWidth());
    const url = widgetUrl();
    // Before the widget has reported its own height, the snippet's guess.
    const height = guessHeight();
    document.getElementById('snippet-frame').textContent =
      `<iframe id="efweather" src="${url.replace(/"/g, '%22')}"\n` +
      '        title="Weatherfur" loading="lazy"\n' +
      `        style="border:0;width:100%;max-width:${width}px;height:${height}px;color-scheme:normal"></iframe>`;
    document.getElementById('snippet-height').textContent =
      '<script>\n' +
      '  addEventListener("message", function (e) {\n' +
      `    if (e.origin !== "${origin}" || !e.data || e.data.type !== "efweather:height") return;\n` +
      '    var frame = document.getElementById(e.data.id || "efweather");\n' +
      '    if (frame) frame.style.height = e.data.height + "px";\n' +
      '  });\n' +
      '<\/script>';
    if (!dragging) box.style.width = `${width}px`;
    // A new shape starts from its guess until the widget says otherwise.
    if (shownLayout !== form.layout.value) {
      shownLayout = form.layout.value;
      reported = null;
      if (!dragging) frame.style.height = `${height}px`;
    }
    clearTimeout(timer);
    timer = setTimeout(() => {
      const shown = previewUrl(url);
      if (frame.getAttribute('src') !== shown) frame.setAttribute('src', shown);
    }, 350);
    showSize();
  }

  // The preview sizes itself the same way the snippet tells others to,
  // except while it is being dragged: then the hand decides.
  addEventListener('message', (e) => {
    if (e.origin !== location.origin || !e.data || e.data.type !== 'efweather:height') return;
    reported = e.data.height;
    if (!dragging) {
      frame.style.height = `${reported}px`;
      setTimeout(showSize, 220);
    }
  });

  /** The widest the stage lets the widget be. */
  function roomWidth() {
    const stage = box.parentElement;
    const style = getComputedStyle(stage);
    return stage.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  }

  function startDrag(event) {
    const grip = event.currentTarget;
    event.preventDefault();
    grip.setPointerCapture(event.pointerId);
    dragging = {
      corner: grip.dataset.grip === 'se',
      x: event.clientX,
      y: event.clientY,
      width: box.offsetWidth,
      height: frame.offsetHeight,
    };
    box.classList.add('is-dragging');
  }

  function moveDrag(event) {
    if (!dragging) return;
    const most = Math.min(MAX_WIDTH, roomWidth());
    const width = Math.max(MIN_WIDTH, Math.min(most, dragging.width + event.clientX - dragging.x));
    box.style.width = `${width}px`;
    form.width.value = String(Math.round(width / 10) * 10);
    if (dragging.corner) {
      const height = Math.max(56, dragging.height + event.clientY - dragging.y);
      frame.style.height = `${height}px`;
      if (!isBar() && height < TO_BAR) form.layout.value = 'bar';
      else if (isBar() && height > TO_CARD) form.layout.value = 'card';
    }
    update();
  }

  function endDrag() {
    if (!dragging) return;
    dragging = null;
    box.classList.remove('is-dragging');
    // Let go: the widget's own height again, or the shape's guess.
    frame.style.height = `${reported || guessHeight()}px`;
    update();
  }

  for (const grip of box.querySelectorAll('.grip')) {
    grip.addEventListener('pointerdown', startDrag);
    grip.addEventListener('pointermove', moveDrag);
    grip.addEventListener('pointerup', endDrag);
    grip.addEventListener('pointercancel', endDrag);
  }
  addEventListener('resize', showSize);

  // An event brings its own hours; a place or the default location has none,
  // so the label says what an unticked box means.
  function showWhere() {
    const place = where.value === 'place';
    placeRow.hidden = !place;
    rangedLabel.textContent = where.value && !place
      ? "My own time range, instead of the event's hours"
      : 'My own time range, instead of the next 24 hours';
  }

  // The events this site knows, as the first choices. Without them the
  // builder still works for the default location and any place.
  async function loadEvents() {
    try {
      const response = await fetch('/api/events?lang=en');
      if (!response.ok) return;
      const data = await response.json();
      const events = (data.events || []).filter((e) => e.slug && e.name);
      if (!events.length) return;
      known = events;
      const group = document.createElement('optgroup');
      group.label = 'Events';
      for (const event of events) {
        const option = document.createElement('option');
        option.value = event.slug;
        option.textContent = event.sample ? `${event.name} (sample)` : event.name;
        group.append(option);
      }
      where.insertBefore(group, where.firstChild);
      const featured = data.featured && data.featured.slug;
      where.value = events.some((e) => e.slug === featured) ? featured : events[0].slug;
      showWhere();
      update();
    } catch (error) {
      // Offline or rate limited: the two fixed choices remain.
    }
  }

  // Each colour as a picker and as hex text, kept in step; either one can be
  // typed into, and both are off until their box is ticked.
  [['accentOn', 'accent', 'accentHex'], ['bgOn', 'bg', 'bgHex']].forEach(([onName, pickName, textName]) => {
    const on = form[onName];
    const picker = form[pickName];
    const text = form[textName];
    on.addEventListener('change', () => {
      picker.disabled = text.disabled = !on.checked;
    });
    picker.addEventListener('input', () => { text.value = picker.value; });
    text.addEventListener('input', () => {
      let value = text.value.trim();
      if (value.charAt(0) !== '#') value = `#${value}`;
      if (/^#[0-9a-f]{6}$/i.test(value)) picker.value = value.toLowerCase();
    });
  });

  /* Starting points: each sets the look fields, which stay editable. */
  const PRESETS = {
    standard: { font: 'site', size: 'm', density: 'cozy', radius: 20, border: true, pattern: true, mascot: true, layout: 'card', hide: [] },
    clean: { font: 'system', size: 'm', density: 'cozy', radius: 12, border: false, pattern: false, mascot: false, layout: 'card', hide: ['brand', 'eyebrow', 'source', 'readout'] },
    compact: { font: 'system', size: 's', density: 'compact', radius: 10, border: true, pattern: false, mascot: false, layout: 'card', hide: ['eyebrow', 'source', 'axis', 'readout', 'foot'] },
    bold: { font: 'rounded', size: 'l', density: 'roomy', radius: 28, border: true, pattern: true, mascot: true, layout: 'card', hide: [] },
    badge: { font: 'site', size: 'm', density: 'compact', radius: 16, border: true, pattern: false, mascot: false, layout: 'mini', hide: [] },
  };
  for (const button of document.querySelectorAll('[data-preset]')) {
    button.addEventListener('click', () => {
      const p = PRESETS[button.dataset.preset];
      if (!p) return;
      form.font.value = p.font;
      form.size.value = p.size;
      form.density.value = p.density;
      form.radius.value = String(p.radius);
      form.border.checked = p.border;
      form.pattern.checked = p.pattern;
      form.mascot.checked = p.mascot;
      form.layout.value = p.layout;
      form.width.value = '';
      for (const box of form.querySelectorAll('input[name="part"]')) box.checked = p.hide.indexOf(box.value) === -1;
      for (const other of document.querySelectorAll('[data-preset]')) other.classList.toggle('is-primary', other === button);
      syncRadius();
      update();
    });
  }

  const radiusOut = document.getElementById('radius-out');
  function syncRadius() {
    if (radiusOut) radiusOut.textContent = form.radius.value;
  }
  form.radius.addEventListener('input', syncRadius);

  // No card and a card colour cannot both be: the first wins.
  form.nobg.addEventListener('change', () => {
    if (form.nobg.checked) {
      form.bgOn.checked = false;
      form.bg.disabled = form.bgHex.disabled = true;
    }
    form.bgOn.disabled = form.nobg.checked;
  });

  // The crystal ball, to see it: two months ahead, three days, at a place
  // in Europe (it is only there): the chosen event if it is, else the first
  // European one.
  let known = [];
  const inEurope = (lat, lon) => lat >= 34 && lat <= 72 && lon >= -25 && lon <= 45;
  const tryCrystal = document.getElementById('try-crystal');
  if (tryCrystal) {
    tryCrystal.addEventListener('click', () => {
      const located = (e) => e && e.location && typeof e.location.latitude === 'number';
      const chosen = known.find((e) => e.slug === where.value);
      if (where.value !== 'place' && !(located(chosen) && inEurope(chosen.location.latitude, chosen.location.longitude))) {
        const european = known.find((e) => located(e) && inEurope(e.location.latitude, e.location.longitude));
        if (european) {
          where.value = european.slug;
          showWhere();
        }
      }
      const from = new Date(Date.now() + 60 * 24 * 3600 * 1000);
      from.setHours(0, 0, 0, 0);
      const to = new Date(from.getTime() + 3 * 24 * 3600 * 1000);
      form.ranged.checked = true;
      form.start.disabled = form.end.disabled = form.margin.disabled = false;
      form.start.value = localInput(from);
      form.end.value = localInput(to);
      form.margin.value = '0';
      update();
    });
  }

  where.addEventListener('change', () => {
    showWhere();
    if (where.value === 'place') form.lat.focus();
  });
  form.ranged.addEventListener('change', () => {
    form.start.disabled = form.end.disabled = form.margin.disabled = !form.ranged.checked;
  });
  form.addEventListener('input', update);
  form.addEventListener('change', update);
  form.addEventListener('submit', (e) => e.preventDefault());

  for (const button of document.querySelectorAll('.copy')) {
    button.addEventListener('click', () => {
      const text = document.getElementById(button.dataset.copy).textContent;
      const done = () => {
        button.textContent = 'Copied';
        setTimeout(() => { button.textContent = 'Copy'; }, 1500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, () => {});
    });
  }

  if (window.FW_AB) window.FW_AB.onChange(update);

  showWhere();
  update();
  loadEvents();
})();
