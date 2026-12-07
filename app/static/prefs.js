// Preferências guardadas no aparelho: letra grande e «as minhas lojas» (esconde as outras).
// Carregado no <head> para a letra grande não piscar ao abrir a página.
(function () {
  const K_BIG = 'promobot:letra', K_STORES = 'promobot:lojas';
  const get = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const set = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { /* modo privado */ } };

  const Prefs = {
    big: () => get(K_BIG) === '1',
    setBig(on) { set(K_BIG, on ? '1' : null); apply(); },
    // lojas escolhidas; lista vazia = todas
    stores() { try { return JSON.parse(get(K_STORES)) || []; } catch (e) { return []; } },
    setStores(list) { set(K_STORES, list && list.length ? JSON.stringify(list) : null); apply(); },
    allows(store) { const s = Prefs.stores(); return !s.length || s.includes(store); },
  };
  window.Prefs = Prefs;

  let style;
  function apply() {
    document.documentElement.classList.toggle('big', Prefs.big());
    const chosen = Prefs.stores();
    if (!style) { style = document.createElement('style'); style.id = 'prefs-style'; document.head.appendChild(style); }
    if (!chosen.length) { style.textContent = ''; return; }
    // nos favoritos, no carrinho e na página de um produto mostra-se tudo
    const scope = 'body:not([data-page=favoritos]):not([data-page=carrinho]):not([data-page=produto])';
    const all = ['continente', 'pingodoce', 'auchan', 'lidl', 'aldi'];
    style.textContent = all.filter(s => !chosen.includes(s))
      .map(s => `${scope} .card[data-store="${s}"],${scope} .store-section[data-store="${s}"],${scope} .stab-${s}{display:none!important}`)
      .join('\n');
  }
  apply();

  // sem zoom: o iPhone ignora «user-scalable=no», por isso bloqueia-se o gesto de dois dedos e o toque duplo
  // (quem precisa de letra maior tem a opção nos Ajustes)
  ['gesturestart', 'gesturechange', 'gestureend'].forEach(ev => document.addEventListener(ev, e => e.preventDefault(), { passive: false }));
  document.addEventListener('touchmove', e => { if (e.touches.length > 1 || (e.scale && e.scale !== 1)) e.preventDefault(); }, { passive: false });
  let lastTouch = 0;
  document.addEventListener('touchend', e => {
    const now = Date.now();
    if (now - lastTouch < 300 && !e.target.closest('input, textarea, select')) e.preventDefault();
    lastTouch = now;
  }, { passive: false });
  window.addEventListener('storage', e => { if (e.key === K_BIG || e.key === K_STORES) apply(); });
})();
