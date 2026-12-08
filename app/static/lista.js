// Lista de compras inteligente: escreves o que precisas e vês em que supermercado fica mais barato.
// Tudo no browser, a partir de /dados/produtos.json. A lista fica guardada no aparelho.
(function () {
  const K = 'promobot:lista';
  const box = document.getElementById('lista-txt');
  const out = document.getElementById('lista-out');
  const go = document.getElementById('lista-go');
  if (!box || !out) return;
  try { box.value = localStorage.getItem(K) || box.value; } catch (e) { /* modo privado */ }

  const { esc, euro, norm } = PB;
  const unitLbl = { kg: 'kg', L: 'L', un: 'un' };

  function items() {
    return box.value.split(/[\n,;]+/).map(s => s.trim()).filter(Boolean).slice(0, 60);
  }

  // quão bem o nome corresponde ao que se escreveu: 0 = começa pela palavra (ex.: «Leite ...»), 1 = nas
  // primeiras palavras do nome, 2 = noutro sítio («Bolacha com leite»)
  function rank(p, words) {
    const n = norm(p.n);
    if (n.startsWith(words[0])) return 0;
    if (n.split(/\s+/).slice(0, 3).some(w => w.startsWith(words[0]))) return 1;
    return 2;
  }

  // o melhor produto de cada loja para uma linha da lista
  function bestPerStore(d, q, stores) {
    // «bananas» também encontra «banana» (plural -> singular)
    const words = norm(q).split(/\s+/).filter(Boolean).map(w => (w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w));
    const cands = d.produtos.filter(p => !p.x && stores.includes(p.s) && words.every(w => p.t.includes(w)));
    if (!cands.length) return {};
    const best = Math.min(...cands.map(p => rank(p, words)));
    const good = cands.filter(p => rank(p, words) === best);
    // compara pelo preço por kg/L/un quando a maioria tem a mesma unidade; senão, pelo preço
    const units = {};
    good.forEach(p => { if (p.uu) units[p.uu] = (units[p.uu] || 0) + 1; });
    const unit = Object.keys(units).sort((a, b) => units[b] - units[a])[0];
    const byUnit = unit && units[unit] >= good.length / 2;
    const val = p => (byUnit ? (p.uu === unit ? p.uv : Infinity) : p.p);
    const res = {};
    good.forEach(p => { if (!res[p.s] || val(p) < val(res[p.s]) || (val(p) === val(res[p.s]) && p.p < res[p.s].p)) res[p.s] = p; });
    Object.keys(res).forEach(s => { if (val(res[s]) === Infinity) delete res[s]; });
    return res;
  }

  async function run() {
    const list = items();
    try { localStorage.setItem(K, box.value); } catch (e) { /* modo privado */ }
    if (!list.length) { out.innerHTML = '<p class="muted">Escreve pelo menos um produto, um por linha.</p>'; return; }
    out.innerHTML = '<p class="muted">A comparar preços…</p>';
    let d;
    try { d = await PB.load(); } catch (e) { out.innerHTML = '<p class="muted">Sem ligação. Tenta outra vez daqui a pouco.</p>'; return; }
    const stores = Object.keys(d.lojas).filter(s => !window.Prefs || Prefs.allows(s));
    const rows = list.map(q => ({ q, by: bestPerStore(d, q, stores) }));

    // total por loja (só conta o que a loja tem)
    const tot = stores.map(s => {
      const found = rows.filter(r => r.by[s]);
      return { s, n: found.length, sum: found.reduce((a, r) => a + r.by[s].p, 0) };
    }).filter(t => t.n).sort((a, b) => b.n - a.n || a.sum - b.sum);

    // comprar cada coisa onde está mais barata
    let mix = 0, mixN = 0;
    rows.forEach(r => {
      const ps = Object.values(r.by);
      if (!ps.length) return;
      r.cheap = ps.reduce((a, b) => (a.p <= b.p ? a : b));
      mix += r.cheap.p; mixN++;
    });

    if (!tot.length) { out.innerHTML = '<p class="muted">Não encontrei nenhum destes produtos. Experimenta palavras mais simples (ex.: «leite», «arroz»).</p>'; return; }
    const win = tot[0];
    let html = `<div class="box good lista-win">🏆 <b>Melhor loja para esta lista: ${esc(PB.label(win.s))}</b> — ${euro(win.sum)}
      <span class="small">(${win.n} de ${rows.length} produtos encontrados)</span></div>`;
    if (mixN > 1 && mix < win.sum - 0.5) {
      html += `<p class="small muted">Se comprares cada coisa na loja onde está mais barata, pagas <b>${euro(mix)}</b> (poupas ${euro(win.sum - mix)}, mas vais a mais do que uma loja).</p>`;
    }
    html += '<div class="lista-totais">' + tot.map((t, i) => `<div class="lt${i === 0 ? ' win' : ''}">
      <span class="store store-${esc(t.s)}">${esc(PB.label(t.s))}</span><b>${euro(t.sum)}</b>
      <small>${t.n}/${rows.length} produtos</small></div>`).join('') + '</div>';

    html += '<div class="lista-items">' + rows.map(r => {
      const ps = tot.map(t => r.by[t.s]).filter(Boolean).sort((a, b) => a.p - b.p);
      if (!ps.length) return `<div class="li"><h3>${esc(r.q)}</h3><p class="muted small">Não encontrado. Tenta outra palavra.</p></div>`;
      return `<div class="li"><h3>${esc(r.q)}</h3>` + ps.map(p => `<a class="li-row${p === r.cheap ? ' best' : ''}" href="/produto/${p.id}">
        <span class="store store-${esc(p.s)}">${esc(PB.label(p.s))}</span>
        <span class="li-name">${esc(p.n)}${p.d ? ` <span class="tag good">-${p.pct}%</span>` : ''}</span>
        <span class="li-price"><b>${euro(p.p)}</b>${p.uv ? `<small>${euro(p.uv)}/${unitLbl[p.uu] || p.uu}</small>` : ''}</span></a>`).join('') + '</div>';
    }).join('') + '</div>';
    html += '<p class="muted small">O robô escolhe, em cada loja, o produto mais barato (por kg ou litro, quando dá) que corresponde ao que escreveste. Para ser mais exato, escreve por exemplo «leite meio gordo» ou «arroz agulha».</p>';
    out.innerHTML = html;
  }

  go.addEventListener('click', run);
  box.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) run(); });
  if (items().length && box.value) run();
})();
