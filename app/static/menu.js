// Menu lateral com todas as categorias (supermercado e tecnologia), lojas e páginas.
(function () {
  const btn = document.getElementById('menu-btn'), menu = document.getElementById('side-menu');
  const bg = document.getElementById('menu-bg'), x = document.getElementById('menu-x');
  if (!btn || !menu) return;
  function open() {
    menu.hidden = bg.hidden = false;
    requestAnimationFrame(() => { menu.classList.add('open'); bg.classList.add('open'); });
    btn.setAttribute('aria-expanded', 'true');
    document.body.style.overflow = 'hidden';
    (menu.querySelector('a.on') || x).focus();
  }
  function close() {
    menu.classList.remove('open'); bg.classList.remove('open');
    btn.setAttribute('aria-expanded', 'false');
    document.body.style.overflow = '';
    setTimeout(() => { menu.hidden = bg.hidden = true; }, 220);
    btn.focus({ preventScroll: true });
  }
  // marca onde estás
  const here = location.pathname.replace(/\/$/, '') + location.search;
  menu.querySelectorAll('a.dm').forEach(a => {
    const h = a.getAttribute('href').replace(/\/(?=\?|$)/, '');
    if (h === here || (h || '/') === (here || '/')) a.classList.add('on');
  });
  btn.addEventListener('click', open);
  document.querySelectorAll('[data-open-menu]').forEach(b => b.addEventListener('click', open));
  x.addEventListener('click', close);
  bg.addEventListener('click', close);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !menu.hidden) close(); });
  // na mesma página (ex.: /?cat=x estando em /), o link muda só o endereço: recarrega para aplicar o filtro
  menu.addEventListener('click', e => { if (e.target.closest('a')) document.body.style.overflow = ''; });
})();
