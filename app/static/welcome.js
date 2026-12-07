// Boas-vindas a quem chega do Instagram: aponta para o Top 20 (uma vez por sessão).
(function () {
  const fromIG = /instagram/i.test(navigator.userAgent) || /instagram\.com/i.test(document.referrer) ||
    /[?&](utm_source=instagram|ref=ig)\b/i.test(location.search);
  if (!fromIG || location.pathname.startsWith('/melhores')) return;
  try { if (sessionStorage.getItem('pb-welcome')) return; sessionStorage.setItem('pb-welcome', '1'); } catch (e) {}
  document.addEventListener('DOMContentLoaded', () => {
    const main = document.querySelector('main');
    if (!main) return;
    const el = document.createElement('div');
    el.className = 'welcome-ig';
    el.innerHTML = '<a href="/melhores"><span aria-hidden="true">👋</span><span><b>Vieste do Instagram?</b> Começa pelo ⭐ Top 20 de hoje</span><span class="wi-go" aria-hidden="true">→</span></a>' +
      '<button type="button" aria-label="Fechar">✕</button>';
    el.querySelector('button').addEventListener('click', () => el.remove());
    main.prepend(el);
  });
})();
