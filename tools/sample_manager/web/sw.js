// Keeps the page's own files in the browser, all of one version, so that it also starts without internet. And adds the two headers that shared memory needs, for web hosts that cannot send them.
const VERSION = "tempest-dev", FILES = [];                 // both filled in by build_web.py
addEventListener("install", e => e.waitUntil(caches.open(VERSION).then(c => c.addAll(FILES.map(f => new Request(f, { cache: "reload" })))).then(() => registration.active || skipWaiting())));      // a newer version waits until the page asks for it at its next start
addEventListener("message", e => { if (e.data === "go") skipWaiting(); });
addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n.startsWith("tempest-") && n !== VERSION).map(n => caches.delete(n)))).then(() => clients.claim())));
addEventListener("fetch", e => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin || e.request.cache === "only-if-cached" && e.request.mode !== "same-origin") return;
  e.respondWith(caches.open(VERSION).then(c => c.match(e.request, { ignoreSearch: true })).then(r => r || fetch(e.request)).then(r => { if (!r.status || r.type === "opaqueredirect") return r; const h = new Headers(r.headers); h.set("Cross-Origin-Opener-Policy", "same-origin"); h.set("Cross-Origin-Embedder-Policy", "require-corp"); h.set("Cross-Origin-Resource-Policy", "same-origin"); return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h }); }));
});
