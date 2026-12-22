/* The furcasters' page (/furcasters, 2026-12-04): each one's trading card, their
   own words and where to find them. ES2018. */
(function () {
  'use strict';

  const host = document.getElementById('fcp-list');
  let list = [];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function entry(who, index) {
    const box = el('article', 'fcp-one');
    if (who.slug) box.id = who.slug;
    const words = el('div', 'fcp-words');
    words.append(el('h2', null, who.name));
    const about = who.about || {};
    words.append(el('p', 'fcp-about', about[EFW_I18N.getLang()] || about.en || ''));
    const links = (who.links || []).filter((link) => /^https?:\/\//.test(link.url || ''));
    if (links.length) {
      const row = el('p', 'fcp-links');
      for (const link of links) {
        const a = el('a', 'press is-small', link.label);
        a.href = link.url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        row.append(a);
      }
      words.append(row);
    }
    const card = el('div', 'fcp-card');
    card.setAttribute('role', 'list');
    card.append(FW_FURCARD.card(Number(who.number) || index + 1, 1, who));
    box.append(card, words);
    return box;
  }

  function render() {
    host.innerHTML = '';
    list.forEach((who, index) => host.append(entry(who, index)));
    guideLink();
  }

  /* How their warnings work is in the guide, which holds both languages
     (sections en-… and de-…). */
  const GUIDE = { en: 'How furcaster advisories work', de: 'So funktionieren Furcaster-Hinweise' };
  function guideLink() {
    const link = document.getElementById('fcp-guide');
    if (!link) return;
    const lang = EFW_I18N.getLang() === 'de' ? 'de' : 'en';
    link.href = `/guide#${lang}-furcasters`;
    link.textContent = GUIDE[lang];
  }

  EFW_I18N.apply();
  guideLink();
  FW_FURCARD.foil(host);
  FW_FURCARD.load().then((found) => {
    list = found.sort((a, b) => Boolean(b.lead) - Boolean(a.lead));
    render();
    // The entries were not there yet when the browser looked for #laffie.
    const target = location.hash && document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView();
  });
  const langs = document.getElementById('lang-switch');
  const mark = () => {
    for (const button of langs.children) button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
  };
  for (const button of langs.children) {
    button.addEventListener('click', () => {
      EFW_I18N.setLang(button.dataset.lang);
      EFW_I18N.apply();
      mark();
      render();
    });
  }
  mark();
})();
