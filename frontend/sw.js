// Minimal service worker — makes the app installable
self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  // Network-first, no aggressive caching yet
  event.respondWith(fetch(event.request).catch(() => caches.match(event.request)));
});