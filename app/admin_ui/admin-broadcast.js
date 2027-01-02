/* Broadcast (2026-12-21, app/hub/broadcast.py).

   One message at a time for everybody on the site: a strip under the top
   bar of every public page and on the kiosk (visitors), and, on a hub, a
   notice at the top of the admin of the other instances (instance operators,
   "please update"). Times are typed in the site's time zone; the server
   keeps them as UTC and visitors read them in their own.

   The other direction: on an instance that is not the hub, this file also
   puts the hub's message to operators at the top of every admin section
   (/admin/api/broadcast/notice, plain text, never shown to visitors).
   On a hub, /admin/api/broadcast answers only straight from the home
   network. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice } = A;
  const FIELDS = ['level', 'title', 'title_de', 'text', 'text_de', 'show_from', 'start', 'end', 'version', 'link'];
  const PHASE = {
    waiting: 'Saved. It is not shown yet: it appears at the time set under "Show from".',
    planned: 'Shown now. The planned window has not begun.',
    active: 'Shown now.',
  };
  const ICONS = {
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.1"/>',
    maintenance: '<path d="M14.5 6.2a4 4 0 0 0-5 5L4.3 16.4a1.6 1.6 0 0 0 2.3 2.3l5.2-5.2a4 4 0 0 0 5-5l-2.4 2.4-2.1-.5-.5-2.1z"/>',
    critical: '<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.6M12 17.1v.1"/>',
  };

  const form = $('bc-form');
  let hub = false;

  function fill(data) {
    hub = data.hub;
    $('bc-zone').textContent = data.timezone;
    $('bc-operators-row').hidden = !hub;
    const message = data.message;
    for (const name of FIELDS) {
      const field = form.elements[name];
      if (!field) continue;
      const stored = message ? (name.match(/^(show_from|start|end)$/) ? message[`${name}_local`] : message[name]) : '';
      field.value = stored || (name === 'level' ? 'info' : '');
    }
    form.elements.visitors.checked = message ? !!message.visitors : true;
    form.elements.operators.checked = message ? !!message.operators && hub : false;
    operatorFields();
    $('bc-clear').hidden = !message;
    $('bc-save').textContent = message ? 'Save changes' : 'Show the message';
    const shown = message && PHASE[message.phase];
    $('broadcast-count').textContent = message && message.phase !== 'ended' && message.phase !== 'waiting' ? 'live' : '';
    say($('bc-status'), message ? (message.phase === 'ended' ? 'This message has ended. Clear it, or move its end.' : shown) : '', message && message.phase === 'ended' ? 'warn' : 'ok');
  }

  function operatorFields() {
    $('bc-operator-fields').hidden = !(hub && form.elements.operators.checked);
  }
  form.elements.operators.addEventListener('change', operatorFields);

  function body() {
    const out = {};
    for (const name of FIELDS) out[name] = form.elements[name].value.trim();
    out.visitors = form.elements.visitors.checked;
    out.operators = hub && form.elements.operators.checked;
    return out;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const message = $('bc-message');
    say(message, 'Saving ...');
    $('bc-save').disabled = true;
    try {
      fill(await api('/broadcast', { method: 'PUT', body: body() }));
      say(message, 'Saved.', 'ok');
    } catch (problem) {
      say(message, problem.message, 'error');
    }
    $('bc-save').disabled = false;
  });

  twice($('bc-clear'), 'Click again: it goes down', async () => {
    try {
      fill(await api('/broadcast', { method: 'DELETE' }));
      say($('bc-message'), 'Cleared.', 'ok');
    } catch (problem) {
      say($('bc-message'), problem.message, 'error');
    }
  });

  async function load() {
    try {
      fill(await api('/broadcast'));
    } catch (problem) {
      say($('bc-message'), problem.message, 'error');
    }
  }
  A.section('broadcast', { show: load });

  /* ---------- the hub's message, at the top of the admin ---------- */

  function notice(found) {
    const box = $('bc-notice');
    box.innerHTML = '';
    box.className = 'bc-notice';
    box.hidden = !found;
    if (!found) return;
    const level = ICONS[found.level] ? found.level : 'info';
    box.classList.add(`is-${level}`);
    const icon = el('span');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = `<svg viewBox="0 0 24 24" focusable="false">${ICONS[level]}</svg>`; // fixed strings above
    const text = el('p');
    text.append(el('b', null, found.title));
    if (found.text) text.append(document.createTextNode(` ${found.text}`));
    if (found.version) text.append(document.createTextNode(` Version ${found.version}.`));
    if (found.phase === 'planned' && found.start) {
      text.append(document.createTextNode(` Planned from ${new Date(found.start).toLocaleString()}.`));
    } else if (found.end) {
      text.append(document.createTextNode(` Until ${new Date(found.end).toLocaleString()}.`));
    }
    if (found.link && /^https:\/\//.test(found.link)) {
      const link = el('a', null, 'Release notes');
      link.href = found.link;
      link.rel = 'noopener noreferrer';
      text.append(document.createTextNode(' '), link);
    }
    box.append(icon, text);
  }

  function probe() {
    fetch('/admin/api/broadcast/notice', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => notice(data && data.notice), () => {});
  }
  const view = $('app-view');
  if (view) {
    new MutationObserver(() => { if (!view.hidden) probe(); }).observe(view, { attributes: true, attributeFilter: ['hidden'] });
    if (!view.hidden) probe();
  }
})(window.FW_ADMIN);
