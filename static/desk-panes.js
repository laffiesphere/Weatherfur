/* The furcaster desk: its four parts on screens of every size (part of the
   desk, see desk-core.js).

   The parts are Write, Posted, Weather and Maps. desk.css lays them out:
     wide (1280 px and more)   all four at once: weather and posted on the
                               left, writing in the middle, maps on the right
     middle (960 to 1279 px)   weather and posted on the left; on the right
                               Write or Maps, switched by two tabs
     narrow (under 960 px)     one part at a time, a tab bar at the foot
                               (the A/B "desk-phone": tabs; "scroll" shows
                               them all one under the other instead)
   This file only remembers which part is chosen (data-active on the
   panes), lights its tab, and tells the maps when they come into view: a
   map drawn while hidden has no size. ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const panes = $('dk-panes');
  const WIDE = window.matchMedia('(min-width: 1280px)');
  const MIDDLE = window.matchMedia('(min-width: 960px) and (max-width: 1279.98px)');

  /** The tab that stands for what is on screen: in the middle layout the
      left column is always there, so the right side is Write or Maps. */
  function litTab(active) {
    if (MIDDLE.matches && (active === 'weather' || active === 'live')) return 'write';
    return active;
  }

  function mark() {
    const lit = litTab(panes.dataset.active);
    for (const button of $('dk-tabs').querySelectorAll('button')) {
      const on = button.dataset.pane === lit;
      button.classList.toggle('on', on);
      button.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }

  /** Bring a part into view. */
  function show(name) {
    const changed = panes.dataset.active !== name;
    panes.dataset.active = name;
    mark();
    if (changed && !WIDE.matches) window.scrollTo(0, 0);
    D.emit('pane', name);
  }

  for (const button of $('dk-tabs').querySelectorAll('button')) {
    button.addEventListener('click', () => show(button.dataset.pane));
  }

  // From narrow to wide the maps may come into view without a tap.
  let resized = 0;
  window.addEventListener('resize', () => {
    clearTimeout(resized);
    resized = setTimeout(() => {
      mark();
      D.emit('pane', panes.dataset.active);
    }, 200);
  });

  panes.dataset.active = 'write';
  mark();
  D.show = show;
})();
