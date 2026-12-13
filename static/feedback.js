/* Like or dislike the forecast (2026-12-04), on an event's pages.

   Since 2026-12-07 (the user) a small card that comes up by itself once
   somebody has spent 20 seconds on the event, rather than a block at the foot
   of the page: by then they have read the forecast and can judge it. Only the
   seconds the page is actually on screen count, and they carry over a reload
   in the same tab (sessionStorage). It does not come again that day for that
   event once voted on or closed.

   A press counts at once; a dislike then opens a field to say what was wrong.
   One vote a day per browser and event, which can be changed. See
   app/feedback.py.

   FW_FEEDBACK.show(slug)   slug null: no forecast to judge, so no card

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_FEEDBACK = (function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const T = (key) => (window.EFW_I18N ? EFW_I18N.T(key) : key);
  const box = $('feedback');
  const buttons = Array.from(document.querySelectorAll('#feedback [data-vote]'));
  const AFTER_SECONDS = 20;
  const SEEN_KEY = 'efw.fb.seen'; // seconds on screen this visit
  const GONE_MS = 2600; // how long "Thank you!" stays before the card goes

  let slug = null;
  let mine = null; // { day, id, vote, later }
  let ticker = 0;
  let leaving = 0;
  let up = false; // the card is on screen

  const key = () => `efw.vote.${slug}`;
  const today = () => new Date().toDateString();

  function newId() {
    // Not randomUUID: that one needs https, and an instance may have none.
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  }

  function save() {
    try { localStorage.setItem(key(), JSON.stringify(mine)); } catch (e) { /* private mode */ }
  }

  function paint(note) {
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.vote === mine.vote));
    for (const name of ['thanks', 'failed']) $(`feedback-${name}`).hidden = note !== name;
  }

  /* ---------- the card coming and going ---------- */

  function seen() {
    try { return Number(sessionStorage.getItem(SEEN_KEY)) || 0; } catch (e) { return 0; }
  }

  /** Voted on or closed today: not again until tomorrow. */
  const done = () => Boolean(mine && (mine.vote || mine.later === today()));

  function stopTicking() {
    clearInterval(ticker);
    ticker = 0;
  }

  function tick() {
    if (document.visibilityState !== 'visible') return;
    const total = seen() + 1;
    try { sessionStorage.setItem(SEEN_KEY, String(total)); } catch (e) { /* private mode */ }
    if (total >= AFTER_SECONDS) {
      stopTicking();
      open();
    }
  }

  function arm() {
    if (up || done()) return;
    if (seen() >= AFTER_SECONDS) {
      open();
      return;
    }
    if (!ticker) ticker = setInterval(tick, 1000);
  }

  function open() {
    if (up || done() || !slug) return;
    up = true;
    clearTimeout(leaving);
    $('feedback-close').setAttribute('aria-label', T('fb.close'));
    $('feedback-close').title = T('fb.close');
    box.hidden = false;
    // A frame later, so the card slides in rather than appearing.
    requestAnimationFrame(() => requestAnimationFrame(() => box.classList.add('is-in')));
  }

  function close(after) {
    up = false;
    stopTicking();
    clearTimeout(leaving);
    const go = () => {
      box.classList.remove('is-in');
      leaving = setTimeout(() => { if (!up) box.hidden = true; }, 260);
    };
    if (after) leaving = setTimeout(go, after);
    else go();
  }

  /* ---------- voting ---------- */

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
    save();
    return true;
  }

  function show(next) {
    if (!next) {
      if (up) close();
      stopTicking();
      return;
    }
    if (next === slug) { // a refresh leaves a half-written answer alone
      arm();
      return;
    }
    slug = next;
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key())); } catch (e) { /* private mode */ }
    mine = saved && saved.day === today() ? saved : { day: today(), id: newId(), vote: '' };
    $('feedback-form').hidden = true;
    paint();
    arm();
  }

  for (const button of buttons) {
    button.addEventListener('click', async () => {
      const vote = button.dataset.vote;
      const form = $('feedback-form');
      form.hidden = vote !== 'down';
      if (vote === 'down') $('feedback-text').focus();
      if (vote === mine.vote) return;
      if (await send(vote)) {
        paint(vote === 'up' ? 'thanks' : '');
        if (vote === 'up') close(GONE_MS);
      } else {
        form.hidden = true;
      }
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
      close(GONE_MS);
    }
    submit.disabled = false;
  });

  $('feedback-close').addEventListener('click', () => {
    mine = Object.assign({}, mine, { later: today() });
    save();
    close();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && up && !$('feedback-form').contains(document.activeElement)) $('feedback-close').click();
  });

  return { show };
})();
