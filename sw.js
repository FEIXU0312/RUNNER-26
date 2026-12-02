/* Service Worker — pages network-first (3s), assets cache-first, offline-proof. Bump CACHE version to force refresh. */
const CACHE = 'runner26-v7';
const CORE = ['./', './index.html', './manifest.webmanifest'];
const fresh = (u) => new Request(u, { cache: 'reload' });

self.addEventListener('install', (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    await c.addAll(CORE.map(fresh));
    // optional icons — don't fail install if they're missing
    await Promise.allSettled(
      ['./icon-180.png', './icon-192.png', './icon-512.png'].map((u) => c.add(fresh(u)))
    );
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      const cache = await caches.open(CACHE);
      const network = fetch(req, { cache: 'no-cache' }).then((res) => {
        if (res && res.status === 200) cache.put('./index.html', res.clone());
        return res;
      }).catch(() => null);
      const timeout = new Promise((resolve) => setTimeout(() => resolve(null), 3000));
      const net = await Promise.race([network, timeout]);
      if (net) return net;
      e.waitUntil(network);
      return (await cache.match('./index.html')) || (await network) || Response.error();
    })());
    return;
  }
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(req, { ignoreSearch: true });
    const network = fetch(req).then((res) => {
      if (res && res.status === 200 && res.type === 'basic') cache.put(req, res.clone());
      return res;
    }).catch(() => null);
    // Serve from cache immediately, refresh in background
    if (cached) { e.waitUntil(network); return cached; }
    const net = await network;
    if (net) return net;
    // Offline & not cached: fall back to the app shell for navigations
    if (req.mode === 'navigate') return (await cache.match('./index.html')) || Response.error();
    return new Response('', { status: 504, statusText: 'offline' });
  })());
});
