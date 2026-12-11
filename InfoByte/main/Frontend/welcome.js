// Оқу кабинетінің ортақ скрипті: мобильді мәзір және аккаунттан шығу.
// Loaded by every cabinet page (welcome, library, reading, tests, mistakes, progress).
(() => {
  'use strict';

  const sidebar = document.querySelector('.sidebar');
  const toggle = document.querySelector('.menu-toggle');

  if (sidebar && toggle) {
    const setOpen = open => {
      sidebar.classList.toggle('is-open', open);
      toggle.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-label', open ? 'Мәзірді жабу' : 'Мәзірді ашу');
    };

    toggle.addEventListener('click', () => setOpen(!sidebar.classList.contains('is-open')));

    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && sidebar.classList.contains('is-open')) {
        setOpen(false);
        toggle.focus();
      }
    });

    document.addEventListener('click', event => {
      if (sidebar.classList.contains('is-open') && !sidebar.contains(event.target)) setOpen(false);
    });

    window.matchMedia('(min-width: 961px)').addEventListener('change', event => {
      if (event.matches) setOpen(false);
    });
  }

  const logout = document.querySelector('#logout');
  const message = document.querySelector('#logout-status');

  logout?.addEventListener('click', async () => {
    try {
      const response = await fetch('/api/sessions/current', { method: 'DELETE' });
      if (!response.ok && response.status !== 401) throw Error();
      location.replace('/infobyte-auth/login.html');
    } catch {
      if (message) message.textContent = 'Серверге қосылмады. Қайталап көріңіз.';
    }
  });
})();
