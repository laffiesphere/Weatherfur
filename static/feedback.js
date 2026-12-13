/* How happy were you with the forecast? A slider on an event's pages
   (2026-12-13; a like and a dislike before it, 2026-12-04).

   A small card that comes up by itself once somebody has spent 20 seconds on
   the event (2026-12-07): by then they have read the forecast and can judge
   it. Only the seconds the page is actually on screen count, and they carry
   over a reload in the same tab (sessionStorage). It does not come again that
   day for that event once answered or closed.

   Why 1 to 5 and not 0 to 10: five faces anyone tells apart at a glance, each
   with its own word (very unhappy, unhappy, okay, happy, very happy), and five
   stops a thumb hits on a phone. Eleven steps would mean guessing between a
   6 and a 7 on a slider too fine to land on.

   Letting go of the slider counts at once, so one tap or drag is an answer.
   Then a few words if they like, then "Thank you!". One answer a day per
   browser and event, which can be changed. See app/feedback.py.

   The card's inside is drawn here, not in index.html, so the whole feature
   lives in this file and feedback.css.

   FW_FEEDBACK.show(slug)   slug null: no forecast to judge, so no card

   ES2018 on purpose: see tests/test_frontend_syntax.py. */
window.FW_FEEDBACK = (function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const T = (key, vars) => (window.EFW_I18N ? EFW_I18N.T(key, vars) : key);
  const box = $('feedback');
  if (!box) return { show() {} };

  const AFTER_SECONDS = 20;
  const SEEN_KEY = 'efw.fb.seen'; // seconds on screen this visit
  const GONE_MS = 2600; // how long "Thank you!" stays before the card goes
  // Arrow keys change the value once per press: wait for the last one
  // rather than sending every step on the way.
  const SETTLE_MS = 600;
  const MIDDLE = 3;

  let slug = null;
  let mine = null; // { day, id, happy, later }: what the server has
  let happy = 0; // where the slider is; 0 until it is touched
  let ticker = 0;
  let leaving = 0;
  let settling = 0;
  let up = false; // the card is on screen

  const key = () => `efw.vote.${slug}`;
  const today = () => new Date().toDateString();
  const word = (n) => T(`fb.h${n}`);

  function newId() {
    // Not randomUUID: that one needs https, and an instance may have none.
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');
  }

  function save() {
    try { localStorage.setItem(key(), JSON.stringify(mine)); } catch (e) { /* private mode */ }
  }

  /* ---------- the face ---------- */

  /* One face for each step, drawn on a 48 x 48 grid. The mouth is a curve
     from corner to corner: its middle point pulled up is a frown, down a
     smile. The ends of the scale get a little more: worried brows at 1,
     laughing eyes and an open grin at 5. */
  const MOUTH_PULL = { 1: 23, 2: 28, 3: 32, 4: 37 }; // y of the curve's pull; 32 is the corners' line

  function faceSvg(n) {
    const eyes = n === 5
      ? '<path class="fb-line" d="M13.5 21.5q3.5-4.5 7 0M27.5 21.5q3.5-4.5 7 0"/>'
      : '<circle cx="17" cy="20" r="2.7"/><circle cx="31" cy="20" r="2.7"/>';
    const brows = n === 1 ? '<path class="fb-line" d="M12 15.5l7-3M36 15.5l-7-3"/>' : '';
    const mouth = n === 5
      ? '<path d="M14 29q10 14 20 0z"/>'
      : `<path class="fb-line" d="M15 32Q24 ${MOUTH_PULL[n]} 33 32"/>`;
    return `<svg viewBox="0 0 48 48" aria-hidden="true" focusable="false"><circle class="fb-skin" cx="24" cy="24" r="22"/>${brows}${eyes}${mouth}</svg>`;
  }

  /* ---------- the card's inside ---------- */

  function build() {
    box.innerHTML = `
      <button type="button" class="feedback-close" id="feedback-close">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>
      </button>
      <label class="feedback-q" id="feedback-q" for="feedback-happy"></label>
      <div class="fb-now" aria-hidden="true">
        <span class="fb-face" id="feedback-face"></span>
        <span class="fb-word" id="feedback-word"></span>
      </div>
      <div class="fb-scale">
        <span class="fb-end">${faceSvg(1)}</span>
        <input type="range" class="fb-range" id="feedback-happy" min="1" max="5" step="1" value="${MIDDLE}">
        <span class="fb-end">${faceSvg(5)}</span>
        <span class="fb-stops" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>
      </div>
      <form class="fb-more" id="feedback-form" hidden>
        <label for="feedback-text" id="feedback-why"></label>
        <textarea id="feedback-text" maxlength="1000" rows="2"></textarea>
        <button type="submit" class="press is-small is-primary" id="feedback-send"></button>
      </form>
      <p class="fb-note" id="feedback-note" role="status"></p>`;
    // No data-i18n in here: paint() writes every word, so a new language
    // only needs show() again (app.js calls it after every load).
  }

  /** Everything that follows the slider or the language. */
  function paint() {
    const shown = happy || MIDDLE;
    box.dataset.happy = happy ? String(happy) : '';
    $('feedback-face').innerHTML = faceSvg(shown);
    $('feedback-word').textContent = happy ? word(happy) : T('fb.hint');
    const range = $('feedback-happy');
    range.setAttribute('aria-valuetext', happy ? T('fb.valuetext', { n: happy, word: word(happy) }) : T('fb.hint'));
    $('feedback-q').textContent = T('fb.question');
    // A low score asks what was off; anything else just leaves room.
    $('feedback-why').textContent = T(happy && happy <= 2 ? 'fb.whatOff' : 'fb.more');
    $('feedback-send').textContent = T($('feedback-text').value.trim() ? 'fb.send' : 'fb.done');
    const closeButton = $('feedback-close');
    closeButton.setAttribute('aria-label', T('fb.close'));
    closeButton.title = T('fb.close');
  }

  function say(note) {
    $('feedback-note').textContent = note ? T(`fb.${note}`) : '';
  }

  /** Back to a fresh question: a new event, or a new day. */
  function reset() {
    clearTimeout(settling);
    happy = 0;
    $('feedback-happy').value = String(MIDDLE);
    $('feedback-text').value = '';
    $('feedback-form').hidden = true;
    box.classList.remove('is-thanked');
    say('');
    paint();
  }

  /* ---------- the card coming and going ---------- */

  function seen() {
    try { return Number(sessionStorage.getItem(SEEN_KEY)) || 0; } catch (e) { return 0; }
  }

  /** Answered or closed today: not again until tomorrow. (`vote` is an
      answer from the like and dislike, before the slider.) */
  const done = () => Boolean(mine && (mine.happy || mine.vote || mine.later === today()));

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
    paint();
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

  /* ---------- answering ---------- */

  async function send(value, text) {
    say('');
    try {
      const response = await fetch('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: mine.id, event: slug, happy: value, text: text || '' }),
      });
      if (!response.ok) throw new Error(String(response.status));
    } catch (error) {
      say('failed');
      return false;
    }
    mine = Object.assign({}, mine, { happy: value });
    save();
    return true;
  }

  /** The slider moved: the face and the word follow at once. */
  function slide() {
    happy = Number($('feedback-happy').value);
    paint();
  }

  /** The slider was let go (or a key pressed): that counts, once it settles. */
  function letGo() {
    slide();
    clearTimeout(settling);
    settling = setTimeout(async () => {
      if (happy !== mine.happy && !(await send(happy, ''))) return;
      $('feedback-form').hidden = false;
    }, SETTLE_MS);
  }

  function thank() {
    box.classList.add('is-thanked');
    say('thanks');
    close(GONE_MS);
  }

  function show(next) {
    if (!next) {
      if (up) close();
      stopTicking();
      return;
    }
    if (next === slug) { // a refresh or a new language leaves a half-given answer alone
      paint();
      arm();
      return;
    }
    slug = next;
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key())); } catch (e) { /* private mode */ }
    mine = saved && saved.day === today() ? saved : { day: today(), id: newId(), happy: 0 };
    reset();
    arm();
  }

  /* ---------- wiring ---------- */

  build();
  const range = $('feedback-happy');
  range.addEventListener('input', slide);
  range.addEventListener('change', letGo);
  // A tap on the thumb where it already sits moves nothing, so no "change":
  // the click still means "this one".
  range.addEventListener('click', letGo);

  $('feedback-text').addEventListener('input', paint);

  $('feedback-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    clearTimeout(settling);
    const submit = $('feedback-send');
    const text = $('feedback-text').value.trim();
    submit.disabled = true;
    const changed = Boolean(text) || happy !== mine.happy;
    if (!changed || await send(happy, text)) thank();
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
