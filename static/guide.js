/* The weather guide: one article per language, the band table filled from
   the scale the API publishes (so its colours and advice are the site's own).

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

(function () {
  const $ = (id) => document.getElementById(id);

  // The line under the title is plain HTML in each article: the owner kept
  // the plain one (A/B "tagline", settled 2026-12-13).
  function showLanguage() {
    const lang = EFW_I18N.getLang();
    for (const article of document.querySelectorAll('article[data-lang]')) {
      article.hidden = article.dataset.lang !== lang;
    }
    for (const button of $('lang-switch').children) {
      button.classList.toggle('active', button.dataset.lang === lang);
    }
    document.title = `${EFW_I18N.T('guide.title')} – Weatherfur`;
    EFW_I18N.apply();
  }

  function drawBands(bands) {
    for (const host of document.querySelectorAll('.guide-bands')) {
      host.innerHTML = '';
      const list = document.createElement('ul');
      list.className = 'guide-bandlist';
      const scale = bands.slice();
      scale.forEach((band, i) => {
        const item = document.createElement('li');
        const chip = document.createElement('span');
        chip.className = 'guide-band';
        chip.style.setProperty('--c', band.color);
        chip.style.setProperty('--c-ink', EFW.contrastText(band.color));
        const upper = i === 0 ? 10 : scale[i - 1].min;
        chip.textContent = `${band.min.toFixed(1)}–${upper.toFixed(1)}`;
        const label = document.createElement('b');
        label.textContent = band.label;
        const advice = document.createElement('span');
        advice.textContent = band.advice || '';
        item.append(chip, label, advice);
        list.append(item);
      });
      host.append(list);
    }
  }

  async function loadBands() {
    try {
      const response = await fetch(`/api/scale?lang=${EFW_I18N.getLang()}`);
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      drawBands(data.bands || EFW.bands());
    } catch (error) {
      drawBands(EFW.bands()); // the built-in copy: colours right, no advice
    }
  }

  for (const button of $('lang-switch').children) {
    button.addEventListener('click', () => {
      EFW_I18N.setLang(button.dataset.lang);
      showLanguage();
      loadBands();
    });
  }
  showLanguage();
  loadBands();
})();
