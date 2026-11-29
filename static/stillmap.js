/* A still map of the events: the front page's map since 2026-11-20.

   Not a slippy map: no tiles, no zoom, no dragging, nothing to fight the
   page's scrolling. On the front page the land is drawn by the globe
   (static/world.js) in exactly this view, and this SVG only stands in where
   that cannot run. Europe's countries are drawn once as SVG from Natural
   Earth (static/vendor/europe.geo.json, public domain, the file under every
   other map), framed on the events. On top, as plain HTML so they stay sharp
   and take a keyboard: every city with an event, a dot in its index colour.
   A click on a city with one event opens it; a city with several opens a
   small list of them.

   FW_STILLMAP.render(host, events, options) draws or redraws it.
     options.onHover(city|null): a city is pointed at (the list lights its rows)
     options.pad: room around the events, a share of the frame (default 0.1)
     options.colorOf(event): the dot's colour (default its index colour)
     options.stack + options.onCountry(code): cities whose dots would sit on
       one another become one ball for their country, opened by a click
     options.minFrame: false to frame only the events (default: Germany,
       Poland and their neighbours at least)
   FW_STILLMAP.highlight(host, city|null): light a city from outside.

   Since 2026-11-29 the front page starts on the whole globe, one ball per
   continent (FW_STILLMAP.globe), and flies in from there:
   FW_STILLMAP.globeView(host, lon0) / viewFor(host, events, options) give
   the view of a level without drawing it (host.fwView is the one shown);
   FW_STILLMAP.place(host) moves the globe's balls after fwView changed.

   ES2018, no build step, no Leaflet. */
