// Instalação da app (PWA): botão no topo, janela ao abrir o site e página /instalar.
(function () {
  const DISMISS_KEY = 'promobot:popup-instalar';
  const DISMISS_DAYS = 3;
  const ua = navigator.userAgent;
  const isAndroid = /Android/.test(ua);
  const isIOS = !isAndroid && (/iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1));
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;

  let deferred = null;  // pedido de instalação nativo (Chrome/Edge/Android)
  const listeners = [];

  const Install = {
    isIOS, isAndroid, standalone,
    canPrompt: () => !!deferred,
    onChange: fn => listeners.push(fn),
    async prompt() {
      if (!deferred) return false;
      const ev = deferred;
      deferred = null;
      ev.prompt();
      const choice = await ev.userChoice;
      notify();
      return choice.outcome === 'accepted';
    },
  };
  window.PromoInstall = Install;

  function notify() { listeners.forEach(fn => { try { fn(); } catch (e) {} }); }

  window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); deferred = e; notify(); });
  window.addEventListener('appinstalled', () => { deferred = null; closeModal(); hideCta(); notify(); });

  function hideCta() { document.querySelectorAll('.install-cta').forEach(el => { el.hidden = true; }); }

  // ---------- janela (pop-up) ----------
  let modal;
  function openModal() {
    modal = document.getElementById('install-modal');
    if (!modal) return;
    pickVariant();
    modal.hidden = false;
    document.body.classList.add('modal-open');
    setTimeout(() => (modal.querySelector('#im-install:not([hidden])') || modal.querySelector('.im-close')).focus(), 50);
  }
  function closeModal(remember) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.classList.remove('modal-open');
    if (remember) { try { localStorage.setItem(DISMISS_KEY, String(Date.now())); } catch (e) {} }
  }
  function pickVariant() {
    if (!modal) return;
    const native = !!deferred;
    modal.querySelector('#im-native').hidden = !native;
    modal.querySelector('#im-ios').hidden = native || !isIOS;
    modal.querySelector('#im-other').hidden = native || isIOS;
  }
  Install.onChange(pickVariant);
  Install.open = openModal;

  function recentlyDismissed() {
    try {
      const t = parseInt(localStorage.getItem(DISMISS_KEY) || '0', 10);
      return Date.now() - t < DISMISS_DAYS * 864e5;
    } catch (e) { return false; }
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (standalone()) { hideCta(); return; }

    // botão destacado no topo
    document.querySelectorAll('.install-cta').forEach(a => a.addEventListener('click', async e => {
      if (deferred) { e.preventDefault(); await Install.prompt(); }
      else if (document.body.dataset.page !== 'instalar') { e.preventDefault(); openModal(); }
    }));

    modal = document.getElementById('install-modal');
    if (modal) {
      modal.addEventListener('click', e => { if (e.target === modal || e.target.closest('.im-close, .im-later')) closeModal(true); });
      document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(true); });
      modal.querySelector('#im-install').addEventListener('click', async () => {
        const ok = await Install.prompt();
        closeModal(!ok);
      });
    }

    // abre sozinha ao entrar no site (exceto na própria página de instalação)
    // conta visitas (uma por sessão do browser); na primeira visita não interrompe quem acabou de chegar
    let visits = 1;
    try {
      visits = parseInt(localStorage.getItem('pb-visits') || '0', 10);
      if (!sessionStorage.getItem('pb-visit')) { visits += 1; localStorage.setItem('pb-visits', String(visits)); sessionStorage.setItem('pb-visit', '1'); }
    } catch (e) {}
    if (document.body.dataset.page !== 'instalar' && visits >= 2 && !recentlyDismissed()) setTimeout(openModal, 1200);
  });
})();
