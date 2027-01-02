/* Discord (2026-12-22, app/discord.py).

   What the settings file sets up (read only here: the keys stay in the
   file), a test post per webhook, ending every Discord login, and each
   con's own Discord: its server, its Furcaster role and a warnings webhook
   in its own channel (kept in the admin database). A webhook address is
   never sent back to the page, only its first characters. ES2018. */
(function (A) {
  'use strict';

  const { $, el, api, say, twice } = A;
  const HOOKS = { warnings: 'Furcaster warnings', broadcast: 'Broadcast', logs: 'Errors from the log', applications: 'Event applications' };

  function state(text, kind) {
    return el('span', `dc-${kind}`, text);
  }

  function hookCell(hook) {
    const cell = el('td');
    if (!hook.set) {
      cell.append(state('Not set up', 'off'));
      return cell;
    }
    if (hook.state === 'gone') cell.append(state('Discord does not know this webhook: deleted?', 'bad'));
    else cell.append(state(hook.name ? `"${hook.name}"` : 'Set', hook.state === 'ok' ? 'ok' : 'off'));
    cell.append(el('br'), el('small', null, hook.hint));
    return cell;
  }

  function row(table, label, ...cells) {
    const tr = el('tr');
    tr.append(el('th', null, label));
    for (const cell of cells) tr.append(cell instanceof Node ? cell : el('td', null, cell));
    table.append(tr);
  }

  function renderSite(data) {
    const table = $('dc-site');
    table.innerHTML = '';
    const app = data.app.client_id && data.app.client_secret;
    row(table, 'Discord application', el('td', null, app ? `Client ${data.app.client_id}` : 'Not set up: DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET'), el('td'));
    row(table, 'Your server', data.server.guild_id || 'Not set', el('td'));
    row(table, 'Furcaster role', data.server.role_furcaster || 'Not set', el('td'));
    row(table, 'Admin role', data.server.role_admin || 'Not set', el('td'));
    const login = el('td');
    login.append(state(data.login.furcaster ? 'Desk: on' : 'Desk: off', data.login.furcaster ? 'ok' : 'off'), document.createTextNode(' · '),
      state(data.login.admin ? 'Admin: on (home network only)' : 'Admin: off', data.login.admin ? 'ok' : 'off'));
    row(table, 'Log in with Discord', login, el('td'));
    for (const name of Object.keys(HOOKS)) {
      const hook = data.webhooks[name];
      const action = el('td');
      if (hook.set) {
        const button = el('button', 'press', 'Send a test');
        button.type = 'button';
        button.addEventListener('click', () => test(`/discord/test/${name}`, button));
        action.append(button);
      }
      row(table, `Webhook: ${HOOKS[name]}`, hookCell(hook), action);
    }
    row(table, 'Log lines sent', data.log_level === 'critical' ? 'Critical only' : 'Errors and critical', el('td'));
    row(table, 'Name in each post', data.instance, el('td'));
  }

  async function test(path, button) {
    button.disabled = true;
    try {
      await api(path, { method: 'POST' });
      say($('dc-message'), 'Sent. Look in the channel: a grey "Test, please ignore".', 'ok');
    } catch (problem) {
      say($('dc-message'), problem.message, 'error');
    }
    button.disabled = false;
  }

  function field(label, name, value, hint) {
    const wrap = el('label', null, label);
    const input = el('input');
    input.type = 'text';
    input.name = name;
    input.value = value || '';
    input.autocomplete = 'off';
    input.spellcheck = false;
    wrap.append(input);
    if (hint) wrap.append(el('small', null, hint));
    return wrap;
  }

  function summaryState(event) {
    const parts = [];
    if (event.guild_id && event.role_furcaster) parts.push('own furcaster role');
    if (event.webhook.set) parts.push(event.webhook.state === 'gone' ? 'webhook gone' : 'own channel');
    if (!parts.length) return state('Not set up', 'off');
    return state(parts.join(', '), event.webhook.state === 'gone' ? 'bad' : 'ok');
  }

  function renderEvent(event) {
    const box = el('details', `dc-event${event.over ? ' is-over' : ''}`);
    const summary = el('summary');
    summary.append(el('b', null, event.name), el('small', null, new Date(event.start).toLocaleDateString()), summaryState(event));
    box.append(summary);
    const form = el('form', 'form');
    form.noValidate = true;
    const ids = el('div', 'row');
    ids.append(
      field('Server ID', 'guild_id', event.guild_id, "The con's Discord server."),
      field('Furcaster role ID', 'role_furcaster', event.role_furcaster, 'Whoever has it posts for this con only.'),
    );
    const hookRow = el('div', 'row');
    hookRow.append(field('Warnings webhook', 'webhook', '', event.webhook.set
      ? `Set (${event.webhook.hint}${event.webhook.name ? `, "${event.webhook.name}"` : ''}). Paste a new one to replace it.`
      : 'Empty: only this site\'s warnings channel.'));
    hookRow.querySelector('input').placeholder = event.webhook.set ? 'Kept as it is' : 'https://discord.com/api/webhooks/...';
    const message = el('p', 'message');
    message.hidden = true;
    const actions = el('div', 'actions');
    if (event.webhook.set) {
      const testButton = el('button', 'press', 'Send a test');
      testButton.type = 'button';
      testButton.addEventListener('click', () => test(`/discord/events/${encodeURIComponent(event.slug)}/test`, testButton));
      const remove = el('button', 'press is-danger', 'Remove the webhook');
      remove.type = 'button';
      twice(remove, 'Click again: it goes', () => save(event.slug, form, message, ''));
      actions.append(testButton, remove);
    }
    const saveButton = el('button', 'press is-primary', 'Save');
    saveButton.type = 'submit';
    actions.append(saveButton);
    form.append(ids, hookRow, message, actions);
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const pasted = form.elements.webhook.value.trim();
      save(event.slug, form, message, pasted || null);
    });
    box.append(form);
    return box;
  }

  async function save(slug, form, message, webhook) {
    say(message, 'Saving ...');
    try {
      const data = await api(`/discord/events/${encodeURIComponent(slug)}`, {
        method: 'PUT',
        body: { guild_id: form.elements.guild_id.value.trim(), role_furcaster: form.elements.role_furcaster.value.trim(), webhook },
      });
      render(data, slug);
      say($('dc-message'), data.note || 'Saved.', data.note ? 'warn' : 'ok');
    } catch (problem) {
      say(message, problem.message, 'error');
    }
  }

  /* ---------- what each role may change (app/desk/permissions.py) ---------- */

  let perms = null;

  function permRow(name, can, allowed, own) {
    const tr = el('tr');
    const head = el('th');
    if (own) {
      for (const [key, hint, most] of [['name', 'Name, e.g. Lead furcaster', 40], ['id', 'Role ID', 22]]) {
        const input = el('input');
        input.type = 'text';
        input.maxLength = most;
        input.value = own[key];
        input.placeholder = hint;
        input.setAttribute('aria-label', hint);
        input.addEventListener('input', () => { own[key] = input.value; });
        head.append(input);
      }
      const drop = el('button', 'press is-small', 'Remove');
      drop.type = 'button';
      drop.addEventListener('click', () => {
        perms.roles.splice(perms.roles.indexOf(own), 1);
        renderPerms();
      });
      head.append(drop);
    } else head.textContent = name;
    tr.append(head);
    for (const key of Object.keys(perms.labels)) {
      const cell = el('td');
      const box = el('input');
      box.type = 'checkbox';
      box.checked = can.indexOf(key) !== -1;
      box.disabled = allowed.indexOf(key) === -1;
      box.setAttribute('aria-label', `${own ? own.name || 'New role' : name}: ${perms.labels[key]}`);
      box.addEventListener('change', () => {
        if (box.checked) can.push(key);
        else can.splice(can.indexOf(key), 1);
      });
      cell.append(box);
      tr.append(cell);
    }
    return tr;
  }

  function renderPerms() {
    const table = $('dc-perm-table');
    const all = Object.keys(perms.labels);
    table.innerHTML = '';
    const head = el('tr');
    head.append(el('th', null, 'Role'));
    for (const key of all) head.append(el('th', null, perms.labels[key]));
    table.append(head,
      permRow('Admin', all.slice(), []),
      permRow('Furcaster', perms.furcaster, all));
    for (const role of perms.roles) table.append(permRow(role.name, role.can, all, role));
    table.append(
      permRow("A con's own Furcaster role", perms.con, perms.con_may),
      permRow('The shared password', perms.password, []));
  }

  $('dc-perm-add').addEventListener('click', () => {
    perms.roles.push({ id: '', name: '', can: [] });
    renderPerms();
  });

  $('dc-perms').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const data = await api('/discord/permissions', {
        method: 'PUT', body: { furcaster: perms.furcaster, con: perms.con, roles: perms.roles },
      });
      render(data);
      say($('dc-perm-message'), 'Saved.', 'ok');
    } catch (problem) {
      say($('dc-perm-message'), problem.message, 'error');
    }
  });

  function render(data, open) {
    perms = data.permissions;
    renderPerms();
    $('dc-file').textContent = data.file || 'discord.env in the data directory';
    $('dc-hours').textContent = data.session_hours;
    renderSite(data);
    const list = $('dc-events');
    list.innerHTML = '';
    const events = data.events.filter((e) => !e.over || e.guild_id || e.webhook.set);
    if (!events.length) list.append(el('p', 'note', 'No events yet.'));
    for (const event of events) {
      const node = renderEvent(event);
      if (event.slug === open) node.open = true;
      list.append(node);
    }
    const redirects = $('dc-redirects');
    redirects.innerHTML = '';
    for (const url of data.redirects) {
      const item = el('li');
      item.append(el('code', null, url));
      redirects.append(item);
    }
    const own = data.events.filter((e) => e.guild_id || e.webhook.set).length;
    $('discord-count').textContent = data.login.furcaster || own ? (own ? String(own) : 'on') : '';
  }

  twice($('dc-end'), 'Click again: everyone logs in again', async () => {
    try {
      await api('/discord/end-logins', { method: 'POST' });
      say($('dc-message'), 'Every Discord login has ended.', 'ok');
    } catch (problem) {
      say($('dc-message'), problem.message, 'error');
    }
  });

  async function load() {
    try {
      render(await api('/discord'));
    } catch (problem) {
      say($('dc-message'), problem.message, 'error');
    }
  }
  A.section('discord', { show: load });
})(window.FW_ADMIN);
