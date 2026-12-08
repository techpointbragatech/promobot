// Filtros das promoções (categoria, texto, ordem, esconder duvidosos), feitos no browser.
// Sem filtros mostra-se a vista normal (#default-view); com filtros, a lista vem de /dados/produtos.json.
(function () {
  const box = document.getElementById('deal-filters');
  if (!box) return;
  const loja = box.dataset.loja;
  const tech = box.dataset.sec === 'tech';  // secção Tecnologia e Casa (produtos com x=1)
  const fixedCat = box.dataset.cat || '';  // página de uma categoria: mostra sempre a lista completa dela
  const def = document.getElementById('default-view');
  const out = document.getElementById('filter-view');
  const grid = document.getElementById('filter-grid');
  const count = document.getElementById('filter-count');
  const more = document.getElementById('filter-more');
  const q = document.getElementById('f-q'), sort = document.getElementById('f-sort'), reais = document.getElementById('f-reais');
  const STEP = 96;
  let cat = '', shown = STEP, last = [];

  // estado a partir do endereço (?cat=frescos&q=leite...) para os links poderem ser partilhados
  const params = new URLSearchParams(location.search);
  cat = fixedCat || params.get('cat') || '';
  q.value = params.get('q') || '';
  if (params.get('ordenar')) sort.value = params.get('ordenar');
  reais.checked = params.get('reais') === '1';

  function active() { return fixedCat || cat || q.value.trim() || sort.value !== 'desconto' || reais.checked; }

  function syncUrl() {
    const p = new URLSearchParams();
    if (cat && !fixedCat) p.set('cat', cat);
    if (q.value.trim()) p.set('q', q.value.trim());
    if (sort.value !== 'desconto') p.set('ordenar', sort.value);
    if (reais.checked) p.set('reais', '1');
    const s = p.toString();
    history.replaceState(null, '', location.pathname + (s ? '?' + s : ''));
  }

  function draw() {
    grid.innerHTML = '';
    PB.render(grid, last.slice(0, shown));
    more.hidden = last.length <= shown;
  }

  async function apply() {
    box.querySelectorAll('.chip').forEach(c => c.classList.toggle('on', c.dataset.cat === cat));
    syncUrl();
    if (!active()) { def.hidden = false; out.hidden = true; return; }
    def.hidden = true; out.hidden = false;
    count.textContent = 'A carregar…';
    let d;
    try { d = await PB.load(); } catch (e) { count.textContent = 'Sem ligação. Tenta outra vez daqui a pouco.'; return; }
    let list = d.produtos.filter(p => p.d && !p.x === !tech && (!loja || p.s === loja) && (!cat || p.g === cat)
      && (!reais.checked || !p.sus) && (!q.value.trim() || PB.match(p, q.value)));
    if (sort.value === 'preco') list.sort((a, b) => a.p - b.p);
    else if (sort.value === 'recentes') list.sort((a, b) => (b.since || '').localeCompare(a.since || '') || b.pct - a.pct);
    else list.sort((a, b) => b.pct - a.pct);
    last = list; shown = STEP;
    const where = loja ? ' no ' + PB.label(loja) : '';
    count.textContent = `${list.length} promoç${list.length === 1 ? 'ão' : 'ões'}${where}`;
    draw();
  }

  box.addEventListener('click', e => {
    const c = e.target.closest('.chip');
    if (c) { cat = c.dataset.cat; apply(); }
  });
  let t;
  q.addEventListener('input', () => { clearTimeout(t); t = setTimeout(apply, 200); });
  sort.addEventListener('change', apply);
  reais.addEventListener('change', apply);
  more.addEventListener('click', () => { shown += STEP; draw(); });
  if (active()) apply();
})();
