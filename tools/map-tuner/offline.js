/* The site's scripts fetch the base map and the fields; here everything is in
   this file, so the page works without a server. */
(function () {
  'use strict';
  const answer = (body, status) => new Response(body, { status: status || 200 });
  window.fetch = async function (url) {
    const path = String(url);
    if (path.startsWith('sample:')) {
      const text = atob(TUNER.fields[path.slice(7)]);
      const bytes = Uint8Array.from(text, (c) => c.charCodeAt(0));
      return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')));
    }
    const found = TUNER.assets[path];
    return found ? answer(JSON.stringify(found)) : answer('', 404);
  };
})();
