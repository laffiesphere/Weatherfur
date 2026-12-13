/* The 404 page (static/404.html, 2026-11-24): kept simple on purpose, the
   cloud, one line and one way back, in the visitor's language. ES2018. */
(function () {
  'use strict';
  // "Something went wrong" was wrong for a missing page (copy round
  // 2026-12-13). How furry it may sound is an A/B choice (ab.js "tone").
  const PLAIN = {
    en: { title: 'This page is not here.', home: 'To the front page' },
    de: { title: 'Diese Seite gibt es nicht.', home: 'Zur Startseite' },
  };
  const FURRY = {
    en: { title: 'This page wandered off to the headless lounge.', home: 'Back to the front page' },
    de: { title: 'Diese Seite ist in die Headless Lounge verschwunden.', home: 'Zurück zur Startseite' },
  };
  const WORDS = window.FW_AB && FW_AB.get('tone') === 'furry' ? FURRY : PLAIN;
  const lang = window.EFW_I18N && EFW_I18N.getLang && EFW_I18N.getLang() === 'de' ? 'de' : 'en';
  document.documentElement.lang = lang;
  for (const node of document.querySelectorAll('[data-nf]')) node.textContent = WORDS[lang][node.dataset.nf];
  document.title = `404 – Weatherfur`;
})();
