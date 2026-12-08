// Contador de visitas no cabeçalho (abacus.jasoncameron.dev: grátis, sem cookies).
// Conta 1 visita por sessão. Não conta aparelhos marcados em Ajustes / ?naocontar, nem testes fora do site.
(function () {
  const API = 'https://abacus.jasoncameron.dev';
  const KEY = 'promobot-store/visitas';
  function show(n) {
    const el = document.getElementById('visit-count');
    if (!el || typeof n !== 'number') return;
    el.querySelector('b').textContent = n.toLocaleString('pt-PT');
    el.hidden = false;
  }
  function run() {
    let mode = 'hit';
    try {
      if (/[?&]naocontar\b/.test(location.search)) localStorage.setItem('pb-nao-contar', '1');
      if (localStorage.getItem('pb-nao-contar') || sessionStorage.getItem('pb-contado')) mode = 'get';
      if (location.hostname !== 'promobot.store') mode = 'get';
    } catch (e) { mode = 'get'; }
    fetch(`${API}/${mode}/${KEY}`, { cache: 'no-store' })
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d) return;
        if (mode === 'hit') try { sessionStorage.setItem('pb-contado', '1'); } catch (e) {}
        show(d.value);
      })
      .catch(() => {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
})();
