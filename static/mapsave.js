/* Save a model map as a picture (2026-12-31).

   The map as it is on the screen, in double resolution. The field paints
   itself (fieldlayer.js picture); the city names and the event's dot are
   elements of the page, so they are drawn again here where they stand. At the
   bottom left, partly transparent on the map: the site's name, and under it what
   the map shows, for when, and whose data (2027-01-01, the owner; it was a
   white strip under the map).

   FW_MAPSAVE.save(map, field, { what, source, name, spot }) -> Promise
     what, source  the two texts
     name          the file's name, without .png
     spot          [lat, lon] of the event's dot, or null
   ES2018. */
window.FW_MAPSAVE = (function () {
  'use strict';

  const SCALE = 2;
  const TEXT = 11; // px
  const ROW = 15;
  const EDGE = 8;
  const LOGO = 20;
  const SEEN = 0.8; // how much of the mark covers the map
  const DARK = 'rgba(0, 0, 0, 0.75)'; // around the white, for a pale map

  function write(ctx, text, x, y, ink, halo) {
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 3;
    ctx.strokeStyle = halo;
    ctx.fillStyle = ink;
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
      const box = name.getBoundingClientRect();
      const style = getComputedStyle(name);
      ctx.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      write(ctx, name.textContent, box.left - origin.left, box.top + box.height / 2 - origin.top, style.color, halo);
    }
  }

  function layer(width, height) {
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(width * SCALE);
    canvas.height = Math.round(height * SCALE);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
    return { canvas, ctx };
  }

  /** The logo in white: its file is black or white with the system's theme. */
  function whiteLogo(logo) {
    const { canvas, ctx } = layer(LOGO, LOGO);
    ctx.drawImage(logo, 0, 0, LOGO, LOGO);
    ctx.globalCompositeOperation = 'source-in';
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, LOGO, LOGO);
    return canvas;
  }

  /** The site's name and the texts under it. Drawn solid on a layer of their
      own and laid on as one, so that letters and their halo do not add up. */
  function mark(host, texts, width, height) {
    const { canvas, ctx } = layer(width, height);
    const family = getComputedStyle(document.body).fontFamily;
    ctx.font = `650 ${TEXT}px ${family}`;
    const whole = texts.join(', ');
    const rows = ctx.measureText(whole).width + 2 * EDGE <= width ? [whole] : texts;
    rows.forEach((text, i) => {
      write(ctx, text, EDGE, height - EDGE / 2 - ROW * (rows.length - i - 0.5), '#fff', DARK);
    });
    const y = height - EDGE / 2 - ROW * rows.length - LOGO / 2;
    const logo = host.querySelector('.fw-watermark img');
    if (logo && logo.complete && logo.naturalWidth) {
      ctx.shadowColor = DARK;
      ctx.shadowBlur = 2 * SCALE;
      ctx.drawImage(whiteLogo(logo), EDGE, y - LOGO / 2, LOGO, LOGO);
      ctx.shadowColor = 'transparent';
    }
    ctx.font = `700 15px ${family}`;
    write(ctx, 'Weatherfur', EDGE + LOGO + 5, y, '#fff', DARK);
    return canvas;
  }

  async function save(map, field, line) {
    const host = map.getContainer();
    const origin = host.getBoundingClientRect();
    const { x: width, y: height } = map.getSize();
    const { canvas: paper, ctx } = layer(width, height);
    ctx.drawImage(field.picture(SCALE), 0, 0, width, height);
    cities(ctx, host, origin);
    if (line.spot) {
      const at = map.latLngToContainerPoint(line.spot);
      disc(ctx, at.x, at.y, 6, '#fff', '#f13ca3');
    }
    ctx.globalAlpha = SEEN;
    ctx.drawImage(mark(host, [line.what, line.source], width, height), 0, 0, width, height);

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
