/* Day or night, on every page that has a switch (2026-11-21).

   The device decides first: a light system setting gets the day, a dark one
   the night (prefers-color-scheme). A click on the switch overrides that and
   is kept in this browser (fw.theme); while nobody has clicked, a change of
   the system setting is followed at once.

   Puts data-theme="light" on <html> for the day; the night needs nothing (the
   site was made dark). The front page's switch is its sun and moon
   (#theme-toggle.sky); the other pages have a plain button (.theme-btn) with
   the same id. The API reference also turns Swagger UI's own dark mode on or
   off (html[data-swagger]). Loaded in <head>, before the page is drawn, so it
   never flashes the wrong one. Anything that draws its own colours (the
   globe, the stars) listens for "fw-theme" on window. ES2018. */
(function () {
  'use strict';
  const KEY = 'fw.theme';
  const root = document.documentElement;
  const system = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;
  // Pages without i18n.js (the API pages) still need words on the button.
  const WORDS = { 'theme.toDay': 'Switch to light mode', 'theme.toNight': 'Switch to dark mode' };

  function stored() {
    try {
      const value = localStorage.getItem(KEY);
      return value === 'light' || value === 'dark' ? value : null;
    } catch (error) {
      return null; // private window: the system decides, nothing remembered
    }
  }

  const fromSystem = () => (system && system.matches ? 'light' : 'dark');
  let theme = stored() || fromSystem();

  function word(key) {
    const i18n = window.EFW_I18N;
    const text = i18n ? i18n.T(key) : '';
    return text && text !== key ? text : WORDS[key];
  }

  function apply(next) {
    theme = next;
    if (theme === 'light') root.setAttribute('data-theme', 'light');
    else root.removeAttribute('data-theme');
    if (root.hasAttribute('data-swagger')) root.classList.toggle('dark-mode', theme !== 'light');
    const meta = document.querySelector('meta[name="theme-color"]');
    // The phone's bar takes the page's own ground (the day sky may be an A/B variant).
    let ground = '';
    try { ground = getComputedStyle(root).getPropertyValue('--n-950').trim(); } catch (error) { ground = ''; }
    if (meta) meta.setAttribute('content', ground || (theme === 'light' ? '#b8d2ee' : '#0e1116'));
    const button = document.getElementById('theme-toggle');
    if (button) {
      const label = word(theme === 'light' ? 'theme.toNight' : 'theme.toDay');
      button.setAttribute('aria-label', label);
      button.title = label;
      button.setAttribute('aria-pressed', theme === 'light' ? 'false' : 'true');
    }
  }
  apply(theme);

  function announce() {
    window.dispatchEvent(new CustomEvent('fw-theme', { detail: theme }));
  }

  // Someone switched their device while the page is open, and has not chosen
  // here: follow it.
  if (system) {
    const follow = () => {
      if (stored()) return;
      apply(fromSystem());
      announce();
    };
    if (system.addEventListener) system.addEventListener('change', follow);
    else if (system.addListener) system.addListener(follow);
  }

  document.addEventListener('fw:lang', () => apply(theme)); // the button's name

  function wire() {
    const button = document.getElementById('theme-toggle');
    if (!button) return;
    apply(theme);
    button.addEventListener('click', () => {
      // A moment of transition on the colours, only for the switch itself.
      root.classList.add('theme-turning');
      apply(theme === 'light' ? 'dark' : 'light');
      try {
        // Back to the system's own choice: forget the override, so a later
        // change of the device setting is followed again.
        if (theme === fromSystem()) localStorage.removeItem(KEY);
        else localStorage.setItem(KEY, theme);
      } catch (error) {
        /* not remembered */
      }
      announce();
      setTimeout(() => root.classList.remove('theme-turning'), 600);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wire);
  else wire();
})();
