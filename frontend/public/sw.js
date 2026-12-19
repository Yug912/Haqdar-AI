// Service worker: cache the app shell so it opens offline, plus the offline eligibility bundle (F25).
const CACHE = "haqdar-shell-v3";
const SHELL = ["/", "/offline.html", "/manifest.webmanifest", "/icons/icon.svg", "/icons/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE && !k.startsWith("haqdar-offline")).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method === "GET" && url.pathname.endsWith("/criteria/export")) {
    // F25 offline bundle (any origin): network first, the last copy when offline
    e.respondWith(fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open("haqdar-offline-v1").then((c) => c.put(req, copy)); }
      return res;
    }).catch(() => caches.open("haqdar-offline-v1").then((c) => c.match(req)).then((r) => r || Response.error())));
    return;
  }
  if (req.method !== "GET" || url.origin !== location.origin) return; // API calls go straight to the network
  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy));
        return res;
      }).catch(() => caches.match(req).then((r) => r || caches.match("/offline.html"))),
    );
    return;
  }
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(req, copy));
      return res;
    })));
  }
});

// Web push (alerts job: backend/features/alerts.py sends {"title", "body"}; the body lists schemes + official links).
self.addEventListener("push", (e) => {
  let data = { title: "Haqdar AI", body: "" };
  try { data = { ...data, ...(e.data ? e.data.json() : {}) }; } catch { data.body = e.data ? e.data.text() : ""; }
  const link = (data.body.match(/https:\/\/[^\s]+/) || [])[0];
  e.waitUntil(self.registration.showNotification(data.title, {
    body: data.body.slice(0, 300), icon: "/icons/icon-192.png", badge: "/icons/icon-192.png",
    data: { url: link || "/" }, tag: "haqdar-alert",
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
    for (const w of wins) if (w.url === url && "focus" in w) return w.focus();
    return self.clients.openWindow(url);
  }));
});
