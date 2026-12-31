/* Save a model map as a picture (2026-12-31).

   The map as it is on the screen, in double resolution, and under it one
   narrow line: what it shows and for when on the left, whose data on the
   right. The field paints itself (fieldlayer.js picture); the city names, the
   event's dot and the site's name are elements of the page, so they are drawn
   again here where they stand.

   FW_MAPSAVE.save(map, field, { left, right, name, spot }) -> Promise
     left, right   the line's two texts
     name          the file's name, without .png
     spot          [lat, lon] of the event's dot, or null
   ES2018. */
window.FW_MAPSAVE = (function () {
  'use strict';

  const SCALE = 2;
  const TEXT = [11, 10, 9]; // px: smaller before it takes a second row
  const ROW = 16;
  const EDGE = 8;

  /** A text where the page has it, in the font and colour it has there. */
  function write(ctx, text, at, style, origin, halo) {
    ctx.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 3;
    ctx.strokeStyle = halo;
    ctx.fillStyle = style.color;
    const x = at.left - origin.left;
    const y = at.top + at.height / 2 - origin.top;
    ctx.strokeText(text, x, y);
    ctx.fillText(text, x, y);
  }

  function disc(ctx, x, y, radius, fill, edge) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.fillStyle = fill;
    ctx.fill();
    if (!edge) return;
    ctx.lineWidth = 2;
    ctx.strokeStyle = edge;
    ctx.stroke();
  }

  function cities(ctx, host, origin) {
    const halo = getComputedStyle(document.documentElement).getPropertyValue('--map-halo').trim() || '#000';
    for (const city of host.querySelectorAll('.fw-city')) {
      const dot = city.querySelector('i');
      const at = dot.getBoundingClientRect();
      disc(ctx, at.left + at.width / 2 - origin.left, at.top + at.height / 2 - origin.top, at.width / 2, getComputedStyle(dot).backgroundColor);
      const name = city.querySelector('span');
      write(ctx, name.textContent, name.getBoundingClientRect(), getComputedStyle(name), origin, halo);
    }
  }

  function siteName(ctx, host, origin) {
    const mark = host.querySelector('.fw-watermark');
    if (!mark) return;
    const logo = mark.querySelector('img');
    const at = logo.getBoundingClientRect();
    if (logo.complete && logo.naturalWidth) ctx.drawImage(logo, at.left - origin.left, at.top - origin.top, at.width, at.height);
    // "Weather" and "fur" have a colour each.
    const words = mark.querySelector('span');
    const range = document.createRange();
    for (const part of [words.firstChild, words.querySelector('b')]) {
      range.selectNodeContents(part);
      const style = getComputedStyle(part.nodeType === 1 ? part : words);
      write(ctx, part.textContent, range.getBoundingClientRect(), style, origin, 'rgba(0, 0, 0, 0.6)');
    }
  }

  /** The texts side by side, or one above the other on a phone's map. */
  function layout(ctx, line, width) {
    const family = getComputedStyle(document.body).fontFamily;
    for (const size of TEXT) {
      const font = `${size}px ${family}`;
      ctx.font = font;
      const needs = ctx.measureText(line.left).width + ctx.measureText(line.right).width + 3 * EDGE;
      if (needs <= width) return { font, texts: [[line.left, line.right]] };
    }
    return { font: `${TEXT[0]}px ${family}`, texts: [[line.left], [line.right]] };
  }

  async function save(map, field, line) {
    const host = map.getContainer();
    const origin = host.getBoundingClientRect();
    const { x: width, y: height } = map.getSize();
    const picture = field.picture(SCALE);

    const paper = document.createElement('canvas');
    const ctx = paper.getContext('2d');
    const { font, texts } = layout(ctx, line, width);
    paper.width = picture.width;
    paper.height = picture.height + ROW * texts.length * SCALE;
    ctx.drawImage(picture, 0, 0);
    ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
    cities(ctx, host, origin);
    if (line.spot) {
      const at = map.latLngToContainerPoint(line.spot);
      disc(ctx, at.x, at.y, 6, '#fff', '#f13ca3');
    }
    siteName(ctx, host, origin);

    // Dark on white in both themes: it goes into chats and documents.
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, height, width, ROW * texts.length);
    ctx.fillStyle = '#1b1f2a';
    ctx.font = font;
    ctx.textBaseline = 'middle';
    texts.forEach(([first, second], i) => {
      const y = height + ROW * (i + 0.5);
      ctx.textAlign = 'left';
      ctx.fillText(first, EDGE, y, width - 2 * EDGE);
      if (!second) return;
      ctx.textAlign = 'right';
      ctx.fillText(second, width - EDGE, y);
    });

    const blob = await new Promise((done) => paper.toBlob(done, 'image/png'));
    if (!blob) throw new Error('no picture');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `${line.name}.png`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }

  return { save };
})();
