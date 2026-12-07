// Favoritos guardados no próprio aparelho (localStorage): sem contas, e não se perdem ao fechar a app.
(function () {
  const KEY = 'promobot:favoritos';

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
  }
  function save(favs) {
    try { localStorage.setItem(KEY, JSON.stringify(favs)); } catch (e) { /* modo privado */ }
  }

  // { "<id>": { price: preço quando foi guardado, at: data } }
  const Fav = {
    all: load,
    has: id => String(id) in load(),
    ids: () => Object.entries(load()).sort((a, b) => (b[1].at || 0) - (a[1].at || 0)).map(([id]) => id),
    toggle(id, price) {
      const favs = load();
      id = String(id);
      if (id in favs) delete favs[id];
      else favs[id] = { price: parseFloat(price) || null, at: Date.now() };
      save(favs);
      refresh();
      return id in favs;
    },
  };
  window.Fav = Fav;

  function refresh(root) {
    const favs = load();
    (root || document).querySelectorAll('[data-fav-id]').forEach(btn => {
      const on = btn.dataset.favId in favs;
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (btn.classList.contains('fav')) btn.setAttribute('aria-label', on ? 'Remover dos favoritos' : 'Guardar nos favoritos');
    });
    const n = Object.keys(favs).length;
    const badge = document.getElementById('fav-count');
    if (badge) { badge.textContent = n; badge.hidden = n === 0; }
  }
  Fav.refresh = refresh;

  document.addEventListener('click', e => {
    const btn = e.target.closest('[data-fav-id]');
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    const on = Fav.toggle(btn.dataset.favId, btn.dataset.price);
    btn.classList.add('pop');
    setTimeout(() => btn.classList.remove('pop'), 300);
    if (!on && document.body.dataset.page === 'favoritos') {
      const card = btn.closest('.card');
      if (card) card.remove();
      if (window.renderFavEmpty) window.renderFavEmpty();
    }
  });

  // Mantém vários separadores/abas sincronizados
  window.addEventListener('storage', e => { if (e.key === KEY) refresh(); });
  document.addEventListener('DOMContentLoaded', () => refresh());
})();
