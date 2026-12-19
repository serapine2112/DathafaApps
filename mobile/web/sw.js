const CACHE = 'dathafa-' + BUILD;
self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const fetchList = [];
    for (const path of FILES) {
      if (LARGE[path]) {
        const previous = await caches.match(path);
        if (previous && previous.ok) {
          const hash = await crypto.subtle.digest('SHA-256', await previous.clone().arrayBuffer());
          const hex = Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2, '0')).join('');
          if (hex === LARGE[path]) {
            await cache.put(path, previous);
            continue;
          }
        }
      }
      fetchList.push(new Request(path, {cache:'reload'}));
    }
    await cache.addAll(fetchList);
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith('dathafa-') && key !== CACHE) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin || req.headers.has('Authorization')) return;
  const path = (url.pathname === '/' || url.pathname === '/app-v3') ? '/index.html' : url.pathname.replace(/^\/static\/v3\//, '/static/');
  if (!FILES.includes(path)) return;
  event.respondWith(caches.open(CACHE).then(cache => cache.match(path)).then(hit => hit || fetch(req)));
});
