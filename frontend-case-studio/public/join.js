'use strict';

(() => {
  const code = /^#code=([A-Za-z0-9_-]{32,128})$/.exec(window.location.hash)?.[1];
  if (window.location.hash || window.location.search) {
    window.history.replaceState(null, '', '/join');
  }

  document.addEventListener('DOMContentLoaded', async () => {
    if (code) {
      const input = document.querySelector('#code');
      const status = document.querySelector('#status');
      input.value = code;
      document.querySelector('#invite').hidden = false;
      document.querySelector('#missing').hidden = true;
      document.querySelector('#copy').addEventListener('click', async () => {
        try {
          await navigator.clipboard.writeText(code);
          status.textContent = 'Code copied.';
        } catch {
          input.focus();
          input.select();
          status.textContent = 'Code selected. Copy it using your device’s Copy command.';
        }
      });
    }

    try {
      const response = await fetch('/join-config.json', { cache: 'no-store', credentials: 'omit' });
      if (!response.ok) return;
      const { install_url } = await response.json();
      const url = new URL(install_url);
      if (url.protocol !== 'https:' || url.username || url.password) return;
      const install = document.querySelector('#install');
      install.href = url.href;
      install.hidden = false;
    } catch {
      // A deployment can leave the distribution destination unset.
    }
  });
})();
