/* sw.js - service worker: keeps a copy of the app so it works offline
 * and can be installed. Bump VERSION whenever a file changes. */
const VERSION = "r55-v2";
const FILES = ["./", "index.html", "style.css", "app.js", "ramsey.js", "worker.js",
               "manifest.webmanifest", "icons/icon.svg", "icons/icon-192.png",
               "icons/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(FILES)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)))));
  self.clients.claim();
});

// Network first, so updates show up; the cached copy is used when offline.
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        const copy = res.clone();
        caches.open(VERSION).then((c) => c.put(e.request, copy));
        return res;
      })
      .catch(() => caches.match(e.request)));
});
