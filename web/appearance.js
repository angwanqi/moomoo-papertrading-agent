/* Local appearance and opt-in Duck surprises. No account state, network or trading actions. */
(() => {
  'use strict';
  const root = document.documentElement;
  const systemTheme = matchMedia('(prefers-color-scheme: dark)');
  let preference = null;
  try {
    const saved = localStorage.getItem('desk-appearance');
    if (saved === 'light' || saved === 'dark') preference = saved;
  } catch (_) { /* Private/file previews may deny storage. */ }
  const currentTheme = () => preference || (systemTheme.matches ? 'dark' : 'light');
  root.dataset.theme = currentTheme(); // Before CSS paints; no theme flash.

  document.addEventListener('DOMContentLoaded', () => {
    const $ = id => document.getElementById(id);
    const themeButton = $('theme-toggle');
    const dialog = $('duck-dialog');
    const parade = $('duck-parade');
    const toast = $('duck-toast');
    const rain = $('duck-rain');
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    let paradeOn = false;
    let quipIndex = 0;
    let rainOn = false;
    let themeTimer = 0;
    let toastTimer = 0;
    let desk = null;
    const quips = [
      'My strongest position? Sitting right here.',
      'Six agents, one duck. I handle the important eyebrow work.',
      'I only trade in perfectly reasonable amounts of curiosity.',
      'Rubber-duck debugging tip: explain it slowly. I am an excellent listener.',
      'Paper account. Real curiosity. Absolutely no bread-based advice.'
    ];
    const duckSource = () => currentTheme() === 'dark' ? './assets/qoder-duck-night.png' : './assets/qoder-duck.png';
    function updateDucks() {
      document.querySelectorAll('[data-duck]').forEach(image => { image.src = duckSource(); });
    }
    function applyTheme() {
      const dark = currentTheme() === 'dark';
      root.dataset.theme = dark ? 'dark' : 'light';
      themeButton.setAttribute('aria-pressed', String(dark));
      themeButton.title = `Switch to ${dark ? 'light' : 'dark'} mode`;
      themeButton.querySelector('.theme-label').textContent = dark ? 'Dark' : 'Light';
      updateDucks();
    }
    applyTheme();
    themeButton.addEventListener('click', () => {
      preference = currentTheme() === 'dark' ? 'light' : 'dark';
      root.classList.add('theme-switching');
      clearTimeout(themeTimer);
      themeTimer = setTimeout(() => root.classList.remove('theme-switching'), 450);
      applyTheme();
      try { localStorage.setItem('desk-appearance', preference); } catch (_) { /* Session-local fallback. */ }
    });
    systemTheme.addEventListener('change', () => { if (!preference) applyTheme(); });

    // Persistent toasts shrink to their title; one-off messages dismiss themselves.
    function message(text) {
      clearTimeout(toastTimer);
      toast.classList.remove('is-compact');
      toast.hidden = false;
      $('duck-toast-text').textContent = text;
      toastTimer = setTimeout(() => {
        if (paradeOn || rainOn) toast.classList.add('is-compact');
        else if (!toast.matches(':hover, :focus-within')) hideMessage();
      }, 6000);
    }
    function hideMessage() {
      clearTimeout(toastTimer);
      if (toast.contains(document.activeElement)) $('duck-button').focus();
      toast.hidden = true;
      toast.classList.remove('is-compact');
      $('duck-toast-text').textContent = '';
    }
    function react(kind) {
      if (reducedMotion.matches) return;
      document.querySelectorAll('.duck-mascot, .duck-toast img, .duck-dialog-image').forEach(image => {
        image.classList.remove('duck-hop', 'duck-shake', 'duck-dip');
        void image.offsetWidth;
        image.classList.add(kind);
        setTimeout(() => image.classList.remove(kind), 900);
      });
    }
    // The dashboard shares recorded facts only; the Duck never invents numbers.
    document.addEventListener('desk:data', event => {
      desk = event.detail;
      const order = ['veto', 'fill', 'down', 'up'];
      const next = [...desk.events].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))[0];
      if (!next) return;
      react(next.kind === 'veto' ? 'duck-shake' : next.kind === 'down' ? 'duck-dip' : 'duck-hop');
      if (paradeOn || rainOn || dialog.open) return;
      const lead = next.kind === 'veto' ? 'Quack. A veto' : next.kind === 'fill' ? 'A fill landed' : 'New observation';
      message(`${lead}: ${next.text}.`);
    });
    function deskQuips() {
      if (!desk) return [];
      const usd = value => value.toLocaleString('en-US', { style: 'currency', currency: 'USD' });
      const lines = [];
      if (typeof desk.equity === 'number') lines.push(`Last recorded equity: ${usd(desk.equity)}. I counted it twice.`);
      if (desk.decisions) lines.push(`${desk.decisions} decisions in the journal${desk.vetoes ? `, ${desk.vetoes} of them vetoes. I respect a good "no".` : '. I read every one.'}`);
      if (desk.fills) lines.push(`${desk.fills} filled orders on record. All paper, all the time.`);
      if (desk.agents) lines.push(`${desk.agents} agents report in. One duck supervises.`);
      return lines;
    }
    function ask() {
      const pool = [...deskQuips(), ...quips];
      quipIndex = (quipIndex + 1) % pool.length;
      const bubble = $('duck-quip');
      bubble.textContent = pool[quipIndex];
      $('duck-nook-quip').textContent = pool[quipIndex];
      if (!reducedMotion.matches) {
        bubble.classList.remove('is-fresh');
        void bubble.offsetWidth;
        bubble.classList.add('is-fresh');
      }
      react('duck-hop');
    }
    function updateDuckControls() {
      const on = paradeOn || rainOn;
      const what = paradeOn && rainOn ? 'Ducks' : rainOn ? 'rain' : 'parade';
      document.body.classList.toggle('duck-parade-active', on);
      $('duck-parade-button').setAttribute('aria-pressed', String(paradeOn));
      $('duck-parade-button').textContent = paradeOn ? 'Stop parade' : 'Start Duck parade';
      $('duck-rain-button').setAttribute('aria-pressed', String(rainOn));
      $('duck-rain-button').textContent = rainOn ? 'Stop the rain' : 'Make it rain Ducks';
      $('duck-toast-title').hidden = !on;
      $('duck-toast-title').textContent = paradeOn && rainOn ? 'Parade and rain are on' : rainOn ? 'It is raining Ducks' : 'Duck parade is on';
      $('duck-toast-close').textContent = on ? `Stop ${what}` : '×';
      $('duck-toast-close').setAttribute('aria-label', on ? `Stop the ${what}` : 'Dismiss duck message');
    }
    function isStill() {
      return reducedMotion.matches || parseFloat(getComputedStyle(root).getPropertyValue('--site-motion')) === 0;
    }
    function stopRain() {
      rainOn = false;
      rain.hidden = true;
      rain.replaceChildren();
      updateDuckControls();
    }
    // Each Duck loops its own fall, so the shower lasts until the user stops it.
    function toggleRain() {
      if (dialog.open) dialog.close();
      if (rainOn) {
        stopRain();
        if (paradeOn) message(paradeMessage());
        else hideMessage();
        return;
      }
      if (isStill()) { message('Reduced motion is on, so the Ducks are staying dry.'); return; }
      const between = (low, high) => low + Math.random() * (high - low);
      for (let index = 0; index < 40; index += 1) {
        const image = document.createElement('img');
        image.className = 'rain-duck';
        image.dataset.duck = '';
        image.src = duckSource();
        image.alt = '';
        const size = Math.round(between(26, 68));
        image.width = size;
        image.height = size;
        image.style.left = `${between(-2, 98).toFixed(1)}%`;
        image.style.setProperty('--fall', `${between(2.6, 5).toFixed(2)}s`);
        image.style.setProperty('--wait', `${between(0, 5).toFixed(2)}s`);
        image.style.setProperty('--tilt', `${Math.round(between(-40, 40))}deg`);
        image.style.setProperty('--spin', `${Math.round(between(-260, 260))}deg`);
        image.style.setProperty('--drift', `${Math.round(between(-70, 70))}px`);
        rain.append(image);
      }
      rainOn = true;
      rain.hidden = false;
      updateDuckControls();
      message('Forecast: 100% chance of Ducks. Press R or Escape for an umbrella.');
    }
    function syncParadeMotion() {
      parade.classList.toggle('is-still', isStill());
      // Pause an unseen page without turning off the user's parade; resume on return.
      parade.classList.toggle('is-paused', document.hidden);
      rain.classList.toggle('is-paused', document.hidden);
    }
    function paradeMessage() {
      return parade.classList.contains('is-still')
        ? 'Three quiet Ducks. They stay until you stop the parade.'
        : 'Three jumping Ducks, on repeat. Stop parade or press Escape.';
    }
    function stopParade() {
      paradeOn = false;
      parade.hidden = true;
      parade.replaceChildren();
      updateDuckControls();
    }
    function startParade(announce = true) {
      if (dialog.open) dialog.close();
      if (!paradeOn) {
        paradeOn = true;
        for (let index = 0; index < 3; index += 1) {
          const image = document.createElement('img');
          image.className = 'parade-duck';
          image.dataset.duck = '';
          image.src = duckSource();
          image.alt = '';
          image.width = 72;
          image.height = 72;
          image.style.setProperty('--duck-index', String(index));
          parade.append(image);
        }
      }
      syncParadeMotion();
      parade.hidden = false;
      updateDuckControls();
      if (announce) message(paradeMessage());
    }
    function toggleParade() {
      if (dialog.open) dialog.close();
      if (paradeOn) {
        stopParade();
        if (rainOn) message('Just the rain now. Press R or Escape for an umbrella.');
        else hideMessage();
      } else startParade();
    }
    $('duck-button').addEventListener('click', () => {
      if (dialog.open) return;
      dialog.showModal();
      ask();
    });
    $('duck-close').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
    });
    $('duck-advice').addEventListener('click', ask);
    $('duck-poke').addEventListener('click', ask);
    $('duck-parade-button').addEventListener('click', toggleParade);
    $('duck-rain-button').addEventListener('click', toggleRain);
    $('duck-toast-close').addEventListener('click', () => {
      stopParade();
      stopRain();
      hideMessage();
    });
    reducedMotion.addEventListener('change', () => {
      syncParadeMotion();
      if (reducedMotion.matches && rainOn) stopRain();
      if (paradeOn) message(paradeMessage());
    });
    document.addEventListener('visibilitychange', syncParadeMotion);
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        stopParade();
        stopRain();
        hideMessage();
        if (dialog.open) dialog.close();
        return;
      }
      if (event.defaultPrevented || event.isComposing || event.repeat || event.ctrlKey || event.metaKey || event.altKey ||
          event.target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"]')) return;
      if (event.key === 'q' || event.key === 'Q') toggleParade();
      else if (event.key === 'r' || event.key === 'R') toggleRain();
    });
  }, { once: true });
})();
