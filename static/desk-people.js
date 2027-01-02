/* The furcaster desk: the write part's sides, and picking furcasters (part
   of the desk, see desk-core.js; used by desk-forecast.js, desk-contact.js).

   The sides are Advisory, Forecast and Contact; a login sees those its
   role may use (`can`, app/desk/permissions.py). ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const pane = $('pane-write');
  const NEEDS = { advisory: 'advisories', forecast: 'forecasts', contact: 'contacts' };

  function side(name) {
    pane.classList.toggle('is-forecast', name === 'forecast');
    pane.classList.toggle('is-contact', name === 'contact');
    for (const b of $('dk-side').querySelectorAll('button')) {
      const on = b.dataset.side === name;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    D.emit('side', name);
  }

  for (const b of $('dk-side').querySelectorAll('button')) b.addEventListener('click', () => side(b.dataset.side));
  // Editing a posted advisory opens its form: that side has to show.
  const edit = D.edit;
  D.edit = (w) => {
    side('advisory');
    edit(w);
  };

  /** Who is at the desk, as a list of none or one. */
  D.me = () => [D.authorName()].filter(Boolean);

  /** A name with their picture, for the cards. */
  D.person = (name) => ({ name, icon: ((D.state.session.profiles || []).find((p) => p.name === name) || {}).icon });

  /** Pick any number of furcasters: a button for everyone with a card, for
      whoever is at the desk and for the names already on it. A Discord login
      signs for itself only: the others' names stand there, not to be pressed
      (app/desk/forecasts.py _signers). */
  D.chooser = (host, changed) => {
    let picked = [];
    const draw = () => {
      const alone = D.state.session.via === 'discord';
      const all = (D.state.session.names || []).concat(D.me(), picked);
      host.replaceChildren(...all.filter((name, i) => all.indexOf(name) === i).map((name) => {
        const on = picked.indexOf(name) !== -1;
        const b = el('button', on ? 'on' : '', name);
        b.type = 'button';
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
        b.disabled = alone && (name !== D.me()[0] || (on && picked.length === 1));
        b.addEventListener('click', () => {
          picked = on ? picked.filter((n) => n !== name) : picked.concat(name);
          draw();
          changed();
        });
        return b;
      }));
    };
    return {
      value: () => picked.slice(),
      set: (names) => {
        picked = names.filter((name, i) => names.indexOf(name) === i);
        draw();
        changed();
      },
    };
  };

  D.on('start', (session) => {
    const can = session.can || [];
    const buttons = [...$('dk-side').querySelectorAll('button')];
    for (const b of buttons) b.hidden = can.indexOf(NEEDS[b.dataset.side]) === -1;
    const open = buttons.filter((b) => !b.hidden);
    $('dk-side').hidden = open.length < 2;
    side(open.length ? open[0].dataset.side : 'advisory');
  });
})();
