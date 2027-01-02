/* The furcaster desk: being a contact for the event (part of the desk, see
   desk-core.js; app/desk/contacts.py). One tap says yes, on site or not, or no;
   it is saved at once. Everyone answers for themselves: a Discord login is
   its own name, the shared password the one picked at the top. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const buttons = [...$('co-choice').querySelectorAll('button')];
  let data = { contacts: [], me: '', may_remove: false };
  let on = false; // this side is showing

  const me = () => data.me || D.authorName();

  function render() {
    const chosen = D.currentEvent();
    const mine = data.contacts.find((c) => c.name === me());
    const now = mine ? (mine.onsite ? 'onsite' : 'remote') : 'none';
    $('co-heading').textContent = chosen ? chosen.name : 'No event';
    $('co-label').textContent = me() ? `Is ${me()} a contact for this event?` : 'Say who you are first: pick your name at the top.';
    for (const b of buttons) {
      b.disabled = !chosen || !me();
      b.classList.toggle('on', b.dataset.choice === now);
      b.setAttribute('aria-pressed', b.dataset.choice === now ? 'true' : 'false');
    }
    $('co-all').hidden = !data.contacts.length;
    $('co-list').replaceChildren(...data.contacts.map((c) => {
      const row = el('div', 'co-entry');
      row.append(FW_ASK.people([c], null), el('span', 'dk-sub', c.onsite ? 'on site' : 'not there'));
      if (data.may_remove && c.name !== me()) {
        const remove = el('button', 'dk-act is-danger', 'Take off');
        remove.type = 'button';
        D.twice(remove, 'Tap again', () => send(c.name, 'none'));
        row.append(remove);
      }
      return row;
    }));
  }

  /** Every answer is the list as it stands then. */
  async function ask(path, options) {
    const slug = (D.currentEvent() || {}).slug;
    try {
      const answer = await D.api(path, options);
      if (slug !== (D.currentEvent() || {}).slug) return false; // another event was picked meanwhile
      data = answer;
      render();
      return true;
    } catch (problem) {
      D.say($('co-message'), problem.message, 'error');
      return false;
    }
  }

  const load = () => {
    const chosen = D.currentEvent();
    return chosen ? ask(`/contacts?event=${encodeURIComponent(chosen.slug)}`) : render();
  };

  async function send(name, choice) {
    const event = D.currentEvent().slug;
    const saved = choice === 'none'
      ? await ask(`/contacts?event=${encodeURIComponent(event)}&name=${encodeURIComponent(name)}`, { method: 'DELETE' })
      : await ask('/contacts', { method: 'PUT', body: { event, name, onsite: choice === 'onsite' } });
    if (saved) D.say($('co-message'), 'Saved. The event page follows within two minutes.', 'ok');
  }

  for (const b of buttons) b.addEventListener('click', () => send(me(), b.dataset.choice));

  D.on('side', (name) => {
    on = name === 'contact';
    if (on) load();
  });
  D.on('author', render);
  D.on('event', () => {
    D.say($('co-message'), '');
    data = Object.assign({}, data, { contacts: [] });
    render();
    if (on) load();
  });
})();
