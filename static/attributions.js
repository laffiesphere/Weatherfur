/* The attributions page: the list from /api/attributions, one card per group,
   each entry its name (linked), what the site uses it for and its licence.

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

(function () {
  const $ = (id) => document.getElementById(id);
  let data = null;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function link(text, href) {
    if (!/^https?:\/\//.test(href || '')) return el('span', null, text);
    const a = el('a', null, text);
    a.href = href;
    a.rel = 'noopener';
    return a;
  }

  function draw() {
    const host = $('attr-groups');
    if (!data) return;
    const lang = EFW_I18N.getLang();
    host.innerHTML = '';
    for (const group of data.groups || []) {
      const card = el('section', 'card attr-group');
      card.id = `attr-${group.id}`;
      card.append(el('h2', null, group.title[lang] || group.title.en));
      const list = el('dl', 'attr-list');
      for (const item of group.items || []) {
        const name = el('dt');
        if (item.html) name.innerHTML = item.name; // the operator's own config.json credit
        else name.append(link(item.name, item.url));
        const what = el('dd');
        what.append(el('span', 'attr-what', item.what[lang] || item.what.en));
        if (item.licence) {
          const licence = el('span', 'attr-licence');
          licence.append(link(item.licence, item.licence_url));
          what.append(licence);
        }
        list.append(name, what);
      }
      card.append(list);
      host.append(card);
    }
  }

  function showLanguage() {
    for (const button of $('lang-switch').children) {
      button.classList.toggle('active', button.dataset.lang === EFW_I18N.getLang());
    }
    document.title = `${EFW_I18N.T('attr.title')} – Weatherfur`;
    EFW_I18N.apply();
    draw();
  }

  for (const button of $('lang-switch').children) {
    button.addEventListener('click', () => {
      EFW_I18N.setLang(button.dataset.lang);
      showLanguage();
    });
  }
  showLanguage();
  fetch('/api/attributions')
    .then((response) => {
      if (!response.ok) throw new Error(String(response.status));
      return response.json();
    })
    .then((body) => {
      data = body;
      draw();
    })
    .catch(() => {
      $('attr-groups').innerHTML = '';
      $('attr-groups').append(el('p', 'attr-loading', EFW_I18N.T('attr.failed')));
    });
})();
