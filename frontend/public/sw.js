const CACHE_NAME = 'jaldrishti-v1';
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/src/main.jsx',
  '/src/App.jsx',
  '/manifest.json'
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS);
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  
  // Cache-first for static local assets
  if (STATIC_ASSETS.includes(url.pathname) || url.hostname === 'localhost' || url.hostname === '127.0.0.1') {
    if (!url.pathname.startsWith('/api/')) {
      e.respondWith(
        caches.match(e.request).then((cached) => {
          return cached || fetch(e.request);
        })
      );
      return;
    }
  }

  // Network-first with offline fallback for API requests
  if (url.pathname.startsWith('/api/')) {
    e.respondWith(
      fetch(e.request)
        .then((response) => {
          // Clone and save response in cache
          const responseClone = response.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(e.request, responseClone);
          });
          return response;
        })
        .catch(() => {
          // Offline: look up in cache and notify client of staleness
          return caches.match(e.request).then((cachedResponse) => {
            if (cachedResponse) {
              // Notify active clients that we served stale data
              self.clients.matchAll().then((clients) => {
                clients.forEach((client) => {
                  client.postMessage({
                    type: 'STALE_DATA_SERVED',
                    url: e.request.url,
                    timestamp: new Date().toISOString()
                  });
                });
              });
              return cachedResponse;
            }
            // Return dummy json if absolutely nothing matches
            return new Response(JSON.stringify({ 
              error: 'Offline and no cached data available.' 
            }), {
              status: 503,
              headers: { 'Content-Type': 'application/json' }
            });
          });
        })
    );
  }
});
