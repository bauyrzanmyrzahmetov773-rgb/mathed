/* Keep the same document, form values, media and timers when changing layout. */
(() => {
  'use strict';
  const root = document.documentElement;
  const key = 'mathed-display-mode';
  const viewport = document.querySelector('meta[name="viewport"]');
  const originalViewport = 'width=device-width,initial-scale=1';
  const sources = new Map();
  let explicit = false;
  let mode;
  try { mode = localStorage.getItem(key); } catch (_) {}
  explicit = mode === 'phone' || mode === 'computer';
  if (!explicit) mode = matchMedia('(max-width:760px)').matches ? 'phone' : 'computer';

  // Reuse each page's existing breakpoints, including inline styles. Only width
  // conditions change; reduced motion, hover and print conditions stay intact.
  function conditionAtWidth(condition, width) {
    return condition.split(',').map(part => {
      let allowed = true;
      const result = part.replace(/\(\s*(min-|max-)?width\s*:\s*([\d.]+)(px|em|rem)\s*\)/gi,
        (_, bound, amount, unit) => {
          const limit = Number(amount) * (unit.toLowerCase() === 'px' ? 1 : 16);
          allowed = allowed && (bound === 'max-' ? width <= limit : bound === 'min-' ? width >= limit : width === limit);
          return '(min-width:0px)';
        });
      return allowed ? result : 'not all';
    }).join(',');
  }
  function renderRules(rules, width) {
    return Array.from(rules, rule => {
      if (rule.type === CSSRule.MEDIA_RULE) {
        return '@media ' + conditionAtWidth(rule.conditionText, width) + '{' + renderRules(rule.cssRules, width) + '}';
      }
      return rule.cssText;
    }).join('\n');
  }
  function updateStyles() {
    if (!explicit) return;
    const width = mode === 'phone' ? Math.min(430, window.innerWidth) : Math.max(1200, window.innerWidth);
    Array.from(document.styleSheets).forEach(sheet => {
      const owner = sheet.ownerNode;
      if (!owner || owner.hasAttribute('data-display-generated') || owner.hasAttribute('data-display-controls')) return;
      if (sources.has(sheet)) return;
      try {
        // Cross-origin sheets retain their original behavior.
        if (!sheet.cssRules.length) return;
        const copy = document.createElement('style');
        copy.setAttribute('data-display-generated', '');
        copy.media = owner.media || 'all';
        owner.after(copy);
        sources.set(sheet, copy);
      } catch (_) {}
    });
    sources.forEach((copy, sheet) => {
      copy.textContent = renderRules(sheet.cssRules, width);
      sheet.disabled = true;
    });
  }
  function apply() {
    root.dataset.displayMode = explicit ? mode : 'auto';
    if (viewport) viewport.content = explicit && mode === 'computer' ? 'width=1200,initial-scale=1' : originalViewport;
    updateStyles();
    document.querySelectorAll('[data-display-choice]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.displayChoice === mode));
    });
  }
  document.querySelectorAll('[data-display-choice]').forEach(button => {
    button.addEventListener('click', () => {
      mode = button.dataset.displayChoice;
      explicit = true;
      try { localStorage.setItem(key, mode); } catch (_) {}
      apply();
      const status = document.getElementById('display-mode-status');
      if (status) status.textContent = mode === 'phone' ? 'Телефон көрінісі қосылды' : 'Компьютер көрінісі қосылды';
    });
  });
  let pending;
  window.addEventListener('resize', () => {
    clearTimeout(pending);
    pending = setTimeout(() => {
      if (!explicit) mode = matchMedia('(max-width:760px)').matches ? 'phone' : 'computer';
      apply();
    }, 120);
  });
  window.addEventListener('load', updateStyles);
  document.addEventListener('load', event => {
    if (event.target.matches?.('link[rel="stylesheet"]')) updateStyles();
  }, true);
  apply();
})();
