/* How an info kiosk is arranged (docs/adr/0002): which blocks, in which order.
   Written "score,now,warnings|hours,parts": a comma between blocks, a bar
   between the two columns of a screen lying on its side. Read by the board
   (display.js) and by the admin's editor; app/events.py checks the same. */

window.FW_KIOSK = (function () {
  /* Block -> the board's tile that draws it. Two blocks of one tile are two
     ways of showing the same thing, so a board has one or the other. */
  const TILES = { score: 'score', now: 'now', facts: 'now', warnings: 'warnings', hours: 'hours', chart: 'hours', parts: 'days', days: 'days' };

  const PRESETS = {
    detailed: { landscape: 'score,facts,warnings|chart', portrait: 'score,facts,warnings,chart,days' },
    simple: { landscape: 'score,now,warnings|hours,parts', portrait: 'score,now,warnings,hours,parts' },
  };

  /** The columns of an arrangement, or null when it names no block at all. */
  function parse(value, orientation) {
    const seen = new Set();
    const columns = String(value || '').split('|').slice(0, 2).map((column) =>
      column.split(',').map((name) => name.trim()).filter((name) => {
        const tile = Object.prototype.hasOwnProperty.call(TILES, name) && TILES[name];
        if (!tile || seen.has(tile)) return false;
        seen.add(tile);
        return true;
      })
    ).filter((column) => column.length);
    if (![...seen].some((tile) => tile !== 'warnings')) return null;
    // Warnings can move, not go: a board that hides one is worse than none.
    if (!seen.has('warnings')) columns[0].push('warnings');
    return orientation === 'portrait' ? [[].concat(...columns)] : columns;
  }

  const format = (columns) => columns.filter((column) => column.length).map((column) => column.join(',')).join('|');

  return { TILES, PRESETS, parse, format };
})();
