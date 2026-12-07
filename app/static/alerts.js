// Avisos dos favoritos: quando um favorito entra em promoção, aparece um aviso no topo do site
// e, se a pessoa deixou, uma notificação do telemóvel. Sem contas nem servidor: tudo no aparelho.
(function () {
  const K_CHECK = 'promobot:avisos-visto', K_SENT = 'promobot:avisos-enviados';
  const EVERY = 3 * 3600 * 1000; // vê no máximo de 3 em 3 horas (o robô atualiza de 6 em 6)
  const get = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const set = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* modo privado */ } };

  // o service worker não lê o localStorage: deixa-lhe os favoritos numa cache, para os avisos em segundo plano
  function shareWithWorker() {
    if (!('caches' in window) || !window.Fav) return;
    caches.open('promobot-prefs').then(c => c.put('/__favoritos', new Response(JSON.stringify(Fav.ids()))))
      .catch(() => {});
  }

  function banner(deals) {
    if (!deals.length || document.getElementById('fav-alert') || document.body.dataset.page === 'favoritos') return;
    const el = document.createElement('a');
    el.id = 'fav-alert';
    el.className = 'fav-alert';
    el.href = '/favoritos';
    el.innerHTML = deals.length === 1
      ? `🔔 <b>${PB.esc(deals[0].n)}</b> (um favorito teu) está em promoção: <b>${PB.euro(deals[0].p)}</b> →`
      : `🔔 <b>${deals.length} favoritos teus</b> estão em promoção agora →`;
    const main = document.querySelector('main');
    if (main) main.prepend(el);
  }

  async function notify(deals) {
    if (!('Notification' in window) || Notification.permission !== 'granted' || !deals.length) return;
    let sent = {};
    try { sent = JSON.parse(get(K_SENT)) || {}; } catch (e) { /* nada */ }
    const fresh = deals.filter(p => sent[p.id] !== p.p);
    if (!fresh.length) return;
    const reg = await navigator.serviceWorker.ready.catch(() => null);
    const title = fresh.length === 1 ? `Promoção: ${fresh[0].n}` : `${fresh.length} favoritos em promoção`;
    const body = fresh.slice(0, 3).map(p => `${p.n}: ${PB.euro(p.p)}${p.pct ? ` (-${p.pct}%)` : ''}`).join('\n');
    const opts = { body, icon: '/static/icon-192.png', badge: '/static/icon-192.png', tag: 'favoritos', data: { url: '/favoritos' } };
    if (reg) reg.showNotification(title, opts); else new Notification(title, opts);
    fresh.forEach(p => { sent[p.id] = p.p; });
    set(K_SENT, JSON.stringify(sent));
  }

  async function check(force) {
    if (!window.Fav || !window.PB) return;
    const ids = Fav.ids();
    shareWithWorker();
    if (!ids.length) return;
    const last = parseInt(get(K_CHECK) || '0', 10);
    if (!force && Date.now() - last < EVERY) return;
    let d;
    try { d = await PB.load(); } catch (e) { return; }
    set(K_CHECK, String(Date.now()));
    const deals = ids.map(id => d.byId[id]).filter(p => p && p.d && !p.sus);
    banner(deals);
    notify(deals);
  }

  window.Alerts = {
    check,
    supported: () => 'Notification' in window && 'serviceWorker' in navigator,
    on: () => 'Notification' in window && Notification.permission === 'granted',
    async enable() {
      if (!('Notification' in window)) return 'sem-suporte';
      const r = await Notification.requestPermission();
      if (r !== 'granted') return r;
      try { // Chrome/Android com a app instalada: verifica em segundo plano, mesmo com a app fechada
        const reg = await navigator.serviceWorker.ready;
        if ('periodicSync' in reg) await reg.periodicSync.register('favoritos', { minInterval: 6 * 3600 * 1000 });
      } catch (e) { /* sem permissão para segundo plano: avisa quando a app abrir */ }
      set(K_CHECK, '0');
      check(true);
      return 'granted';
    },
  };

  document.addEventListener('DOMContentLoaded', () => setTimeout(() => check(false), 1500));
  window.addEventListener('storage', e => { if (e.key === 'promobot:favoritos') shareWithWorker(); });
})();
