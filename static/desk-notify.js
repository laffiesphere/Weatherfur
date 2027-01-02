/* The furcaster desk: a test notification (part of the desk, see
   desk-core.js), for debugging, 2026-12-13.

   "Send a test notification" goes the way a warning with the notify tick
   goes (the API apps follow and its RSS feed), marked as a test. It never
   shows on the pages, the kiosk or the widget, and the server drops it
   after a few minutes. The server reads it back through each channel and
   says what happened: sent, skipped or failed, and why
   (app/desk/furcasters.py send_test). ES2018. */
(function () {
  'use strict';

  const D = window.FW_DESK;
  const $ = D.$;
  const el = D.el;
  const STATE_WORD = { sent: 'Sent', skipped: 'Skipped', failed: 'Failed' };

  let gone = null; // the timer that marks the test as over
  let testId = null;

  /** One line per channel: its state and name, then why and where to look. */
  function channelLine(channel) {
    const line = el('li', `dk-channel is-${channel.state}`);
    const head = el('p', 'dk-chhead');
    head.append(el('span', 'dk-chstate', STATE_WORD[channel.state] || channel.state), el('b', null, channel.name));
    const words = el('p', 'dk-chwhy', channel.why);
    if (channel.url) {
      const look = el('a', null, 'Open');
      look.href = channel.url;
      look.target = '_blank';
      look.rel = 'noopener';
      words.append(document.createTextNode(' '), look);
    }
    line.append(head, words);
    return line;
  }

  function showReport(report) {
    const list = $('test-report');
    list.innerHTML = '';
    for (const channel of report.channels) list.append(channelLine(channel));
    list.hidden = false;
    testId = report.id;
    const end = new Date(report.end);
    $('test-gone').textContent = `Gone at ${D.clock.format(end)}.`;
    $('test-down').hidden = false;
    $('test-end').hidden = false;
    clearTimeout(gone);
    gone = setTimeout(over, Math.max(0, end.getTime() - Date.now()));
  }

  function over(text) {
    testId = null;
    $('test-gone').textContent = text || 'Gone now.';
    $('test-down').hidden = true;
  }

  async function send() {
    const chosen = D.currentEvent();
    const author = D.authorName();
    const message = $('test-message');
    if (!chosen) {
      D.say(message, 'There is no event to test with: the admin adds them.', 'error');
      return;
    }
    if (!author) {
      D.say(message, 'Say who you are first: pick your name at the top.', 'error');
      return;
    }
    const button = $('test-send');
    button.disabled = true;
    button.textContent = 'Sending...';
    try {
      const report = await D.api('/test-notification', { method: 'POST', body: { event: chosen.slug, author } });
      const failed = report.channels.filter((c) => c.state === 'failed').length;
      D.say(message, failed ? `Sent, but ${failed} channel${failed > 1 ? 's' : ''} failed.` : `Sent for ${chosen.name}.`, failed ? 'error' : 'ok');
      showReport(report);
    } catch (problem) {
      D.say(message, `Not sent: ${problem.message}`, 'error');
    } finally {
      button.disabled = false;
      button.textContent = 'Send a test notification';
    }
  }

  /** Down before its time: the same delete a warning has. */
  async function takeDown() {
    if (!testId) return;
    try {
      await D.api(`/warnings/${encodeURIComponent(testId)}`, { method: 'DELETE' });
      clearTimeout(gone);
      over('Taken down.');
    } catch (problem) {
      D.say($('test-message'), problem.message, 'error');
    }
  }

  $('test-send').addEventListener('click', send);
  $('test-down').addEventListener('click', takeDown);
})();
