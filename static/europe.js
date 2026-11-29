/* Europe as the ground every map stands on.

   basemap.de -- the detailed map under the radar -- covers Germany only, and
   its tiles are transparent everywhere else, so an event in Poland sat on a
   black square. This draws Europe's countries underneath, from Natural Earth
   (public domain, static/vendor/europe.geo.json, cut to Europe): no tile
   server, no request to anyone else, and in the same grey as the inverted
   basemap, so Germany's detail sits on it without a seam.

   FW_EUROPE.addTo(map) puts it in a pane below the tiles. With
   { cities: true } it also names Europe's larger cities outside Germany --
   basemap.de names Germany's -- more of them the closer the map is zoomed.
   The colours are CSS (.europe-land, .fw-city), so a theme can change them.
   ES2018, no build step. */
(function () {
  'use strict';

  const URL = '/vendor/europe.geo.json';
  const PLACES = '/vendor/basemap/places.json';
  let data = null;
  let pending = null;

  function load() {
    if (data) return Promise.resolve(data);
    if (!pending) {
      pending = fetch(URL)
        .then((response) => {
          if (!response.ok) throw new Error(`europe.geo.json ${response.status}`);
          return response.json();
        })
        .then((json) => {
          data = json;
          return json;
        })
        .catch((error) => {
          pending = null; // try again with the next map
          throw error;
        });
    }
    return pending;
  }

  function pane(map, name, zIndex) {
    if (!map.getPane(name)) {
      const created = map.createPane(name);
      created.style.zIndex = zIndex;
      created.style.pointerEvents = 'none';
    }
  }

  /** The zoom a city appears from: capitals first, then the biggest. */
  function minZoom(props) {
    if (props.capital) return 5;
    if (props.pop >= 500000) return 6;
    return 8;
  }

  function cityLayer(map, features) {
    const layer = L.layerGroup();
    const toEntry = (f) => {
        const [lon, lat] = f.geometry.coordinates;
        const icon = L.divIcon({
          className: `fw-city${f.properties.capital ? ' is-capital' : ''}`,
          html: '<i></i><span></span>',
          iconSize: null,
        });
        const marker = L.marker([lat, lon], { icon, pane: 'cities', interactive: false, keyboard: false });
        marker.on('add', () => {
          const label = marker.getElement() && marker.getElement().querySelector('span');
          if (label) label.textContent = f.properties.name; // text, never HTML
        });
        return { marker, from: minZoom(f.properties) };
      };
    const entries = features.filter((f) => f.geometry.type === 'Point' && f.properties.a3 !== 'DEU').map(toEntry);
    // The rest of the world's cities (2026-11-28, places.json): only once
    // the map looks beyond Europe, so a map in Europe never loads them.
    let world = null;
    const beyond = () => {
      const b = map.getBounds();
      return b.getSouth() < BOUNDS[0][0] || b.getNorth() > BOUNDS[1][0] + 10 || b.getWest() < BOUNDS[0][1] - 20 || b.getEast() > BOUNDS[1][1] + 15;
    };
    const update = () => {
      if (!world && beyond()) {
        world = fetch(PLACES)
          .then((r) => (r.ok ? r.json() : { features: [] }))
          .then((json) => {
            for (const f of json.features || []) entries.push(toEntry(f));
            update();
          })
          .catch(() => {});
      }
      const zoom = map.getZoom();
      for (const entry of entries) {
        const show = zoom >= entry.from;
        if (show && !layer.hasLayer(entry.marker)) layer.addLayer(entry.marker);
        if (!show && layer.hasLayer(entry.marker)) layer.removeLayer(entry.marker);
      }
    };
    map.on('zoomend', update);
    update();
    return layer;
  }

  /** Draw Europe on ``map``, below its tiles. Resolves to the layer. */
  function addTo(map, options) {
    const wanted = options || {};
    pane(map, 'europe', 150); // tiles are 200: basemap.de covers Germany on top
    pane(map, 'cities', 380); // above the radar, below the venue's marker
    return load()
      .then((json) => {
        // The model maps draw the whole world's land themselves
        // (fieldlayer.js): { land: false } leaves only the cities.
        if (wanted.land === false) {
          if (wanted.cities) cityLayer(map, json.features).addTo(map);
          return null;
        }
        const land = L.geoJSON(json, {
          pane: 'europe',
          interactive: false,
          className: 'europe-land',
          filter: (f) => f.geometry.type !== 'Point',
          style: () => ({ weight: 0.8, fillOpacity: 1 }),
        }).addTo(map);
        if (wanted.cities) cityLayer(map, json.features).addTo(map);
        return land;
      })
      .catch((error) => {
        console.warn('Weatherfur: no Europe outline', error);
        return null;
      });
  }

  /** What to credit in the map corner. */
  const ATTRIBUTION = '<a href="https://www.naturalearthdata.com">Natural Earth</a>';

  /** Europe from Portugal to the Baltic, Scotland to Sicily. */
  const BOUNDS = [[36, -10], [61, 31]];

  window.FW_EUROPE = { addTo, ATTRIBUTION, BOUNDS };
})();
