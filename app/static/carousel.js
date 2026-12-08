// Carrossel de destaques: avança sozinho a cada 4 s, volta ao início no fim.
// Pára quando o rato está por cima, quando lhe tocas ou quando a página não está visível.
(function () {
  document.querySelectorAll('.hl').forEach(box => {
    const track = box.querySelector('.hl-track');
    const slides = [...track.children];
    const dots = [...box.querySelectorAll('.hl-dots i')];
    if (!slides.length) return;
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let paused = false, timer = null, resume = null;

    const step = () => slides[0].getBoundingClientRect().width + parseFloat(getComputedStyle(track).columnGap || 0);
    const index = () => Math.round(track.scrollLeft / step());
    const atEnd = () => track.scrollLeft + track.clientWidth >= track.scrollWidth - 4;

    function go(dir) {
      const next = dir > 0 && atEnd() ? 0 : Math.max(0, index() + dir);
      track.scrollTo({ left: next * step(), behavior: still ? 'auto' : 'smooth' });
    }
    function mark() {
      const i = Math.min(index(), dots.length - 1);
      dots.forEach((d, j) => d.classList.toggle('on', j === i));
    }
    function start() {
      clearInterval(timer);
      if (!still) timer = setInterval(() => { if (!paused && !document.hidden) go(1); }, 4000);
    }
    // depois de o utilizador mexer, espera 8 s antes de voltar a andar
    function hold() { paused = true; clearTimeout(resume); resume = setTimeout(() => { paused = false; }, 8000); }

    box.querySelectorAll('.hl-btn').forEach(b => b.addEventListener('click', () => { hold(); go(+b.dataset.dir); }));
    track.addEventListener('pointerdown', hold, { passive: true });
    track.addEventListener('touchstart', hold, { passive: true });
    track.addEventListener('wheel', hold, { passive: true });
    track.addEventListener('focusin', () => { paused = true; });
    track.addEventListener('focusout', () => { paused = false; });
    box.addEventListener('mouseenter', () => { paused = true; });
    box.addEventListener('mouseleave', () => { paused = false; });
    track.addEventListener('keydown', e => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); hold(); go(e.key === 'ArrowRight' ? 1 : -1); }
    });
    let t;
    track.addEventListener('scroll', () => { clearTimeout(t); t = setTimeout(mark, 60); }, { passive: true });
    mark();
    start();
  });
})();
