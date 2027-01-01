/* Offline copy of the app shell and the last weather payload.

   Why this exists: the site is read on phones inside a convention centre where
   a few thousand people share the same cell towers, and it is served from one
   machine on a home uplink. A cached shell opens the page without waiting for
   either of those, and a cached summary opens it with real numbers instead of
   an error box. Every load served from here is also one that never reaches the
   uplink, which is the same problem app/presence.py exists to apologise for.

   Network-first throughout, deliberately. The pages and their scripts are
   versioned together -- a cached app.js beside a fresh index.html is exactly the
   breakage the no-cache headers in app/main.py were added to prevent -- so the
   network always gets first refusal and the cache is a fallback, never a
   shortcut past a deploy. */

/* Bumped when the stored format changes: v2 stamps each copy with the time it
   was kept, and a v1 entry without that stamp would be read as live data. v3 is
   the redesign, whose shell has new files an old copy would be missing; v4 the
   EF31 look, so nobody's offline copy is a mix of two themes; v5 Weatherfur,
   with the overview and the event pages under /e/. */
const CACHE = 'efw-v136';

/* Enough to draw the page and say something true. Radar frames, model images
   and the video are left out on purpose: they are large, they change
   constantly, and a stale radar picture is worse than a missing one. */
const SHELL = [
  '/',
  '/theme.css',
  '/style.css',
  '/overview.css',
  '/longrange.css',
  '/easy.css',
  '/longrange.js',
  '/climdiagram.js',
  '/climdiagram.css',
  '/home.css',
  '/press.css',
  '/plain.css',
  '/vendor/fonts/signika-latin-wght-normal.woff2',
  '/ab.js',
  '/nav.js',
  '/tips.js',
  '/warncard.js',
  '/warncard.css',
  '/forecastcard.js',
  '/forecastcard.css',
  '/askcard.js',
  '/askcard.css',
  '/furcards.js',
  '/furcards.css',
  '/stillmap.js',
  '/world.js',
  '/theme.js',
  '/stars.js',
  '/vendor/world.land.json',
  '/overview.js',
  '/suit.js',
  '/bring.js',
  '/suit/figure.svg',
  '/icon.svg',
  '/partners/placeholder.svg',
  '/evlook.js',
  '/evlook.css',
  '/app.js',
  '/mappick.js',
  '/fieldgl.js',
  '/windlines.js',
  '/fieldlayer.js',
  '/mapfence.js',
  '/mapcredit.js',
  '/lightning.js',
  '/raincast.js',
  '/feedback.js',
  '/feedback.css',
  '/regimes.js',
  '/vendor/basemap/l0.json',
  '/chart.js',
  '/i18n.js',
  '/loading.js',
  '/mascot.js',
  '/mascot/placeholder.svg',
  '/vendor/leaflet.js',
  '/vendor/leaflet.css',
  '/europe.js',
  '/vendor/europe.geo.json',
];
/* An event page is one document under many addresses (/e/<slug>, /radar,
   /maps); whichever of them was visited is kept as it is fetched. */

/* Paths never worth keeping a copy of.

   /api/load is the live "is the site busy" signal and is served no-store on
   purpose -- a stale "all quiet" is worse than no answer. The image endpoints
   and the media directory are heavy and short-lived. The admin and the
   furcasters' page are logged in and must never answer from a stale copy. */
const SKIP = [/^\/api\/load$/, /^\/tiles\//, /^\/api\/radar\//, /^\/api\/(radar|model|pollen)\.png$/, /^\/media\//, /^\/admin(\/|$)/, /^\/furcaster(\/|$)/];

/* How long to wait for the network before reaching for the cache. Long enough
   that a merely slow connection still wins and the reader gets fresh data,
   short enough that a dead one does not hold the page hostage. */
const NETWORK_TIMEOUT_MS = 3500;

self.addEventListener('install', (event) => {
  // addAll is all-or-nothing, so a half-downloaded shell never becomes the
  // fallback: either this generation cached cleanly or the previous one stands.
  // 'reload' goes past the browser's own cache, which may still hold the
  // files of the release before.
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL.map((path) => new Request(path, { cache: 'reload' })))));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  // Someone else's origin is someone else's to cache: the basemap and DWD tiles
  // come back opaque, so we could not tell a good one from an error page, and
  // they would swamp the store.
  if (url.origin !== self.location.origin) return;
  if (SKIP.some((pattern) => pattern.test(url.pathname))) return;

  event.respondWith(networkFirst(request));
});

/* Stamped onto every copy as it is stored, so the page can tell a cached
   response from a live one and say how old it is. The value is this browser's
   own clock at the moment it was kept, which is the same clock the page later
   compares it against -- a device whose clock is wrong is then still right
   about the age. */
const STORED_AT = 'X-EFW-Stored-At';

async function keep(cache, request, response) {
  const headers = new Headers(response.headers);
  headers.set(STORED_AT, String(Date.now()));
  const body = await response.blob();
  await cache.put(
    request,
    new Response(body, { status: response.status, statusText: response.statusText, headers })
  );
  // A script or style has one address per version (?v=, app/assets.py): the
  // copies of the versions before it go, the shell's plain one included.
  if (!new URL(request.url).searchParams.has('v')) return;
  for (const old of await cache.keys(request, { ignoreSearch: true })) {
    if (old.url !== request.url) await cache.delete(old);
  }
}

/** Give the network first refusal, then fall back to the last good copy. */
async function networkFirst(request) {
  const cache = await caches.open(CACHE);

  const network = fetch(request).then((response) => {
    // Keep whatever arrives even if the race below has already given up on it,
    // so a slow connection still leaves the next load better off than this one.
    // Errors are not worth keeping: a cached 502 would outlive the outage.
    if (response.ok) keep(cache, request, response.clone());
    return response;
  });
  // Claimed below on both paths, but not always in time to count as handled.
  network.catch(() => {});

  try {
    return await withTimeout(network, NETWORK_TIMEOUT_MS);
  } catch (error) {
    const cached = await cache.match(request);
    if (cached) return cached;
    // Nothing kept: hand back the real network failure rather than one of ours,
    // because the browser's own message says more than "timeout" would. Another
    // version of a script or style is only for when the network is gone, never
    // for when it is slow: the page asked for the new one.
    if (!new URL(request.url).searchParams.has('v')) return network;
    try {
      return await network;
    } catch (failure) {
      const other = await cache.match(request, { ignoreSearch: true });
      if (other) return other;
      throw failure;
    }
  }
}

function withTimeout(promise, ms) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('network timeout')), ms);
    promise.then(resolve, reject).finally(() => clearTimeout(timer));
  });
}
