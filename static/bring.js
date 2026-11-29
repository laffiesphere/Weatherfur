/* "What to bring": the forecast turned into a packing list.

   For people who do not read weather: "rain up to 60 %" is a number, "pack a
   rain cover for your head" is a decision already made. Worked out from the
   event's own days (their summaries in the `event.days` of /api/events and
   /api/summary?event=), and worded for what the visitor wears.

   Thresholds are deliberately plain and few. Each item names the days it is
   for, so "umbrella: Fri" is not read as "umbrella all weekend".

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

window.FW_BRING = (function () {
  const T = (key, vars) => window.EFW_I18N.T(key, vars);

  /* key, icon, the test on a day's summary. Order is the order shown. */
  const RULES = [
    { key: 'rain', icon: '☂️', test: (s) => num(s.precipitation_prob) && s.precipitation_prob >= 40 },
    { key: 'warm', icon: '🧥', test: (s) => num(s.temp_min) && s.temp_min <= 8 },
    { key: 'water', icon: '💧', test: (s) => num(s.temp_max) && s.temp_max >= 22 },
    {
      key: 'sun',
      icon: '🕶️',
      test: (s) => num(s.temp_max) && s.temp_max >= 15 && num(s.cloud_mean) && s.cloud_mean <= 40,
    },
    { key: 'wind', icon: '💨', test: (s) => num(s.gust_max) && s.gust_max >= 50 },
  ];

  function num(value) {
    return typeof value === 'number' && isFinite(value);
  }

  /** [{key, icon, dates}] for the days of an event that have a forecast. */
  function items(days) {
    const out = [];
    const forecastDays = (days || []).filter((d) => d.source === 'forecast' && d.summary);
    for (const rule of RULES) {
      const dates = forecastDays.filter((d) => rule.test(d.summary)).map((d) => d.date);
      if (dates.length) out.push({ key: rule.key, icon: rule.icon, dates });
    }
    return { list: out, known: forecastDays.length > 0 };
  }

  function dayNames(dates, all) {
    if (all) return T('bring.allDays');
    return dates
      .map((iso) => window.EFW_I18N.dayStart(iso).toLocaleDateString(window.EFW_I18N.locale(), { weekday: 'short' }))
      .join(', ');
  }

  /**
   * Draw the list into `host`. `suited` picks the wording: a rain cover for a
   * head, or an umbrella. Returns false when there is nothing to say yet.
   *
   * options.short: an icon and two words per item and no days -- the whole
   * list read in one glance. The full sentence and its days stay on the item
   * as its tooltip.
   */
  function render(host, days, suited, options) {
    const short = Boolean(options && options.short);
    host.innerHTML = '';
    const found = items(days);
    if (!found.known) {
      host.hidden = true;
      return false;
    }
    host.hidden = false;
    const label = document.createElement('span');
    label.className = 'bring-k';
    label.textContent = T('bring.heading');
    host.append(label);

    const total = (days || []).filter((d) => d.source === 'forecast' && d.summary).length;
    if (!found.list.length) {
      const none = document.createElement('span');
      none.className = 'bring-item is-none';
      none.textContent = T(short ? 'bring.nothingShort' : 'bring.nothing');
      host.append(none);
      return true;
    }
    host.classList.toggle('is-short', short);
    for (const item of found.list) {
      const chip = document.createElement('span');
      chip.className = `bring-item bring-${item.key}`;
      const icon = document.createElement('span');
      icon.className = 'bring-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = item.icon;
      const words = document.createElement('span');
      const long = T(`bring.${item.key}${suited ? 'Suit' : ''}`);
      // A one-day event needs no day named; otherwise say which days, or all.
      const days = total === 1 ? '' : dayNames(item.dates, item.dates.length === total);
      if (short) {
        words.textContent = T(`bring.short.${item.key}${suited ? 'Suit' : ''}`);
        chip.title = days ? `${long}: ${days}` : long;
        chip.append(icon, words);
      } else {
        words.textContent = long;
        const when = document.createElement('span');
        when.className = 'bring-when';
        when.textContent = days;
        chip.append(icon, words, when);
      }
      host.append(chip);
    }
    return true;
  }

  return { items, render };
})();
