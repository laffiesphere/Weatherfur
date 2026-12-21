/* The 404 page (static/404.html, 2026-11-24): kept simple on purpose, the
   cloud, one line and one way back, in the visitor's language. ES2018. */
(function () {
  'use strict';
  // "Something went wrong" was wrong for a missing page (copy round
  // 2026-12-13). The owner picked the furry line over a plain "This page is
  // not here." (A/B "tone", settled 2026-12-13): a light word fits a page
  // that is no emergency.
  const WORDS = {
    en: { title: 'This page wandered off to the headless lounge.', home: 'Back to the front page' },
    de: { title: 'Diese Seite ist in die Headless Lounge verschwunden.', home: 'Zurück zur Startseite' },
  };
  function show() {
    const lang = window.EFW_I18N && EFW_I18N.getLang && EFW_I18N.getLang() === 'de' ? 'de' : 'en';
    document.documentElement.lang = lang;
    for (const node of document.querySelectorAll('[data-nf]')) node.textContent = WORDS[lang][node.dataset.nf];
  }
  show();
  // The flag in the bar (2026-12-21, nav.js plainLang) says when it changes.
  document.addEventListener('fw:lang', show);
  document.title = `404 – Weatherfur`;
})();