(function () {
  'use strict';

  const DATA_URL = '/vendor/europe.geo.json';
  const RAD = Math.PI / 180;
  // Orthographic, centred on the events: the map is the globe seen from
  // close up, so the front page can pull back from it to the whole turning
  // world (static/world.js) without a seam. Set per render (centre()).
  let LON0 = 12 * RAD;
  let LAT0 = 51 * RAD;
  const R = 1000; // the sphere's radius in units of the SVG
  // The least the map shows: Germany, Poland and their neighbours, even for
  // a single event in Hamburg.
  const MIN_FRAME = [[47.3, 4.5], [55.6, 22.0]];
  // Capitals and big cities named for orientation, quietly, when in frame.
  const CONTEXT_POP = 1000000;

  let data = null;
  let pending = null;

  function load() {
    if (data) return Promise.resolve(data);
    if (!pending) {
      pending = fetch(DATA_URL)
        .then((response) => {
          if (!response.ok) throw new Error(`europe.geo.json ${response.status}`);
          return response.json();
        })
        .then((json) => {
          data = json;
          return json;
        })
        .catch((error) => {
          pending = null;
          throw error;
        });
    }
    return pending;
  }

  function project(lon, lat) {
    const l = lon * RAD - LON0;
    const p = lat * RAD;
    return [
      R * Math.cos(p) * Math.sin(l),
      -R * (Math.cos(LAT0) * Math.sin(p) - Math.sin(LAT0) * Math.cos(p) * Math.cos(l)),
    ];
  }

  /** The least box around the events: Germany and Poland at least (the
      front page's map until 2026-11-29), or for one continent or country
      just a little room around them. */
  let least = MIN_FRAME;
  function leastFrame(list, wanted) {
    if (wanted !== false || !list.length) return MIN_FRAME;
    const lats = list.map((c) => c.lat);
    const lons = list.map((c) => c.lon);
    const mid = (values) => (Math.min.apply(null, values) + Math.max.apply(null, values)) / 2;
    const la = mid(lats);
    const lo = mid(lons);
    // About a country's size around a lone event, so the land around it reads.
    return [[la - 9, lo - 15], [la + 9, lo + 15]];
  }

  /** The middle of the events (of the least frame if there are none). */
  function centre(list) {
    const lats = list.map((c) => c.lat).concat([least[0][0], least[1][0]]);
    const lons = list.map((c) => c.lon).concat([least[0][1], least[1][1]]);
    const mid = (values) => (Math.min.apply(null, values) + Math.max.apply(null, values)) / 2;
    return [mid(lons), mid(lats)];
  }

  /** The projected box around some [lat, lon] points, edges sampled so the
      curved parallels are inside it. */
  function frameOf(points) {
    let x0 = Infinity;
    let y0 = Infinity;
    let x1 = -Infinity;
    let y1 = -Infinity;
    const add = (lat, lon) => {
      const xy = project(lon, lat);
      x0 = Math.min(x0, xy[0]);
      y0 = Math.min(y0, xy[1]);
      x1 = Math.max(x1, xy[0]);
      y1 = Math.max(y1, xy[1]);
    };
    const lats = points.map((p) => p[0]).concat([least[0][0], least[1][0]]);
    const lons = points.map((p) => p[1]).concat([least[0][1], least[1][1]]);
    const s = Math.min.apply(null, lats);
    const n = Math.max.apply(null, lats);
    const w = Math.min.apply(null, lons);
    const e = Math.max.apply(null, lons);
    for (let i = 0; i <= 8; i += 1) {
      const f = i / 8;
      add(s, w + (e - w) * f);
      add(n, w + (e - w) * f);
      add(s + (n - s) * f, w);
      add(s + (n - s) * f, e);
    }
    return { x0, y0, x1, y1 };
  }

  /** The frame grown to the host's shape, with a margin: nothing is cut. */
  function fitFrame(frame, width, height, padding) {
    const pad = typeof padding === 'number' ? padding : 0.1;
    let w = (frame.x1 - frame.x0) * (1 + pad * 2);
    let h = (frame.y1 - frame.y0) * (1 + pad * 2);
    const cx = (frame.x0 + frame.x1) / 2;
    const cy = (frame.y0 + frame.y1) / 2;
    const aspect = width / Math.max(1, height);
    if (w / h < aspect) w = h * aspect;
    else h = w / aspect;
    return { x: cx - w / 2, y: cy - h / 2, w, h };
  }

  function ringPath(ring) {
    let d = '';
    for (let i = 0; i < ring.length; i += 1) {
      const xy = project(ring[i][0], ring[i][1]);
      d += `${i ? 'L' : 'M'}${xy[0].toFixed(1)} ${xy[1].toFixed(1)}`;
    }
    return `${d}Z`;
  }

  /** One path per country, built once and kept: the projection never changes. */
  let countryPaths = null;
  let pathsFor = '';
  function countries(json) {
    const key = `${LON0},${LAT0}`;
    if (countryPaths && pathsFor === key) return countryPaths;
    pathsFor = key;
    countryPaths = [];
    for (const feature of json.features) {
      const geometry = feature.geometry;
      if (geometry.type !== 'Polygon' && geometry.type !== 'MultiPolygon') continue;
      const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
      let d = '';
      for (const polygon of polygons) for (const ring of polygon) d += ringPath(ring);
      countryPaths.push({ a3: feature.properties.a3, d });
    }
    return countryPaths;
  }

  const SVG_NS = 'http://www.w3.org/2000/svg';

  function svgEl(tag, attrs) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const key of Object.keys(attrs || {})) node.setAttribute(key, attrs[key]);
    return node;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  const A3 = { DE: 'DEU', PL: 'POL', AT: 'AUT', CH: 'CHE', NL: 'NLD', BE: 'BEL', CZ: 'CZE', DK: 'DNK', FR: 'FRA', LU: 'LUX' };

  /** The events grouped by city, in list order. */
  function cities(events) {
    const byCity = new Map();
    for (const event of events) {
      const loc = event.location || {};
      if (typeof loc.latitude !== 'number' || typeof loc.longitude !== 'number') continue;
      const name = loc.city || loc.name || event.name;
      if (!byCity.has(name)) {
        byCity.set(name, { name, lat: loc.latitude, lon: loc.longitude, country: loc.country, events: [] });
      }
      byCity.get(name).events.push(event);
    }
    return Array.from(byCity.values());
  }

  function eventColor(event, opts) {
    if (opts && opts.colorOf) return opts.colorOf(event);
    return (event.summary && event.summary.color) || null;
  }

  function cityColor(city, opts) {
    for (const event of city.events) {
      const color = eventColor(event, opts);
      if (color) return color;
    }
    return null;
  }

  /** A ball's rim: its events' colours as slices, in order. */
  function ring(colors) {
    const list = colors.filter(Boolean);
    if (!list.length) return 'none';
    const step = 100 / list.length;
    return `conic-gradient(${list.map((c, i) => `${c} ${(i * step).toFixed(2)}% ${((i + 1) * step).toFixed(2)}%`).join(', ')})`;
  }

  /** A ball: a ring in its events' colours, the count in the middle, the
      name under it. A continent on the globe, or a country whose cities
      would sit on top of one another. */
  function ballNode(spec) {
    const ball = el('button', `sm-ball${spec.className ? ` ${spec.className}` : ''}`);
    ball.type = 'button';
    const n = spec.count;
    ball.style.setProperty('--ring', ring(spec.colors || []));
    ball.style.setProperty('--size', `${(2.3 + Math.min(2.2, Math.sqrt(n) * 0.55)).toFixed(2)}rem`);
    if (!n) ball.classList.add('is-empty');
    const disc = el('i', 'sm-ball-disc');
    disc.append(el('b', null, String(n)));
    disc.setAttribute('aria-hidden', 'true');
    const label = el('span', 'sm-ball-label');
    label.append(el('b', null, spec.name));
    if (spec.sub) label.append(el('small', null, spec.sub));
    ball.append(disc, label);
    ball.setAttribute('aria-label', spec.aria || spec.name);
    return ball;
  }

  /* ---------- views: where the sphere sits in the host ---------- */

  /** A point of the sphere in the host's pixels under a view, and how far
      it faces the viewer (z: 1 straight on, below 0 round the back). */
  function toPixel(view, lon, lat) {
    const l = (lon - view.lon0) * RAD;
    const p = lat * RAD;
    const p0 = view.lat0 * RAD;
    const x = Math.cos(p) * Math.sin(l);
    const y = Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l);
    const z = Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l);
    return { x: view.ox + view.radius * x, y: view.oy - view.radius * y, z };
  }

  /** The whole globe in the host, the given longitude facing. */
  function globeView(host, lon0) {
    const box = host.getBoundingClientRect();
    const w = Math.max(200, box.width);
    const h = Math.max(160, box.height);
    return { lon0, lat0: 24, ox: w / 2, oy: h / 2, radius: Math.min(w, h) * 0.4, sea: 1, k: 0 };
  }

  /** The view render() would draw these events in, without drawing it. */
  function viewFor(host, events, options) {
    const opts = options || {};
    const list = cities(events || []);
    least = leastFrame(list, opts.minFrame);
    const middle = centre(list);
    LON0 = middle[0] * RAD;
    LAT0 = middle[1] * RAD;
    const box = host.getBoundingClientRect();
    const width = Math.max(200, box.width);
    const height = Math.max(160, box.height);
    const frame = fitFrame(frameOf(list.map((c) => [c.lat, c.lon])), width, height, opts.pad);
    const k = width / frame.w;
    return { list, frame, view: { lon0: middle[0], lat0: middle[1], k, ox: -frame.x * k, oy: -frame.y * k, radius: R * k, sea: 0 } };
  }

  /** The globe: one ball per continent (balls: {key, name, sub, lat, lon,
      count, colors, aria}), turned by host.fwView; place() moves them. */
  function globe(host, balls, options) {
    const opts = options || {};
    closePop(host);
    host.innerHTML = '';
    host.classList.add('still-map', 'is-globe');
    host.fwView = globeView(host, opts.lon0 === undefined ? 10 : opts.lon0);
    host.fwBalls = [];
    for (const spec of balls) {
      const node = ballNode(Object.assign({ className: 'is-continent' }, spec));
      node.dataset.continent = spec.key;
      node.addEventListener('click', (event) => {
        event.stopPropagation();
        if (opts.onPick) opts.onPick(spec.key);
      });
      if (opts.onHover) {
        node.addEventListener('mouseenter', () => opts.onHover(spec.key));
        node.addEventListener('mouseleave', () => opts.onHover(null));
        node.addEventListener('focus', () => opts.onHover(spec.key));
        node.addEventListener('blur', () => opts.onHover(null));
      }
      host.append(node);
      host.fwBalls.push({ node, lat: spec.lat, lon: spec.lon });
    }
    place(host);
  }

  /** The globe's balls where the turned globe has them; round the back
      they fade and cannot be clicked. */
  function place(host) {
    const view = host.fwView;
    if (!view || !host.fwBalls) return;
    for (const ball of host.fwBalls) {
      const at = toPixel(view, ball.lon, ball.lat);
      const seen = Math.max(0, Math.min(1, (at.z - 0.05) * 4));
      ball.node.style.left = `${at.x.toFixed(1)}px`;
      ball.node.style.top = `${at.y.toFixed(1)}px`;
      ball.node.style.opacity = seen.toFixed(3);
      ball.node.style.zIndex = String(2 + Math.round(at.z * 10));
      const away = seen < 0.3;
      ball.node.tabIndex = away ? -1 : 0;
      ball.node.classList.toggle('is-away', away);
    }
  }

  function closePop(host) {
    const pop = host.querySelector('.sm-pop');
    if (pop) pop.remove();
    for (const open of host.querySelectorAll('.sm-city[aria-expanded="true"]')) open.setAttribute('aria-expanded', 'false');
  }

  function openPop(host, city, button, options) {
    closePop(host);
    const pop = el('div', 'sm-pop');
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', city.name);
    pop.append(el('p', 'sm-pop-city', city.name));
    const list = el('ul');
    for (const event of city.events) {
      const item = el('li');
      const link = el('a', null, event.name);
      link.href = event.page || `/e/${event.slug}`;
      item.append(link);
      if (options.describe) item.append(el('span', 'sm-pop-when', options.describe(event)));
      list.append(item);
    }
    pop.append(list);
    pop.style.left = button.style.left;
    pop.style.top = button.style.top;
    // Open towards the middle of the map, so it never runs off its edge.
    if (parseFloat(button.style.left) > 55) pop.classList.add('is-left');
    if (parseFloat(button.style.top) > 55) pop.classList.add('is-up');
    host.append(pop);
    button.setAttribute('aria-expanded', 'true');
    const first = pop.querySelector('a');
    if (first) first.focus({ preventScroll: true });
  }

  function render(host, events, options) {
    const opts = options || {};
    if (!host) return Promise.resolve();
    return load().then((json) => {
      const framed = viewFor(host, events, opts);
      const list = framed.list;
      const frame = framed.frame;
      const box = host.getBoundingClientRect();
      const hosts = new Set(list.map((c) => A3[c.country] || c.country));

      closePop(host);
      host.innerHTML = '';
      host.classList.add('still-map');
      host.classList.remove('is-globe');
      host.fwBalls = null;
      // What the globe needs to draw this same view (static/world.js): the
      // centre, and where the sphere sits and how large, in the host's pixels.
      host.fwView = framed.view;

      const svg = svgEl('svg', {
        viewBox: `${frame.x.toFixed(1)} ${frame.y.toFixed(1)} ${frame.w.toFixed(1)} ${frame.h.toFixed(1)}`,
        preserveAspectRatio: 'xMidYMid meet',
        'aria-hidden': 'true',
        focusable: 'false',
      });
      const land = svgEl('g', { class: 'sm-land' });
      for (const country of countries(json)) {
        land.append(svgEl('path', { d: country.d, class: hosts.has(country.a3) ? 'is-host' : '' }));
      }
      svg.append(land);
      host.append(svg);

      const pos = (lat, lon) => {
        const xy = project(lon, lat);
        return [((xy[0] - frame.x) / frame.w) * 100, ((xy[1] - frame.y) / frame.h) * 100];
      };

      // Orientation: the bigger cities in frame, quietly, where no event is.
      const taken = list.map((c) => pos(c.lat, c.lon));
      for (const feature of json.features) {
        if (feature.geometry.type !== 'Point') continue;
        const props = feature.properties;
        if (!(props.capital || props.pop >= CONTEXT_POP)) continue;
        const lonlat = feature.geometry.coordinates;
        const xy = pos(lonlat[1], lonlat[0]);
        if (xy[0] < 4 || xy[0] > 90 || xy[1] < 5 || xy[1] > 95) continue;
        if (list.some((c) => c.name === props.name)) continue;
        if (taken.some((t) => Math.abs(t[0] - xy[0]) < 9 && Math.abs(t[1] - xy[1]) < 5)) continue;
        taken.push(xy);
        const spot = el('span', 'sm-place', props.name);
        spot.setAttribute('aria-hidden', 'true');
        spot.style.left = `${xy[0].toFixed(2)}%`;
        spot.style.top = `${xy[1].toFixed(2)}%`;
        host.append(spot);
      }

      // Cities whose dots would sit on one another: their whole country
      // becomes one ball, opened with a click (2026-11-29).
      const stacked = new Set();
      if (opts.stack) {
        const px = list.map((c) => {
          const xy = pos(c.lat, c.lon);
          return [(xy[0] / 100) * box.width, (xy[1] / 100) * box.height];
        });
        for (let i = 0; i < list.length; i += 1) {
          for (let j = i + 1; j < list.length; j += 1) {
            if (Math.hypot(px[i][0] - px[j][0], px[i][1] - px[j][1]) < (opts.stackPx || 34)) {
              stacked.add(list[i].country || list[i].name);
              stacked.add(list[j].country || list[j].name);
            }
          }
        }
        const ballsAt = [];
        for (const code of stacked) {
          const members = list.filter((c) => (c.country || c.name) === code);
          const all = [].concat.apply([], members.map((c) => c.events));
          const xy = pos(members.reduce((a, c) => a + c.lat, 0) / members.length, members.reduce((a, c) => a + c.lon, 0) / members.length);
          const name = opts.countryName ? opts.countryName(code) : code;
          const ball = ballNode({
            name,
            sub: opts.countLabel ? opts.countLabel(all.length) : String(all.length),
            count: all.length,
            colors: all.map((e) => eventColor(e, opts)),
            aria: `${name}: ${all.map((e) => e.name).join(', ')}`,
            className: 'is-country',
          });
          ball.dataset.country = code;
          ball.dataset.cities = JSON.stringify(members.map((c) => c.name));
          ball.addEventListener('click', (event) => {
            event.stopPropagation();
            if (opts.onCountry) opts.onCountry(code);
          });
          host.append(ball);
          ballsAt.push({ node: ball, x: (xy[0] / 100) * box.width, y: (xy[1] / 100) * box.height });
        }
        // Balls of neighbouring countries can land on one another: push
        // them apart (a ball stands for a country, so a little off is fine);
        // the cities left as dots stay where they are.
        const fixed = list.filter((c) => !stacked.has(c.country || c.name)).map((c) => {
          const xy = pos(c.lat, c.lon);
          return { x: (xy[0] / 100) * box.width, y: (xy[1] / 100) * box.height };
        });
        const gap = opts.stackPx ? opts.stackPx * 1.9 : 64;
        for (let round = 0; round < 40; round += 1) {
          let moved = false;
          for (let i = 0; i < ballsAt.length; i += 1) {
            const a = ballsAt[i];
            for (const b of ballsAt.slice(i + 1).concat(fixed)) {
              let dx = a.x - b.x;
              let dy = a.y - b.y;
              let d = Math.hypot(dx, dy);
              if (d >= gap) continue;
              if (d < 0.01) { dx = 1; dy = 0; d = 1; }
              const push = (gap - d) / 2;
              const own = b.node ? push : push * 2; // a dot does not move
              a.x += (dx / d) * own;
              a.y += (dy / d) * own;
              if (b.node) {
                b.x -= (dx / d) * push;
                b.y -= (dy / d) * push;
              }
              moved = true;
            }
          }
          if (!moved) break;
        }
        for (const b of ballsAt) {
          const x = Math.max(24, Math.min(box.width - 24, b.x));
          const y = Math.max(24, Math.min(box.height - 40, b.y));
          b.node.style.left = `${((x / box.width) * 100).toFixed(2)}%`;
          b.node.style.top = `${((y / box.height) * 100).toFixed(2)}%`;
        }
      }

      for (const city of list) {
        if (stacked.has(city.country || city.name)) continue;
        const xy = pos(city.lat, city.lon);
        const single = city.events.length === 1;
        const marker = el(single ? 'a' : 'button', 'sm-city');
        marker.dataset.city = city.name;
        marker.style.left = `${xy[0].toFixed(2)}%`;
        marker.style.top = `${xy[1].toFixed(2)}%`;
        const color = cityColor(city, opts);
        if (color) marker.style.setProperty('--c', color);
        else marker.classList.add('is-unscored');
        if (city.events.some((e) => e.status === 'live' && !e.preview)) marker.classList.add('is-live');
        const dot = el('i', 'sm-dot');
        dot.setAttribute('aria-hidden', 'true');
        const label = el('span', 'sm-label');
        label.append(el('b', null, city.name));
        label.append(el('small', null, single
          ? (city.events[0].short_name || city.events[0].name)
          : (opts.countLabel ? opts.countLabel(city.events.length) : String(city.events.length))));
        marker.append(dot, label);
        // A label on the right of the map would run off it: put it on the left.
        if (xy[0] > 72) marker.classList.add('is-flip');
        if (single) {
          marker.href = city.events[0].page || `/e/${city.events[0].slug}`;
          marker.setAttribute('aria-label', `${city.events[0].name}, ${city.name}`);
        } else {
          marker.type = 'button';
          marker.setAttribute('aria-expanded', 'false');
          marker.setAttribute('aria-label', `${city.name}: ${city.events.map((e) => e.name).join(', ')}`);
          marker.addEventListener('click', (event) => {
            event.stopPropagation();
            if (marker.getAttribute('aria-expanded') === 'true') closePop(host);
            else openPop(host, city, marker, opts);
          });
        }
        const hover = (on) => () => {
          highlight(host, on ? city.name : null);
          if (opts.onHover) opts.onHover(on ? city.name : null);
        };
        marker.addEventListener('mouseenter', hover(true));
        marker.addEventListener('mouseleave', hover(false));
        marker.addEventListener('focus', hover(true));
        marker.addEventListener('blur', hover(false));
        host.append(marker);
      }

      placeLabels(host);

      if (!host.dataset.wired) {
        host.dataset.wired = '1';
        document.addEventListener('click', (event) => {
          if (!host.contains(event.target)) closePop(host);
        });
        host.addEventListener('keydown', (event) => {
          if (event.key === 'Escape') closePop(host);
        });
      }
    });
  }

  /** Each city's name where it fits: right of the dot, else left, else a
      little above or below; inside the map, clear of the other names and
      dots. The quiet orientation names give way to all of them. */
  function placeLabels(host) {
    const frame = host.getBoundingClientRect();
    // The cities with the least room choose first: those nearest an edge.
    const room = (m) => Math.min(parseFloat(m.style.left), 100 - parseFloat(m.style.left));
    const markers = Array.prototype.slice.call(host.querySelectorAll('.sm-city')).sort((a, b) => room(a) - room(b));
    const dots = markers.map((m) => m.querySelector('.sm-dot').getBoundingClientRect());
    const hits = (r, list) => list.some((q) => r.left < q.right && r.right > q.left && r.top < q.bottom && r.bottom > q.top);
    const inside = (r) => r.left >= frame.left + 2 && r.right <= frame.right - 2 && r.top >= frame.top + 2 && r.bottom <= frame.bottom - 2;
    const tries = [[false, 0], [true, 0], [false, -1], [true, -1], [false, 1], [true, 1]];
    const taken = [];
    markers.forEach((marker, index) => {
      const label = marker.querySelector('.sm-label');
      const others = dots.filter((dot, i) => i !== index);
      const preferLeft = marker.classList.contains('is-flip');
      const order = preferLeft ? tries.map((t) => [!t[0], t[1]]) : tries;
      let fit = null;
      for (const attempt of order) {
        marker.classList.toggle('is-flip', attempt[0]);
        label.style.transform = attempt[1] ? `translateY(${attempt[1] * 70}%)` : '';
        const box = label.getBoundingClientRect();
        if (inside(box) && !hits(box, taken) && !hits(box, others)) {
          fit = attempt;
          break;
        }
      }
      if (!fit) {
        marker.classList.toggle('is-flip', preferLeft);
        label.style.transform = '';
      }
      taken.push(label.getBoundingClientRect());
    });
    // Biggest first (they were added in the file's order, by population).
    for (const place of host.querySelectorAll('.sm-place')) {
      place.hidden = false;
      const box = place.getBoundingClientRect();
      place.hidden = !inside(box) || hits(box, taken.concat(dots));
      if (!place.hidden) taken.push(box);
    }
  }

  function highlight(host, cityName) {
    if (!host) return;
    for (const marker of host.querySelectorAll('.sm-city')) {
      marker.classList.toggle('is-lit', cityName !== null && marker.dataset.city === cityName);
    }
    for (const ball of host.querySelectorAll('.sm-ball.is-country')) {
      let inside = false;
      try { inside = cityName !== null && JSON.parse(ball.dataset.cities || '[]').indexOf(cityName) !== -1; } catch (error) { inside = false; }
      ball.classList.toggle('is-lit', inside);
    }
    host.classList.toggle('has-lit', cityName !== null);
  }

  const ATTRIBUTION = '<a href="https://www.naturalearthdata.com">Natural Earth</a>';

  window.FW_STILLMAP = { render, highlight, load, globe, globeView, viewFor, place, toPixel, ATTRIBUTION };
})();
