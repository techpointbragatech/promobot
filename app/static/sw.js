// Service worker mínimo: permite instalar a app no telemóvel e mostra a última versão vista se estiver offline.
const CACHE = 'promobot-v17';
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/static/style.css?v=18', '/static/icon.svg'])));
  self.skipWaiting();
});
// ao ativar uma versão nova, apaga as cópias das versões antigas (senão, sem rede, podia aparecer a app antiga)
self.addEventListener('activate', e => e.waitUntil(
  caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  e.respondWith(
    fetch(e.request)
      .then(r => {
        if (r.ok && new URL(e.request.url).origin === location.origin) {
          const copy = r.clone();
          caches.open(CACHE).then(c => c.put(e.request, copy));
        }
        return r;
      })
      .catch(() => caches.open(CACHE).then(c => c.match(e.request)))
  );
});
