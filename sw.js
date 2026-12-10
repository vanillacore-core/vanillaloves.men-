// Keeps the player page itself loadable offline. Songs, lyrics and the playlist
// are NOT cached here; the page stores them in IndexedDB.
const CACHE = 'player-shell-v1';

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE)
      .then(c => Promise.allSettled(['./', 'index.html'].map(u => c.add(u))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Network first for page loads (so updates arrive), cached copy when offline.
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate') return;
  e.respondWith(
    fetch(e.request)
      .then(r => {
        if (r.ok){ const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
        return r;
      })
      .catch(() => caches.match(e.request, {ignoreSearch: true})
        .then(r => r || caches.match('index.html'))
        .then(r => r || caches.match('./')))
  );
});