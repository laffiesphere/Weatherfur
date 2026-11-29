/* Hover cards for the event page (2026-11-24), the same as the front
   page's (overview.js keeps its own copy, built first): point at a thing
   and a small card above it says more. FW_TIPS.set(node, build) where
   build() returns the card's content. Classes .day-tip* as in home.css,
   repeated in longrange.css for the pages without home.css. ES2018. */
window.FW_TIPS = (function () {
  'use strict';
  const tips = new WeakMap();
  let node = null;
  let target = null;

  function show(on) {
    const build = tips.get(on);
    if (!build) return;
    if (!node) {
      node = document.createElement('div');
      node.className = 'day-tip';
      node.setAttribute('role', 'tooltip');
      document.body.append(node);
    }
    target = on;
    node.innerHTML = '';
    node.append(build());
    node.hidden = false;
    const box = on.getBoundingClientRect();
    const own = node.getBoundingClientRect();
    const left = Math.max(8, Math.min(window.innerWidth - own.width - 8, box.left + box.width / 2 - own.width / 2));
    let top = box.top - own.height - 10;
    const below = top < 8;
    if (below) top = box.bottom + 10;
    node.classList.toggle('is-below', below);
    node.style.left = `${left}px`;
    node.style.top = `${top}px`;
    node.style.setProperty('--arrow', `${box.left + box.width / 2 - left}px`);
  }

  function hide() {
    if (node) node.hidden = true;
    target = null;
  }

  document.addEventListener('mouseover', (event) => {
    const on = event.target.closest && event.target.closest('.has-tip');
    if (on === target) return;
    if (on) show(on);
    else hide();
  });
  document.addEventListener('focusin', (event) => {
    const on = event.target.closest && event.target.closest('.has-tip');
    if (on) show(on);
  });
  document.addEventListener('focusout', hide);
  window.addEventListener('scroll', hide, { passive: true });

  return {
    set(on, build) {
      tips.set(on, build);
      on.classList.add('has-tip');
      on.removeAttribute('title');
    },
    hide,
  };
})();
