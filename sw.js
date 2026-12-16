/* たくさん！シマエナガ Service Worker
   バージョン付きキャッシュ：オンライン時はネットワーク優先で新しい版を取りに行き、
   取れたものをキャッシュへ更新する。オフライン時はキャッシュから返す。
   新しいSWが来たら即時有効化し、古いキャッシュは activate で削除する。
   このファイルはホスティング先のルート直下に置くこと（スコープがサイト全体になる）。 */
var CACHE_NAME = "shimaenaga-pwa-v20261216d";
self.addEventListener("install", function (e) { self.skipWaiting(); });
self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) { if (k !== CACHE_NAME) return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});
self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  e.respondWith(
    fetch(req).then(function (res) {
      if (res && res.ok) {
        var copy = res.clone();
        caches.open(CACHE_NAME).then(function (c) { c.put(req, copy); });
      }
      return res;
    }).catch(function () {
      return caches.match(req);
    })
  );
});
