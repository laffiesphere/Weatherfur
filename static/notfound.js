/* The 404 page (static/404.html, 2026-11-24): kept simple on purpose, the
   cloud, one line and one way back, in the visitor's language. ES2018. */
(function () {
  'use strict';
  const WORDS = {
    en: { title: 'Something went wrong.', home: 'To the front page' },
    de: { title: 'Da ist etwas schiefgelaufen.', home: 'Zur Startseite' },
  };
  const lang = window.EFW_I18N && EFW_I18N.getLang && EFW_I18N.getLang() === 'de' ? 'de' : 'en';
  document.documentElement.lang = lang;
  for (const node of document.querySelectorAll('[data-nf]')) node.textContent = WORDS[lang][node.dataset.nf];
  document.title = `404 – Weatherfur`;
})();
