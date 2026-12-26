/* Stations (clean round 2026-12-13; was the Stations tab in admin.js).

   The instance's own weather stations (beta): each one sensor sending to
   POST /api/v1/measurements, with a key of its own if wanted; and the
   stations of the world "Right now" falls back on (NOAA's METAR list, DWD's
   reporting stations). /admin/api/stations (app/admin.py). ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice, tag, number, whenTime, slugify, publicBase, baseLayers, pinIcon } = A;

  /* ------------------------------------------------------------ stations */

  const stationForm = $('station-form');
  let stationMap = null;
  let stationPin = null;
  let stationEditing = null;

  async function loadStations() {
    const list = $('station-rows');
    try {
      const data = await api('/stations');
      list.innerHTML = '';
      if (!data.stations.length) list.append(el('li', 'note', 'None yet.'));
      for (const station of data.stations) {
        const row = el('li');
        const what = el('div', 'what');
        what.append(el('b', null, station.name), tag(station.fresh ? 'Reporting' : 'Quiet', station.fresh ? 'is-live' : 'is-quiet'));
        if (station.has_key) what.append(tag('Own key', 'is-open'));
        const height = station.elevation !== null && station.elevation !== undefined ? `, ${station.elevation} m` : '';
        what.append(el('p', null, `${station.id}, sensor ${station.sensor_id}, at ${Number(station.latitude).toFixed(4)}, ${Number(station.longitude).toFixed(4)}${height}`));
        const latest = station.latest;
        const humidity = latest && latest.humidity_percent !== null && latest.humidity_percent !== undefined ? `, ${latest.humidity_percent} %` : '';
        what.append(el('p', null, latest ? `Last: ${latest.temperature_c} °C${humidity}, ${Math.round(latest.age_seconds / 60)} min ago` : 'No reading yet.'));
        const used = (data.used_by || {})[station.id];
        if (used) what.append(el('p', null, `"Right now" for ${used.join(', ')}`));
        if (station.note) what.append(el('p', null, station.note));
        const actions = el('div', 'do');
        const edit = el('button', 'press is-small', 'Change');
        edit.type = 'button';
        edit.addEventListener('click', () => openStation(station));
        const key = el('button', 'press is-small', station.has_key ? 'New key' : 'Give it a key');
        key.type = 'button';
        twice(key, station.has_key ? 'Click again: the old key stops' : 'Click again', async () => {
          const result = await api(`/stations/${encodeURIComponent(station.id)}/key`, { method: 'POST' });
          showKey(station, result.key);
          loadStations();
        });
        const remove = el('button', 'press is-small is-danger', 'Delete');
        remove.type = 'button';
        twice(remove, 'Click again to delete', async () => {
          await api(`/stations/${encodeURIComponent(station.id)}`, { method: 'DELETE' });
          loadStations();
        });
        actions.append(edit, key, remove);
        row.append(what, actions);
        list.append(row);
      }
      $('max-km').textContent = String(data.max_km);
      const facts = $('inventory-facts');
      facts.innerHTML = '';
      const fact = (k, v) => facts.append(el('dt', null, k), el('dd', null, v));
      const inv = data.inventory || {};
      fact('NOAA (METAR)', !inv.noaa_enabled ? 'switched off (observing.noaa in config.json)'
        : inv.noaa_stations ? `${number.format(inv.noaa_stations)} stations, fetched ${whenTime.format(new Date(inv.noaa_fetched_at * 1000))}` : 'not fetched yet: it is fetched when first needed');
      fact('DWD (POI reports)', inv.poi_stations ? `${number.format(inv.poi_stations)} stations publishing` : 'not read yet');
      fact('Kept in', inv.noaa_file || '');
      fact('Instance token', data.instance_token ? 'set: any sensor can send with it' : 'not set: only stations with a key of their own can send');
    } catch (problem) {
      list.innerHTML = '';
      list.append(el('li', null, problem.message));
    }
  }

  function showKey(station, key) {
    const box = $('key-box');
    box.hidden = false;
    box.innerHTML = '';
    box.append(el('h3', null, `The key for ${station.name}`));
    box.append(el('p', 'note', "Shown this once: only its hash is kept. A device sending with it always writes as this station's sensor."));
    box.append(el('pre', 'raw', key));
    box.append(el('p', 'note', 'For example:'));
    box.append(el('pre', 'raw', `curl -X POST ${publicBase()}/api/v1/measurements \\\n  -H "Authorization: Bearer ${key}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"temperature_c": 21.5, "humidity_percent": 55}'`));
    const close = el('button', 'press is-small', 'I have it');
    close.type = 'button';
    close.addEventListener('click', () => {
      box.hidden = true;
      box.innerHTML = '';
    });
    box.append(close);
  }

  function openStation(station) {
    stationEditing = station;
    stationForm.hidden = false;
    $('station-form-title').textContent = station ? `Change ${station.name}` : 'New station';
    say($('station-message'), '');
    const s = station || { id: '', name: '', sensor_id: '', latitude: '', longitude: '', elevation: '', note: '' };
    stationForm.id.value = s.id;
    stationForm.id.readOnly = Boolean(station);
    stationForm.name.value = s.name;
    stationForm.sensor_id.value = s.sensor_id;
    delete stationForm.sensor_id.dataset.touched;
    stationForm.latitude.value = s.latitude;
    stationForm.longitude.value = s.longitude;
    stationForm.elevation.value = s.elevation === null || s.elevation === undefined ? '' : s.elevation;
    stationForm.note.value = s.note || '';
    stationForm.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (!window.L) return;
    const here = s.latitude !== '' ? [Number(s.latitude), Number(s.longitude)] : [51.2, 10.4];
    if (!stationMap) {
      stationMap = L.map('station-map', { worldCopyJump: true });
      FW_MAPFENCE.world(stationMap);
      baseLayers(stationMap);
      stationPin = L.marker(here, { draggable: true, icon: pinIcon() }).addTo(stationMap);
      const place = (latlng) => {
        stationForm.latitude.value = latlng.lat.toFixed(5);
        stationForm.longitude.value = latlng.lng.toFixed(5);
        stationPin.setLatLng(latlng);
      };
      stationPin.on('dragend', () => place(stationPin.getLatLng()));
      stationMap.on('click', (event) => place(event.latlng));
    }
    stationPin.setLatLng(here);
    stationMap.setView(here, s.latitude !== '' ? 15 : 5);
    setTimeout(() => stationMap.invalidateSize(), 60);
  }

  $('add-station').addEventListener('click', async () => {
    if (!A.basemap) {
      try {
        const data = await api('/events');
        A.basemap = data.basemap;
      } catch (error) {
        /* the map just has no tiles */
      }
    }
    openStation(null);
  });
  $('station-cancel').addEventListener('click', () => {
    stationForm.hidden = true;
  });
  stationForm.name.addEventListener('input', () => {
    if (!stationEditing) {
      stationForm.id.value = slugify(stationForm.name.value).slice(0, 40);
      if (!stationForm.sensor_id.dataset.touched) stationForm.sensor_id.value = stationForm.id.value;
    }
  });
  stationForm.sensor_id.addEventListener('input', () => {
    stationForm.sensor_id.dataset.touched = '1';
  });

  stationForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (stationForm.latitude.value === '') {
      say($('station-message'), 'Put it on the map.', 'error');
      return;
    }
    const body = {
      id: stationForm.id.value.trim(),
      name: stationForm.name.value.trim(),
      sensor_id: stationForm.sensor_id.value.trim(),
      latitude: Number(stationForm.latitude.value),
      longitude: Number(stationForm.longitude.value),
      elevation: stationForm.elevation.value === '' ? null : Number(stationForm.elevation.value),
      note: stationForm.note.value.trim(),
    };
    try {
      await api(`/stations/${encodeURIComponent(body.id)}`, { method: 'PUT', body });
      stationForm.hidden = true;
      loadStations();
    } catch (problem) {
      say($('station-message'), problem.message, 'error');
    }
  });

  $('inventory-refresh').addEventListener('click', async () => {
    const button = $('inventory-refresh');
    button.disabled = true;
    button.textContent = 'Fetching...';
    try {
      await api('/stations/inventory', { method: 'POST' });
    } catch (error) {
      /* the facts say how it went */
    } finally {
      button.disabled = false;
      button.textContent = "Fetch NOAA's list now";
      loadStations();
    }
  });

  A.section('stations', { show: loadStations });
})(window.FW_ADMIN);
