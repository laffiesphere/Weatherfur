/* Sunrise, sunset and golden hour for a place and a day.

   The standard low-precision solar position (the formulas popularised by the
   SunCalc library and the NOAA calculator): good to a minute or so, which is
   plenty for "when does the light go golden for photos". No network, no data:
   just the date and the coordinates the payload already carries.

   Used by the ConOps board's heads-up line. */

window.EFW_SUN = (function () {
  const RAD = Math.PI / 180;
  const DAY_MS = 86400000;
  const J1970 = 2440588;
  const J2000 = 2451545;
  const J0 = 0.0009;
  const OBLIQUITY = RAD * 23.4397;

  const toJulian = (date) => date.valueOf() / DAY_MS - 0.5 + J1970;
  const fromJulian = (j) => new Date((j + 0.5 - J1970) * DAY_MS);
  const toDays = (date) => toJulian(date) - J2000;

  const meanAnomaly = (d) => RAD * (357.5291 + 0.98560028 * d);

  function eclipticLongitude(M) {
    const C = RAD * (1.9148 * Math.sin(M) + 0.02 * Math.sin(2 * M) + 0.0003 * Math.sin(3 * M));
    return M + C + RAD * 102.9372 + Math.PI;
  }

  const declination = (L) => Math.asin(Math.sin(OBLIQUITY) * Math.sin(L));
  const julianCycle = (d, lw) => Math.round(d - J0 - lw / (2 * Math.PI));
  const approxTransit = (Ht, lw, n) => J0 + (Ht + lw) / (2 * Math.PI) + n;
  const transitJ = (ds, M, L) => J2000 + ds + 0.0053 * Math.sin(M) - 0.0069 * Math.sin(2 * L);
  const hourAngle = (h, phi, dec) =>
    Math.acos((Math.sin(h) - Math.sin(phi) * Math.sin(dec)) / (Math.cos(phi) * Math.cos(dec)));

  /**
   * The times the sun crosses a few altitudes on the day `date` falls in.
   * Anything the sun never reaches that day (a polar summer) comes back null.
   *
   * @returns {{sunrise, sunset, goldenMorningEnd, goldenEveningStart, noon}}
   */
  function times(date, latitude, longitude) {
    const lw = RAD * -longitude;
    const phi = RAD * latitude;
    // Local noon, so "the day" is the reader's day and not UTC's.
    const noonish = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 12);
    const d = toDays(noonish);
    const n = julianCycle(d, lw);
    const ds = approxTransit(0, lw, n);
    const M = meanAnomaly(ds);
    const L = eclipticLongitude(M);
    const dec = declination(L);
    const noon = transitJ(ds, M, L);

    function crossing(altitude) {
      const w = hourAngle(altitude * RAD, phi, dec);
      if (Number.isNaN(w)) return null;
      const set = transitJ(approxTransit(w, lw, n), M, L);
      return { rise: fromJulian(noon - (set - noon)), set: fromJulian(set) };
    }

    const horizon = crossing(-0.833); // the top of the disc, with refraction
    const golden = crossing(6); // low, warm light: the photographers' hour
    return {
      noon: fromJulian(noon),
      sunrise: horizon ? horizon.rise : null,
      sunset: horizon ? horizon.set : null,
      goldenMorningEnd: golden ? golden.rise : null,
      goldenEveningStart: golden ? golden.set : null,
    };
  }

  return { times };
})();
