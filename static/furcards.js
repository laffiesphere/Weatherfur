/* The furcasters as cards from a collectible card game (from overview.js,
   2026-12-04): drawn in the hand on the front page and beside each
   furcaster's own words on /furcasters. Who they are:
   static/furcasters/furcasters.json. Needs i18n.js. ES2018. */
const FW_FURCARD = (() => {
  'use strict';

  const T = (key, values) => EFW_I18N.T(key, values);
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /** A card's stars are its furcaster's degree in meteorology. */
  const DEGREES = { hobby: 1, bachelor: 2, master: 3 };

  /** The fonts for a name (app/desk/furcards.py FONTS): its label, and how wide a
      letter is in it (in em), so a long name is set smaller, not cut off. */
  const FONTS = {
    '': ['Signika', 0.6], fredoka: ['Fredoka', 0.6], bangers: ['Bangers', 0.5], bebas: ['Bebas Neue', 0.44],
    marker: ['Marker', 0.7], pacifico: ['Pacifico', 0.56], orbitron: ['Orbitron', 0.88], pixel: ['Pixel', 1.04],
    cinzel: ['Cinzel', 0.78],
  };

  /* Code 128: the widths of bar, gap, bar ... for each value; 105 starts a code
     of digit pairs. */
  const CODE128 = ('212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 ' +
    '113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 ' +
    '212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 ' +
    '113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 ' +
    '314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 ' +
    '241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 ' +
    '214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 ' +
    '211232').split(' ');

  /** The card's number as a real barcode (Code 128, four digits). */
  function barcode(number) {
    const digits = String(Math.max(0, Math.min(9999, Number(number) || 0))).padStart(4, '0');
    const pairs = [Number(digits.slice(0, 2)), Number(digits.slice(2))];
    const check = (105 + pairs[0] + 2 * pairs[1]) % 103;
    let x = 0;
    let bars = '';
    for (const widths of [105, pairs[0], pairs[1], check].map((value) => CODE128[value]).concat('2331112')) {
      widths.split('').forEach((width, index) => {
        if (index % 2 === 0) bars += `M${x} 0h${width}v10h-${width}z`;
        x += Number(width);
      });
    }
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', `0 0 ${x} 10`);
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('class', 'tcg-code');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', bars);
    svg.append(path);
    return svg;
  }

  /** One card. The article is the card's place in the hand: it turns with
      the fan and takes the pointer, but never moves, so a card pulled out
      does not slip away from the pointer and drop back. Its inside
      (.tcg-body) is what moves. Without `who` the face is unknown (? ? ?);
      with it, a furcaster from static/furcasters/furcasters.json. `stars` is
      the degree: 1 hobby meteorologist, 2 bachelor, 3 master. */
  function draw(number, rank, who) {
    const stars = (who && DEGREES[who.degree]) || rank;
    const card = el('article', who ? 'tcg-card is-known' : 'tcg-card is-mystery');
    card.setAttribute('role', 'listitem');
    card.tabIndex = 0;
    const body = el('div', 'tcg-body');
    const frame = el('div', 'tcg-frame');
    const head = el('header', 'tcg-head');
    let name;
    if (who && who.slug) {
      card.dataset.page = `/furcasters#${who.slug}`;
      name = el('a', 'tcg-name', who.name);
      name.href = card.dataset.page;
    } else {
      name = el('b', 'tcg-name', who ? who.name : '? ? ?');
    }
    const font = who && FONTS[who.font] ? who.font : '';
    if (font) name.dataset.font = font;
    name.style.setProperty('--ems', (Math.max(4, name.textContent.length) * FONTS[font][1]).toFixed(2));
    head.append(name, el('span', 'tcg-mark holo-logo'));
    const art = el('div', 'tcg-art');
    if (who && who.image) {
      const picture = el('picture');
      const source = el('source');
      source.type = 'image/webp';
      source.srcset = who.image;
      const img = el('img', 'tcg-img');
      img.src = who.fallback || who.image;
      img.alt = who.name;
      img.loading = 'lazy';
      img.decoding = 'async';
      if (who.fallback) picture.append(source);
      picture.append(img);
      art.append(picture);
    } else {
      // The site's mark large behind the question mark, in foil.
      art.append(el('span', 'tcg-q', '?'));
    }
    const type = el('p', 'tcg-type');
    const typeName = who && who.lead ? T('home.furcastLeadType') : T('home.furcastType');
    type.append(el('b', null, typeName), el('span', null, who ? who.species || '' : '???'));
    const text = el('dl', 'tcg-text');
    // The card's stats: what the furcaster knows best, and where.
    text.append(
      el('dt', null, T('home.furcastSpecialty')), el('dd', null, who ? who.specialty || '' : '???'),
      el('dt', null, T('home.furcastRegion')), el('dd', null, who ? who.region || '' : '???'),
    );
    if (who) text.append(el('dt', null, T('home.furcastDegree')), el('dd', null, T(`home.degree${stars}`)));
    const foot = el('footer', 'tcg-foot');
    const rarity = el('span', 'tcg-rarity', '★'.repeat(stars) + '☆'.repeat(3 - stars));
    rarity.title = T(`home.degree${stars}`);
    foot.append(el('span', null, T('home.furcastCardNo', { n: String(number).padStart(3, '0') })), rarity);
    const brand = el('span', 'tcg-brand');
    brand.append(el('b', null, 'Weatherfur'), barcode(number));
    brand.setAttribute('aria-hidden', 'true');
    frame.append(head, art, brand, type, text, foot);
    // The mosaic of the site's mark rides inside the foil layer, clipped to the card.
    const shine = el('i', 'tcg-shine');
    shine.append(el('i', 'tcg-mosaic'), el('i', 'tcg-grain'), el('i', 'tcg-glare'));
    body.append(frame, shine);
    card.append(body);
    card.setAttribute('aria-label', who
      ? `${typeName}: ${who.name}. ${T('home.furcastSpecialty')}: ${who.specialty || ''}. ${T('home.furcastRegion')}: ${who.region || ''}`
      : `${T('home.furcastType')} ${number}: ?`);
    return card;
  }

  /** The furcasters of this instance; none when the file is not there. */
  async function load() {
    try {
      const response = await fetch('/furcasters/furcasters.json');
      if (!response.ok) return [];
      const data = await response.json();
      return (data.furcasters || []).filter((who) => who && who.name);
    } catch (error) {
      return [];
    }
  }

  function foil(hand) {
    // Holographic foil: the card (its .tcg-body, one flat piece) leans towards the pointer in 3D, and the
    // rainbow and the glare move across it with the pointer (the technique of
    // the well-known holographic trading-card demos).
    hand.addEventListener('pointermove', (event) => {
      const card = event.target.closest('.tcg-card');
      if (!card) return;
      const box = card.getBoundingClientRect();
      const x = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
      const y = Math.max(0, Math.min(1, (event.clientY - box.top) / box.height));
      card.style.setProperty('--mx', `${(x * 100).toFixed(1)}%`);
      card.style.setProperty('--my', `${(y * 100).toFixed(1)}%`);
      card.style.setProperty('--rx', `${((0.5 - y) * 16).toFixed(2)}deg`);
      card.style.setProperty('--ry', `${((x - 0.5) * 20).toFixed(2)}deg`);
      card.style.setProperty('--hyp', Math.min(1, Math.hypot(x - 0.5, y - 0.5) * 2).toFixed(3));
    });
    hand.addEventListener('pointerout', (event) => {
      const card = event.target.closest('.tcg-card');
      if (!card || card.contains(event.relatedTarget)) return;
      for (const prop of ['--rx', '--ry', '--mx', '--my', '--hyp']) card.style.removeProperty(prop);
    });
  }

  return { card: draw, load, foil, FONTS };
})();
