/* Like or dislike the forecast (2026-12-04), under an event's forecast.

   A press counts at once; a dislike then opens a field to say what was wrong.
   One vote a day per browser and event, which can be changed. See
   app/feedback.py.

   FW_FEEDBACK.show(slug)   slug null: no forecast to judge, so no buttons

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_FEEDBACK = (function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const buttons = Array.from(document.querySelectorAll('#feedback [data-vote]'));
  let slug = null;
  let mine = null; // { day, id, vote }

  const key = () => `efw.vote.${slug}`;
  const today = () => new Date().toDateString();

  function newId() {
    // Not randomUUID: that one needs https, and an instance may have none.
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  }

  function paint(note) {
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.vote === mine.vote));
    for (const name of ['thanks', 'failed']) $(`feedback-${name}`).hidden = note !== name;
  }

  async function send(vote, text) {
    const before = mine;
    mine = Object.assign({}, mine, { vote });
    paint();
    try {
      const response = await fetch('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: mine.id, event: slug, vote, text: text || '' }),
      });
      if (!response.ok) throw new Error(String(response.status));
    } catch (error) {
      mine = before;
      paint('failed');
      return false;
    }
    try { localStorage.setItem(key(), JSON.stringify(mine)); } catch (e) { /* private mode */ }
    return true;
  }

  function show(next) {
    $('feedback').hidden = !next;
    if (!next || next === slug) return; // a refresh leaves a half-written answer alone
    slug = next;
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key())); } catch (e) { /* private mode */ }
    mine = saved && saved.day === today() ? saved : { day: today(), id: newId(), vote: '' };
    $('feedback-form').hidden = true;
    paint();
  }

  for (const button of buttons) {
    button.addEventListener('click', async () => {
      const vote = button.dataset.vote;
      const form = $('feedback-form');
      form.hidden = vote !== 'down';
      if (vote === 'down') $('feedback-text').focus();
      if (vote === mine.vote) return;
      if (await send(vote)) paint(vote === 'up' ? 'thanks' : '');
      else form.hidden = true;
    });
  }

  $('feedback-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const submit = event.currentTarget.querySelector('button');
    submit.disabled = true;
    if (await send('down', $('feedback-text').value)) {
      $('feedback-form').hidden = true;
      $('feedback-text').value = '';
      paint('thanks');
    }
    submit.disabled = false;
  });

  return { show };
})();
