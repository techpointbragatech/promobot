// Service worker mínimo: permite instalar a app no telemóvel e mostra a última versão vista se estiver offline.
const CACHE = 'promobot-v37';
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/static/style.css?v=37', '/static/icon.svg'])));
  self.skipWaiting();
});
// ao ativar uma versão nova, apaga as cópias das versões antigas (senão, sem rede, podia aparecer a app antiga)
self.addEventListener('activate', e => e.waitUntil(
  caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== location.origin) return;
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

// Avisos em segundo plano (Chrome/Android com a app instalada): vê se algum favorito entrou em promoção.
self.addEventListener('periodicsync', e => {
  if (e.tag === 'favoritos') e.waitUntil(checkFavorites());
});
async function checkFavorites() {
  const prefs = await caches.open('promobot-prefs');
  const favRes = await prefs.match('/__favoritos');
  if (!favRes) return;
  const ids = await favRes.json();
  if (!ids.length) return;
  const data = await fetch('/dados/produtos.json').then(r => r.json());
  const byId = {};
  data.produtos.forEach(p => { byId[p.id] = p; });
  const sentRes = await prefs.match('/__avisados');
  const sent = sentRes ? await sentRes.json() : {};
  const fresh = ids.map(id => byId[id]).filter(p => p && p.d && !p.sus && sent[p.id] !== p.p);
  if (!fresh.length) return;
  const euro = v => v.toFixed(2).replace('.', ',') + ' €';
  await self.registration.showNotification(
    fresh.length === 1 ? `Promoção: ${fresh[0].n}` : `${fresh.length} favoritos em promoção`,
    { body: fresh.slice(0, 3).map(p => `${p.n}: ${euro(p.p)}${p.pct ? ` (-${p.pct}%)` : ''}`).join('\n'),
      icon: '/static/icon-192.png', badge: '/static/icon-192.png', tag: 'favoritos', data: { url: '/favoritos' } });
  fresh.forEach(p => { sent[p.id] = p.p; });
  await prefs.put('/__avisados', new Response(JSON.stringify(sent)));
}
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || '/';
  e.waitUntil(clients.matchAll({ type: 'window' }).then(list => {
    const w = list.find(c => 'focus' in c);
    return w ? w.navigate(url).then(c => c && c.focus()) : clients.openWindow(url);
  }));
});
