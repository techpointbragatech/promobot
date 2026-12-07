// Dados e cartões no browser: pesquisa, filtros, favoritos e carrinho funcionam sem servidor
// (o site pode ser só ficheiros, publicados no GitHub Pages).
(function () {
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const euro = v => v == null ? '—' : v.toFixed(2).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ' €';
  const norm = s => (s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();

  let cache = null;
  const PB = {
    esc, euro, norm,
    // carrega /dados/produtos.json uma vez por página
    load() {
      if (!cache) {
        cache = fetch('/dados/produtos.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
          .then(d => { d.byId = {}; d.produtos.forEach(p => { d.byId[p.id] = p; }); PB.data = d; return d; })
          .catch(e => { cache = null; throw e; });
      }
      return cache;
    },
    label: s => (PB.data && PB.data.lojas[s]) || s,
    // mesmo HTML que _card.html
    card(p) {
      const lbl = esc(PB.label(p.s));
      const heart = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.2 4.3 2.5h2c.7-1.3 2.2-2.5 4.3-2.5 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z"/></svg>';
      const old = p.op ? `<s>${euro(p.op)}</s>` : (p.m ? `<s title="média 30 dias">${euro(p.m)}</s>` : '');
      const tag = p.sus ? '<div class="tag warn">⚠️ Desconto duvidoso</div>'
        : p.low ? '<div class="tag good">⭐ Mais baixo de sempre</div>'
        : p.avg ? '<div class="tag good">📉 Abaixo da média</div>' : '';
      return `<article class="card${p.sus ? ' sus' : ''}" data-id="${p.id}" data-store="${esc(p.s)}" data-price="${p.p}" data-deal="${p.d ? 1 : 0}">
  <a href="/produto/${p.id}" class="card-link" aria-label="${esc(p.n)}"></a>
  <div class="thumb">
    ${p.img ? `<img src="${esc(p.img)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : ''}
    ${p.d && p.pct ? `<span class="pct">-${p.pct}%</span>` : ''}
    <span class="store store-${esc(p.s)}">${lbl}</span>
    <button type="button" class="fav" data-fav-id="${p.id}" data-price="${p.p}" aria-pressed="false" aria-label="Guardar nos favoritos">${heart}</button>
  </div>
  <div class="body">
    ${p.b ? `<div class="brand">${esc(p.b)}</div>` : ''}
    <h3>${esc(p.n)}</h3>
    <div class="prices"><span class="now">${euro(p.p)}</span>${old}</div>
    ${p.u ? `<div class="unit">${esc(p.u)}</div>` : ''}
    ${p.note && p.d ? `<div class="note">${esc(p.note)}</div>` : ''}
    <div class="fav-note" hidden></div>
    <button type="button" class="cart-add" data-cart-id="${p.id}" data-store="${esc(p.s)}" data-store-label="${lbl}"
            data-name="${esc(p.n)}" data-price="${p.p}" data-label="Adicionar"><span aria-hidden="true">🛒</span> <span class="lbl">Adicionar</span></button>
    ${tag}
  </div>
</article>`;
    },
    // põe cartões num contentor e liga favoritos/carrinho
    render(el, list) {
      el.innerHTML = list.map(PB.card).join('');
      if (window.Fav) Fav.refresh(el);
      if (window.Cart) Cart.refresh();
    },
    // pesquisa sem acentos: todas as palavras têm de aparecer
    match(p, q) {
      const words = norm(q).split(/\s+/).filter(Boolean);
      return words.every(w => p.t.includes(w));
    },
  };
  window.PB = PB;

  // «há 5 min» sempre certo, mesmo numa página guardada há horas
  function ago(ts) {
    const s = Math.max(0, (Date.now() - new Date(ts).getTime()) / 1000);
    if (s < 90) return 'agora mesmo';
    if (s < 3600) return `há ${Math.floor(s / 60)} min`;
    if (s < 86400) return `há ${Math.floor(s / 3600)} h`;
    return `há ${Math.floor(s / 86400)} dias`;
  }
  function tick() { document.querySelectorAll('time[data-ago]').forEach(t => { t.textContent = ago(t.getAttribute('datetime')); }); }
  document.addEventListener('DOMContentLoaded', tick);
  setInterval(tick, 60000);
})();
