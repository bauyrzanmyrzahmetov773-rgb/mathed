(() => {
  'use strict';
  const root = document.documentElement;
  const nav = document.getElementById('main-section-nav');
  if (!nav) return;
  const narrow = matchMedia('(max-width:760px)');
  function paint() {
    root.dataset.navLayout = narrow.matches ? 'mobile' : 'desktop';
    delete root.dataset.sidebarOpen;
    nav.inert = false;
    nav.setAttribute('aria-hidden', 'false');
  }
  narrow.addEventListener('change', paint);
  paint();
})();
