// Service Worker: macht die Seite nach dem ersten Besuch offline nutzbar.
// build.py setzt unten die Build-Kennung (Prüfsumme aller Dateien) und die Seitendateien ein.
const CACHE = "ocr-__BUILD__";
const SHELL = __FILES__;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("ocr-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

// Eigene Dateien: erst aus dem Speicher, sonst aus dem Netz holen und merken.
// Fremde Adressen (Sprachdaten vom CDN) speichert tesseract.js selbst im Browser.
self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;
  event.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(req.mode === "navigate" ? "./" : req, { ignoreSearch: true });
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) cache.put(req, res.clone());
      return res;
    }),
  );
});
