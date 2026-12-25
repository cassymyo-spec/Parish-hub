const VERSION = "v10";
const STATIC = "ph-static-" + VERSION;
const PAGES = "ph-pages-" + VERSION;
const SHELL = [{% for u in precache %}"{{ u }}", {% endfor %}"/offline/"];
const SKIP = ["/login/", "/logout/", "/password/", "/admin/"];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(STATIC).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return !k.endsWith(VERSION); }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("message", function (e) {
  if (e.data === "purge") e.waitUntil(caches.delete(PAGES));
});

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== location.origin) return;

  if (url.pathname.indexOf("/static/") === 0) {
    e.respondWith(
      caches.match(req).then(function (hit) {
        return hit || fetch(req).then(function (res) {
          var copy = res.clone();
          caches.open(STATIC).then(function (c) { c.put(req, copy); });
          return res;
        });
      })
    );
    return;
  }

  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).then(function (res) {
        var skip = SKIP.some(function (p) { return url.pathname.indexOf(p) === 0; });
        if (res.ok && !res.redirected && !skip) {
          var copy = res.clone();
          caches.open(PAGES).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) { return hit || caches.match("/offline/"); });
      })
    );
  }
});
