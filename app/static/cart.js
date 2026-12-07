// Carrinho guardado no próprio aparelho (localStorage), como os favoritos.
// Avisa quando se juntam produtos de supermercados diferentes.
(function () {
  const KEY = 'promobot:carrinho';

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
  }
  function save(cart) {
    try { localStorage.setItem(KEY, JSON.stringify(cart)); } catch (e) { /* modo privado */ }
    refresh();
  }

  // { "<id>": { qty, store, storeLabel, name, price, at } }
  const Cart = {
    all: load,
    ids: () => Object.keys(load()),
    count: () => Object.values(load()).reduce((n, it) => n + (it.qty || 1), 0),
    stores: () => [...new Set(Object.values(load()).map(it => it.store))],
    has: id => String(id) in load(),
    add(item) {
      const cart = load();
      const id = String(item.id);
      const before = Cart.stores();
      if (cart[id]) cart[id].qty = (cart[id].qty || 1) + 1;
      else cart[id] = { qty: 1, store: item.store, storeLabel: item.storeLabel, name: item.name,
                        price: parseFloat(item.price) || null, at: Date.now() };
      save(cart);
      // aviso: este produto é de outro supermercado
      if (before.length && !before.includes(item.store)) {
        const others = [...new Set(Object.values(cart).filter(it => it.store !== item.store).map(it => it.storeLabel))];
        toast(`⚠️ Atenção: este produto é do <b>${esc(item.storeLabel)}</b>, mas o teu carrinho já tem produtos do <b>${esc(others.join(', '))}</b>. Vais ter de ir a ${others.length + 1} supermercados.`, 'warn', 6500);
      } else {
        toast(`🛒 Adicionado ao carrinho: <b>${esc(item.name)}</b> <a href="/carrinho">Ver carrinho</a>`, 'ok');
      }
    },
    setQty(id, qty) {
      const cart = load();
      id = String(id);
      if (!cart[id]) return;
      if (qty <= 0) delete cart[id];
      else cart[id].qty = Math.min(qty, 99);
      save(cart);
    },
    remove(id) { Cart.setQty(id, 0); },
    // na loja: marcar que o produto já está no carrinho «a sério»
    setGot(id, got) {
      const cart = load();
      id = String(id);
      if (!cart[id]) return;
      if (got) cart[id].got = Date.now(); else delete cart[id].got;
      save(cart);
    },
    toggleGot(id) { const it = load()[String(id)]; if (it) Cart.setGot(id, !it.got); return !(it && it.got); },
    resetGot() { const cart = load(); Object.values(cart).forEach(it => { delete it.got; }); save(cart); },
    removeGot() { const cart = load(); Object.keys(cart).forEach(id => { if (cart[id].got) delete cart[id]; }); save(cart); },
    clear() { save({}); },
  };
  window.Cart = Cart;

  function esc(s) {
    return String(s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  Cart.esc = esc;

  function toast(html, kind, ms) {
    let box = document.getElementById('toasts');
    if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
    const t = document.createElement('div');
    t.className = 'toast ' + (kind || '');
    t.innerHTML = html;
    box.appendChild(t);
    setTimeout(() => { t.classList.add('out'); setTimeout(() => t.remove(), 300); }, ms || 3500);
  }
  Cart.toast = toast;

  function refresh() {
    const n = Cart.count();
    const badge = document.getElementById('cart-count');
    if (badge) { badge.textContent = n; badge.hidden = n === 0; }
    const cart = load();
    document.querySelectorAll('[data-cart-id]').forEach(btn => {
      const it = cart[btn.dataset.cartId];
      btn.classList.toggle('in', !!it);
      const label = btn.querySelector('.lbl');
      if (label) label.textContent = it ? `No carrinho (${it.qty})` : (btn.dataset.label || 'Adicionar');
    });
  }
  Cart.refresh = refresh;

  document.addEventListener('click', e => {
    const btn = e.target.closest('[data-cart-id]');
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    Cart.add({ id: btn.dataset.cartId, store: btn.dataset.store, storeLabel: btn.dataset.storeLabel,
               name: btn.dataset.name, price: btn.dataset.price });
    btn.classList.add('pop');
    setTimeout(() => btn.classList.remove('pop'), 300);
  });
  window.addEventListener('storage', e => { if (e.key === KEY) refresh(); });
  document.addEventListener('DOMContentLoaded', refresh);
})();
