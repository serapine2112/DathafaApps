'use strict';

(() => {
  const root = document.documentElement;
  const key = 'dathafa.theme';
  const desktop = root.hasAttribute('data-desktop') && ['127.0.0.1','localhost'].includes(location.hostname);
  const chrome = document.querySelector('meta[name="theme-color"]');
  const sun = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>';
  const moon = '<path d="M20.9 13.1A9 9 0 0 1 10.9 3.1a9 9 0 1 0 10 10Z"/>';
  let controls = [];

  function read() {
    try {
      if (desktop) {
        const saved = document.cookie.match(/(?:^|;\s*)dathafa_theme=(light|dark)(?:;|$)/);
        if (saved) return saved[1];
      }
      return localStorage.getItem(key);
    } catch { return null; }
  }
  function apply(value) {
    const dark = value !== 'light';
    root.dataset.theme = dark ? 'dark' : 'light';
    chrome.content = dark ? '#101916' : '#126351';
    for (const control of controls) {
      control.title = dark ? 'Gunakan mode terang' : 'Gunakan mode gelap';
      control.setAttribute('aria-label',control.title);
      control.innerHTML = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + (dark ? sun : moon) + '</svg>';
    }
  }
  function toggle() {
    const value = root.dataset.theme === 'dark' ? 'light' : 'dark';
    apply(value);
    try { localStorage.setItem(key,value); } catch {}
    if (desktop) {
      try { document.cookie = 'dathafa_theme='+value+'; Path=/; Max-Age=31536000; SameSite=Strict'; } catch {}
    }
  }
  apply(read());
  document.addEventListener('DOMContentLoaded', () => {
    controls = document.querySelectorAll('button[data-theme-toggle]');
    for (const control of controls) control.addEventListener('click',toggle);
    apply(root.dataset.theme);
  }, {once:true});
  window.addEventListener('storage',event => { if (event.key === key) apply(event.newValue); });
  window.addEventListener('pageshow',event => { if (event.persisted) apply(read()); });
})();
