'use strict';
document.documentElement.classList.add('js');
const menu = document.querySelector('.menu-button');
const nav = document.querySelector('#navigation');
if (menu && nav) {
  const setOpen = (open) => {
    nav.classList.toggle('is-open', open);
    menu.setAttribute('aria-expanded', String(open));
  };
  menu.addEventListener('click', () => setOpen(menu.getAttribute('aria-expanded') !== 'true'));
  nav.querySelectorAll('a').forEach(link => link.addEventListener('click', () => setOpen(false)));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
      setOpen(false);
      menu.focus();
    }
  });
  document.addEventListener('click', event => {
    if (!nav.contains(event.target) && !menu.contains(event.target)) setOpen(false);
  });
  const desktop = window.matchMedia('(min-width: 741px)');
  desktop.addEventListener('change', event => { if (event.matches) setOpen(false); });
}
// Keep the section when switching language on a landing page.
const alternate = document.querySelector('.lang-switch a');
if (alternate && /^\/(ru|en)\/$/.test(location.pathname)) {
  const update = () => {
    const target = new URL(alternate.href);
    target.hash = location.hash;
    alternate.href = target.href;
  };
  update();
  window.addEventListener('hashchange', update);
}
