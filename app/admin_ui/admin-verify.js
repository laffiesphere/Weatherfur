/* Verified events (2026-12-21): the hub's tick beside a con's name.

   Only on a hub, and only from the home network or through Cloudflare Access
   on the admin's own address: anywhere else /admin/api/verify answers 404,
   even when the rest of /admin is opened up (app/hub/verify.py, _guard), and this
   section stays hidden.

   Per event: the con's official domain (and, if the link is not on its front
   page, the page it is on), "Check now" (reads the con's
   /.well-known/weatherfur.json, then the page's links), "Verify" (only
   after a check passes; the hub's own events can be verified directly),
   "Verify by hand" (the owner's override: no proof read, never re-checked),
   "Revoke". The log says what happened, including the daily re-checks and a
   tick dropped after three failed days in a row. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice, tag, whenTime } = A;

  const METHOD = {
    'well-known': 'the file /.well-known/weatherfur.json',
    link: 'a link on the official page',
    admin: 'the hub owner, by hand',
  };
  const STATUS = {
    own: ['This hub\u2019s own', 'is-quiet'],
    approved: ['Shown', 'is-live'],
    pending: ['Waiting in Hub', 'is-open'],
    rejected: ['Not shown', 'is-past'],
    gone: ['Gone from the list', 'is-bad'],
  };

  function at(seconds) {
    return seconds ? whenTime.format(new Date(seconds * 1000)) : 'never';
  }

  function action(label, className, run) {
    const button = el('button', `press is-small${className ? ` ${className}` : ''}`, label);
    button.type = 'button';
    button.addEventListener('click', () => run(button));
    return button;
  }

  async function act(button, path, options) {
    const message = button.closest('li').querySelector('.vf-message');
    button.disabled = true;
    say(message, 'Working ...');
    try {
      render(await api(path, options));
    } catch (problem) {
      button.disabled = false;
      say(message, problem.message, 'error');
    }
  }

  function proofHelp(ev, hub) {
    const fold = el('details', 'fold');
    fold.append(el('summary', null, 'What the con puts on its site'));
    const where = ev.domain || ev.suggested_domain || 'their-con.org';
    fold.append(el('p', 'note', `Either this file at https://${where}/.well-known/weatherfur.json (preferred):`));
    const code = el('pre', 'vf-code');
    code.textContent = JSON.stringify(ev.example, null, 2);
    fold.append(code);
    fold.append(el('p', 'note', `or a link to ${ev.base_url} (or ${ev.base_url}/e/${ev.slug}) on ${ev.page || `https://${where}/`}. Redirects are not followed: enter the address the site really answers on. ${hub} reads it again every day.`));
    return fold;
  }

  function logList(ev) {
    const fold = el('details', 'fold');
    fold.append(el('summary', null, `Log (${ev.log.length})`));
    const list = el('ul', 'note vf-log');
    for (const line of ev.log) {
      const item = el('li');
      item.append(el('b', null, `${at(line.at)}: ${line.what}`));
      if (line.detail) item.append(document.createTextNode(` ${line.detail}`));
      list.append(item);
    }
    if (!ev.log.length) list.append(el('li', null, 'Nothing yet.'));
    fold.append(list);
    return fold;
  }

  function row(ev, hub) {
    const item = el('li', 'vf-row');
    const what = el('div', 'what');
    const head = el('div', 'fc-head');
    head.append(el('b', null, ev.name || ev.slug));
    head.append(ev.verified ? tag('Verified', 'is-ok') : tag('Not verified', 'is-quiet'));
    const status = STATUS[ev.status] || [ev.status, 'is-quiet'];
    head.append(tag(status[0], status[1]));
    what.append(head);
    what.append(el('p', null, `${ev.instance ? `From ${ev.instance_name}, ` : ''}${ev.base_url}/e/${ev.slug}${ev.website ? `. Its website: ${ev.website}` : ''}`));
    if (ev.verified) {
      what.append(el('p', null, `Verified since ${at(ev.first_verified)} by ${METHOD[ev.method] || ev.method}${ev.domain ? ` on ${ev.domain}` : ''}. Last good check ${at(ev.last_ok)}.${ev.failures ? ` ${ev.failures} of ${ev.grace} daily checks failed in a row: the tick goes at ${ev.grace}.` : ''}`));
    }
    const last = ev.last_result || {};
    if (last.at) {
      what.append(el('p', `message ${last.ok ? 'is-ok' : 'is-warn'}`, `Checked ${at(last.at)}: ${last.ok ? `passed, by ${METHOD[last.method] || last.method}` : 'did not pass'}. ${last.detail || ''}`));
    }
    if (ev.note) what.append(el('p', 'message is-warn', ev.note));

    // The domain, and where the link is if not on its front page.
    const form = el('form', 'form vf-form');
    form.autocomplete = 'off';
    const line = el('div', 'row');
    const domainLabel = el('label', null, 'Official domain');
    const domain = el('input');
    domain.name = 'domain';
    domain.type = 'text';
    domain.value = ev.domain;
    domain.placeholder = ev.suggested_domain || 'eurofurence.org';
    domain.spellcheck = false;
    domainLabel.append(domain);
    const pageLabel = el('label', null, 'Page with the link (optional)');
    const page = el('input');
    page.name = 'page';
    page.type = 'url';
    page.value = ev.page;
    page.placeholder = `https://${ev.domain || ev.suggested_domain || 'eurofurence.org'}/`;
    pageLabel.append(page);
    line.append(domainLabel, pageLabel);
    form.append(line);
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      act(form.querySelector('button[type=submit]'), `/${encodeURIComponent(ev.key)}/${encodeURIComponent(ev.slug)}`, {
        method: 'PUT', body: { domain: domain.value.trim(), page: page.value.trim() },
      });
    });
    const save = el('button', 'press is-small', 'Save the domain');
    save.type = 'submit';
    const formActions = el('div', 'actions');
    formActions.append(save);
    form.append(formActions);
    what.append(el('p', 'message vf-message'));
    what.lastChild.hidden = true;
    // Folded (2026-12-26): ten open forms hid which event needs something.
    // Open by itself while a domain waits for its proof.
    const more = el('details', 'fold vf-more');
    more.open = Boolean(ev.domain) && !ev.verified;
    more.append(el('summary', null, ev.domain ? `Domain: ${ev.domain}` : 'Set its domain'), form, proofHelp(ev, hub), logList(ev));
    what.append(more);

    const base = `/${encodeURIComponent(ev.key)}/${encodeURIComponent(ev.slug)}`;
    const actions = el('div', 'do');
    if (ev.domain) actions.append(action('Check now', '', (b) => act(b, `${base}/check`, { method: 'POST' })));
    if (!ev.verified && (ev.domain || !ev.instance)) {
      actions.append(action(ev.domain ? 'Verify' : 'Verify directly', 'is-primary', (b) => act(b, `${base}/verify`, { method: 'POST' })));
    }
    // The owner's override: the tick without a proof, for a con known to run
    // the page whose site cannot carry the file or a link.
    if (!ev.verified && ev.instance) {
      const vouch = el('button', 'press is-small', 'Verify by hand');
      vouch.type = 'button';
      vouch.title = 'Give the tick without reading a proof. The daily check leaves it alone; Revoke takes it away.';
      twice(vouch, 'Click again: tick without proof', () => act(vouch, `${base}/vouch`, { method: 'POST' }));
      actions.append(vouch);
    }
    if (ev.verified) {
      const revoke = el('button', 'press is-small is-danger', 'Revoke');
      revoke.type = 'button';
      twice(revoke, 'Click again: the tick goes', () => act(revoke, `${base}/revoke`, { method: 'POST' }));
      actions.append(revoke);
    }
    if (ev.status === 'gone') {
      actions.append(action('Forget', '', (b) => act(b, `${base}/forget`, { method: 'POST' })));
    }
    item.append(what, actions);
    return item;
  }

  function render(data) {
    const host = $('verify-list');
    host.innerHTML = '';
    $('verify-grace').textContent = data.grace;
    const verified = data.events.filter((ev) => ev.verified).length;
    $('verify-count').textContent = verified ? `${verified} verified` : '';
    if (!data.events.length) {
      host.append(el('li', 'note', 'No events yet.'));
      return;
    }
    for (const ev of data.events) host.append(row(ev, data.hub));
  }

  async function load() {
    try {
      render(await api('/verify'));
    } catch (problem) {
      say($('verify-message'), problem.message, 'error');
    }
  }

  A.section('verify', { show: load });

  // The entry in the sidebar only where /admin/api/verify answers: a hub,
  // from home or through Cloudflare Access, logged in.
  function probe() {
    fetch('/admin/api/verify', { credentials: 'same-origin' }).then((r) => {
      $('verify-tab').hidden = !r.ok;
    }, () => {});
  }
  const view = $('app-view');
  if (view) {
    new MutationObserver(() => { if (!view.hidden) probe(); }).observe(view, { attributes: true, attributeFilter: ['hidden'] });
    if (!view.hidden) probe();
  }
})(window.FW_ADMIN);
