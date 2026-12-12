(() => {
  const menus = Array.from(document.querySelectorAll('[data-compact-menu]'));
  function close(menu, restoreFocus = false) {
    menu.open = false;
    if (restoreFocus) menu.querySelector('summary').focus();
  }
  menus.forEach(menu => menu.addEventListener('toggle', () => {
    if (menu.open) menus.forEach(other => { if (other !== menu) close(other); });
  }));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') menus.filter(menu => menu.open).forEach(menu => close(menu, true));
  });
  document.addEventListener('click', event => {
    menus.filter(menu => menu.open && !menu.contains(event.target)).forEach(menu => close(menu));
    const help = event.target.closest('a[href="#contact-tools"]');
    const menu = document.querySelector('details#contact-tools');
    if (help && menu) {
      event.preventDefault(); menu.open = true;
      menu.querySelector('summary').focus();
    }
  });
  matchMedia('(max-width:760px)').addEventListener('change', () => menus.forEach(menu => close(menu)));
})();
