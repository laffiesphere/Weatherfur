/* The mascot on the index panel.

   Shared by the public page and the ConOps board. A still picture (an
   animated GIF works too) on the right of the panel, beside the score, with
   its top over the edge. It carries one picture per band of the index --
   config.json says which file is which -- and swaps to the band of whatever
   hour the panel is showing, so it looks as happy or as miserable as the
   weather. Where it sits is the stylesheet's business (.mascot).

   Decoration only: hidden from screen readers, and it never takes a click. */

window.EFW_MASCOT = (function () {
  function attach(panel) {
    if (!panel) return null;

    const host = document.createElement('div');
    host.className = 'mascot';
    host.setAttribute('aria-hidden', 'true');
    host.hidden = true; // until a picture is asked for
    const img = document.createElement('img');
    img.alt = '';
    img.decoding = 'async';
    img.draggable = false;
    host.append(img);
    panel.append(host);

    let current = '';
    let off = false; // switched off in config.json (hide)

    return {
      /** Show the picture for this band. Loaded before it replaces the old one,
          so the corner is never empty in between. The stand-in drawing
          (placeholder.svg, a dashed box) is never shown: a band nobody drew
          leaves the corner empty (2026-12-21). */
      show(url, band) {
        host.dataset.band = band || '';
        const stand = !url || /(^|\/)placeholder\.svg$/.test(url);
        host.hidden = off || stand;
        panel.classList.toggle('has-mascot', !host.hidden);
        if (stand) {
          current = '';
          img.removeAttribute('src');
          return;
        }
        if (url === current) return;
        current = url;
        const next = new Image();
        next.onload = () => {
          if (current !== url) return; // a newer one was asked for meanwhile
          if (!img.getAttribute('src')) {
            img.src = url; // the first picture just appears
            return;
          }
          // Fade the old mood out, swap, and fade the new one in (the timing
          // is the stylesheet's transition on .is-fading).
          img.classList.add('is-fading');
          setTimeout(() => {
            if (current !== url) return;
            img.src = url;
            img.classList.remove('is-fading');
          }, 200);
        };
        next.onerror = () => console.warn('EFW: mascot picture missing', url);
        next.src = url;
      },
      hide(hidden) {
        off = Boolean(hidden);
        host.hidden = off || !current;
        panel.classList.toggle('has-mascot', !host.hidden);
      },
    };
  }

  return { attach };
})();
