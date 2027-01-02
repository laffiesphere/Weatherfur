/* The furcaster desk: times on the venue's clock (2027-01-02).

   Whoever writes for a con may sit in another time zone. The desk shows and
   takes every time as the people at the con read it.

   FW_DESKZONE(zone) -> the clock; zone() is the event's time zone, '' for
   this device's own.
     clock.format(date)     "22:58"
     whenTime.format(date)  "Fri 1 Jan, 22:58"
     formatter(options)     the same with other Intl options
     local(date)            the value of a datetime-local field
     fromLocal(text, in)    and back, read in the zone `in` if one is given
     away(date)             the venue's clock differs from this device's then
   ES2018. */
window.FW_DESKZONE = function (zone) {
  'use strict';

  const TIME = { hour: '2-digit', minute: '2-digit' };
  const made = {};

  function intl(options, place) {
    const key = JSON.stringify([options, place]);
    if (!made[key]) made[key] = new Intl.DateTimeFormat('en-GB', Object.assign({}, options, place ? { timeZone: place } : {}));
    return made[key];
  }

  const formatter = (options) => ({ format: (date) => intl(options, zone()).format(date) });

  const FIELD = { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };

  function local(date, place = zone()) {
    const part = {};
    for (const p of intl(FIELD, place).formatToParts(date)) part[p.type] = p.value;
    return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}`;
  }

  /** The moment a clock there shows `text`. */
  function fromLocal(text, place = zone()) {
    const wanted = new Date(`${text}Z`).getTime();
    let at = wanted;
    // Twice: the first step can land on the other side of a clock change.
    for (let n = 0; n < 2; n++) at += wanted - new Date(`${local(new Date(at), place)}Z`).getTime();
    return new Date(at);
  }

  return {
    clock: formatter(TIME),
    whenTime: formatter(Object.assign({ weekday: 'short', day: 'numeric', month: 'short' }, TIME)),
    formatter,
    local,
    fromLocal,
    away: (date) => local(date) !== local(date, ''),
  };
};
