/* Coordinates as people paste them (2026-12-28, for /add-event): the search
   for the venue takes them beside names and addresses.

     51.3290, 12.3520      51,3290 12,3520       51.3290 N 12.3520 E
     N51.3290 E12.3520     51°19.74' N 12°21.12' E
     51°19'44.4"N 12°21'07.2"E

   Latitude first, unless the letters say otherwise. FW_COORDS(text) gives
   { lat, lon }, { bad: true } for what is no place on Earth, or null when the
   words are something else: a name, an address, a single number. ES2018. */
(function (root) {
  'use strict';

  const ONE = '([NSEW])?\\s*([-+]?\\d{1,3}(?:[.,]\\d+)?)\\s*(?:°\\s*(?:(\\d{1,2}(?:[.,]\\d+)?)\\s*\'\\s*(?:(\\d{1,2}(?:[.,]\\d+)?)\\s*"\\s*)?)?)?([NSEW])?';
  const PAIR = new RegExp(`^${ONE}(?:\\s*[,;]\\s*|\\s+)${ONE}$`);

  function read(groups) {
    const [before, degrees, minutes, seconds, after] = groups;
    const number = (n) => (n === undefined ? 0 : Number(n.replace(',', '.')));
    return { before, after, degrees: Math.abs(number(degrees)), minutes: number(minutes), seconds: number(seconds), minus: degrees.startsWith('-') };
  }

  const letter = (c) => c.before || c.after || '';
  const isLat = (c) => /[NS]/.test(letter(c));
  const isLon = (c) => /[EW]/.test(letter(c));
  function value(c) {
    const size = c.degrees + c.minutes / 60 + c.seconds / 3600;
    const south = letter(c) ? /[SW]/.test(letter(c)) : c.minus;
    return south ? -size : size;
  }

  function coords(words) {
    const text = String(words).trim().toUpperCase()
      .replace(/−/g, '-').replace(/º/g, '°').replace(/[’‘′´`]/g, "'").replace(/[”“″]|''/g, '"')
      .replace(/([\d"'°]\s*[NSEW])(?=\d)/g, '$1 ');
    const m = PAIR.exec(text);
    if (!m) return null;
    const a = read(m.slice(1, 6));
    const b = read(m.slice(6, 11));
    // "N51.3 E12.3": the E stands before the second number, not after the first.
    if (a.before && a.after && !letter(b)) { b.before = a.after; a.after = undefined; }
    // "12, 5" is a house number, not a place in Africa.
    if (!/°/.test(text) && !letter(a) && !/\d[.,]\d/.test(m[2]) && !/\d[.,]\d/.test(m[7])) return null;
    const swapped = isLon(a) || isLat(b);
    const lat = value(swapped ? b : a);
    const lon = value(swapped ? a : b);
    const twice = (isLat(a) && isLat(b)) || (isLon(a) && isLon(b));
    const fine = !twice && [a, b].every((c) => c.minutes < 60 && c.seconds < 60) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
    return fine ? { lat, lon } : { bad: true };
  }

  if (typeof module !== 'undefined') module.exports = coords;
  else root.FW_COORDS = coords;
})(this);
