/* "Add to Discord" in the form at /add-event (2026-12-28,
   app/signup/discord_connect.py), and the small page its window ends on.

   The button opens Discord's own window. There the con picks its server; the
   window comes back to this site, hands the server's roles to the form
   (BroadcastChannel, this site's own pages only, for the very tab that asked)
   and closes. The form then shows the roles by name. Each role carries a
   signed "pick", the only thing sent back.

   For static/add-event.js and my-event.js: FW_DISCORD.init(on), .set(sent),
   .problem(), .body() and .said(); "fw:discord" says that something changed. Without the connection (or in a browser without BroadcastChannel)
   nothing changes: the two ID fields stay, where the site takes them. ES2018. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const T = (key, vars) => (window.EFW_I18N ? window.EFW_I18N.T(key, vars) : key);
  const CHANNEL = 'fw-discord';
  const channel = window.BroadcastChannel ? new BroadcastChannel(CHANNEL) : null;

  /* ---------- the window, back from Discord ---------- */

  const done = $('discord-done');
  if (done) {
    const data = JSON.parse(done.textContent);
    const words = () => {
      $('discord-done-title').textContent = data.problem ? T('apply.discord.not') : T('apply.discord.yes', { server: data.server });
      $('discord-done-text').textContent = `${data.problem ? `${T(`apply.discord.${data.problem}`)} ` : ''}${T('apply.discord.back')}`;
    };
    words();
    document.addEventListener('fw:lang', words);
    if (channel && data.tab) {
      // The form says it has it: only then may the window go.
      channel.onmessage = (event) => { if (event.data && event.data.got === data.tab) window.close(); };
      channel.postMessage(data);
    }
    return;
  }

  /* ---------- the form ---------- */

  if (!$('discord-connect')) return;
  let on = false;
  let tab = '';
  let server = ''; // the name of the connected server
  let kept = null; // { guild, role, name }: what the application holds already
  let roles = []; // just connected: [{ name, pick }]
  let problem = '';

  function draw() {
    $('discord-connect').hidden = !on;
    $('discord-ids').hidden = on;
    if (!on) return;
    $('discord-chosen').hidden = !server;
    $('discord-remove').hidden = !server;
    $('discord-server').textContent = server;
    $('discord-add').textContent = T(server ? 'apply.discord.again' : 'apply.discord.add');
    const pick = $('discord-pick');
    const chosen = pick.value;
    pick.replaceChildren();
    if (roles.length) pick.append(new Option(T('apply.discord.choose'), ''));
    else if (kept) pick.append(new Option(kept.name, ''));
    for (const role of roles) pick.append(new Option(role.name, role.pick));
    if (roles.some((role) => role.pick === chosen)) pick.value = chosen;
    pick.disabled = !roles.length;
    const message = $('discord-message');
    message.hidden = !problem;
    message.textContent = problem ? T(`apply.discord.${problem}`) : '';
    message.className = 'apply-message is-error';
    document.dispatchEvent(new CustomEvent('fw:discord'));
  }

  if (channel) {
    channel.onmessage = (event) => {
      const data = event.data || {};
      if (!tab || data.tab !== tab) return;
      channel.postMessage({ got: tab });
      problem = data.problem || '';
      if (!problem) {
        server = data.server;
        roles = data.roles;
        kept = null;
        draw();
        // One role that is plainly meant: chosen already.
        const likely = roles.filter((role) => /furcast|weather|wetter/i.test(role.name));
        if (likely.length === 1) $('discord-pick').value = likely[0].pick;
        $('discord-pick').focus();
      }
      draw();
    };
  }

  $('discord-add').addEventListener('click', () => {
    tab = Array.from(crypto.getRandomValues(new Uint8Array(12)), (n) => n.toString(16).padStart(2, '0')).join('');
    problem = '';
    draw();
    const opened = window.open(`/auth/discord/server?tab=${tab}`, 'fw-discord', 'popup,width=520,height=820');
    if (!opened) { problem = 'blocked'; draw(); }
  });

  $('discord-remove').addEventListener('click', () => {
    server = '';
    roles = [];
    kept = null;
    problem = '';
    draw();
    $('discord-add').focus();
  });

  document.addEventListener('fw:lang', draw);

  window.FW_DISCORD = {
    /** Whether the site offers the connection. */
    init(offered) {
      on = Boolean(offered && channel);
      draw();
    },
    /** What the application holds, when it is opened again to be changed. */
    set(sent) {
      $('discord-guild').value = sent.discord_guild || '';
      $('discord-role').value = sent.discord_role || '';
      const names = sent.discord_names || { server: sent.discord_guild, role: sent.discord_role };
      kept = sent.discord_guild ? { guild: sent.discord_guild, role: sent.discord_role, name: names.role } : null;
      server = kept ? names.server : '';
      roles = [];
      problem = '';
      draw();
    },
    /** The key of a sentence if a role is still to be chosen, or "". */
    problem() {
      return on && roles.length && !$('discord-pick').value ? 'apply.discord.needRole' : '';
    },
    /** What is chosen, in words; "" for nothing. */
    said() {
      if (!on) return $('discord-guild').value.trim();
      const role = $('discord-pick').selectedOptions[0];
      return server ? [server, role && ($('discord-pick').value || kept) ? role.text : ''].filter(Boolean).join(', ') : '';
    },
    /** The fields for the application. */
    body() {
      if (!on) return { discord_guild: $('discord-guild').value.trim(), discord_role: $('discord-role').value.trim() };
      if (roles.length) return { discord_pick: $('discord-pick').value };
      return kept ? { discord_guild: kept.guild, discord_role: kept.role } : {};
    },
  };
})();
