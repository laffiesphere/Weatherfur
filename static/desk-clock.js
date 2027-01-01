/* One time for all the desk's maps ("Lock time", 2026-12-31).

   The maps of one browser can be open in several places: as tabs in the
   desk, in browser tabs and in windows. While the time is locked they share
   an hour and whether it plays. Every page holds the same small state and
   tells the others when it changes; the last word counts.

   One page plays, the others follow. A browser slows down a page in the
   background, so a page that is hidden while it plays leaves the playing
   OPEN, and the first page in view takes it.

   FW_DESKCLOCK.join(page) -> clock, page being
     ready()   it has a map to play
     play()    start playing here
     halt()    stop here, without telling anyone
     follow()  the time, the lock or the playing changed elsewhere
   ES2018. */
window.FW_DESKCLOCK = (function () {
  'use strict';

  const KEY = 'fw.desk.timeLock';
  const OPEN = 'open';

  function join(page) {
    const me = Math.random().toString(36).slice(2);
    // Without it (Safari before 15.4) the lock holds within this page.
    const channel = window.BroadcastChannel ? new BroadcastChannel('fw.desk.time') : null;
    let on = FW_DESK.remember(KEY) !== '0'; // on until someone switches it off
    let at = 0; // the locked time, ms
    let player = ''; // who plays: a page's id, OPEN or nobody

    const tell = () => { if (channel) channel.postMessage({ on, at, player }); };

    /** Take the playing nobody in view has. */
    function resume() {
      if (on && player === OPEN && !document.hidden && page.ready()) page.play();
    }

    function hear(said) {
      if (said.hello) {
        if (on && at) tell();
        return;
      }
      const mine = player === me;
      on = said.on;
      at = said.at || at;
      // Two pages took it at once: the greater id keeps it.
      if (on && mine && said.player !== OPEN && said.player && said.player < me) {
        tell();
        return;
      }
      player = on ? said.player : '';
      if (on && player !== me) page.halt();
      // An hour of ours may have crossed with their "stop": say it again.
      if (on && mine && !player) tell();
      page.follow();
      resume();
    }

    if (channel) {
      channel.onmessage = (event) => hear(event.data);
      channel.postMessage({ hello: true });
    }

    return {
      on: () => on,
      /** The locked time in ms, 0 without one. */
      time: () => (on ? at : 0),
      playing: () => on && player !== '',
      resume,
      lock(want, time, plays) {
        on = want;
        at = time;
        player = on && plays ? me : '';
        FW_DESK.remember(KEY, on ? '1' : '0');
        tell();
      },
      /** This page went to another hour. */
      set(time) {
        at = time;
        if (on) tell();
      },
      /** The hour a page opens with, unless the others have one. */
      start(time) { if (!at) at = time; },
      played(plays) {
        if (!on || (!plays && !player)) return;
        player = plays ? me : '';
        tell();
      },
      /** Hidden while it plays. */
      leave() {
        player = OPEN;
        tell();
      },
    };
  }

  return { join };
})();
