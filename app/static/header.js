// Telemóvel: ao descer a página o cabeçalho encolhe e fica só a pesquisa e o menu; ao subir volta inteiro.
// Desliza com transform (o cabeçalho é «sticky»), por isso a página não salta.
(function () {
  const top = document.querySelector('header.top');
  const search = top && top.querySelector('.search');
  if (!top || !search) return;
  const mobile = window.matchMedia('(max-width:720px)');
  let lastY = window.scrollY, hidden = false, ticking = false;

  function shift() { return Math.max(0, search.offsetTop - 10); }
  function set(h) {
    hidden = h;
    top.classList.toggle('compact', h);
    top.style.transform = h ? `translateY(-${shift()}px)` : '';
  }
  function onScroll() {
    ticking = false;
    const y = window.scrollY;
    if (!mobile.matches || y < top.offsetHeight) { if (hidden) set(false); lastY = y; return; }
    if (y > lastY + 8 && !hidden && document.activeElement !== search.querySelector('input')) set(true);
    else if (y < lastY - 8 && hidden) set(false);
    if (Math.abs(y - lastY) > 8) lastY = y;
  }
  window.addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  search.addEventListener('focusin', () => set(false));
  mobile.addEventListener('change', () => set(false));
})();

// faixa de categorias: a categoria aberta fica à vista
(function () {
  const on = document.querySelector('.cat-bar .cb.on'), bar = on && on.parentElement;
  if (bar) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
})();
