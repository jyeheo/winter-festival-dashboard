/* Accessible keyboard behavior for the local Dash event-detail dialog. */
(() => {
  let lastFocus = null;
  let wasOpen = false;
  const update = () => {
    const modal = document.getElementById('event-modal');
    if (!modal) return;
    const isOpen = getComputedStyle(modal).display !== 'none';
    if (isOpen && !wasOpen) {
      lastFocus = document.activeElement;
      document.getElementById('modal-close')?.focus();
    }
    if (!isOpen && wasOpen && lastFocus?.isConnected) lastFocus.focus();
    document.body.classList.toggle('has-modal', isOpen);
    wasOpen = isOpen;
  };
  new MutationObserver(update).observe(document.documentElement, {subtree:true,childList:true,attributes:true,attributeFilter:['style']});
  document.addEventListener('keydown', event => {
    if (!wasOpen) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      document.getElementById('modal-close')?.click();
    }
    if (event.key === 'Tab') {
      const focusable = [...document.querySelectorAll('.modal-card button,.modal-card a[href]')].filter(el=>!el.disabled);
      if (!focusable.length) return;
      const first = focusable[0], last = focusable[focusable.length-1];
      if (event.shiftKey && document.activeElement===first) {event.preventDefault();last.focus();}
      else if (!event.shiftKey && document.activeElement===last) {event.preventDefault();first.focus();}
    }
  });
})();
