document.querySelectorAll('.variant-start').forEach(button => {
  button.addEventListener('pointerdown', event => {
    if (matchMedia('(prefers-reduced-motion:reduce)').matches) return;
    const rect = button.getBoundingClientRect();
    const ripple = document.createElement('i');
    ripple.className = 'variant-ripple';
    ripple.setAttribute('aria-hidden', 'true');
    const size = Math.max(rect.width, rect.height);
    Object.assign(ripple.style, {
      width: `${size}px`, height: `${size}px`,
      left: `${event.clientX - rect.left}px`, top: `${event.clientY - rect.top}px`
    });
    button.append(ripple);
    ripple.addEventListener('animationend', () => ripple.remove(), {once:true});
  });
});
