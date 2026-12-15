import { useEffect, useRef } from 'react';

let locks = 0;
const FOCUSABLE = 'a[href],button:not(:disabled),input,select,textarea,[tabindex="0"]';

/** Modal behaviour for an open panel: scroll lock, Escape, focus trap, and focus return on close. */
export function useDialog<T extends HTMLElement>(onClose: () => void) {
  const ref = useRef<T>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  useEffect(() => {
    const returnTo = document.activeElement as HTMLElement | null;
    if (++locks === 1) document.documentElement.style.overflow = 'hidden';
    const el = ref.current;
    if (el && !el.contains(document.activeElement)) (el.querySelector<HTMLElement>('[data-autofocus]') ?? el).focus({ preventScroll: true });

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.stopPropagation(); close.current(); }
      if (e.key !== 'Tab' || !el) return;
      const items = [...el.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((n) => n.offsetParent !== null);
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === el)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (--locks === 0) document.documentElement.style.overflow = '';
      returnTo?.focus?.({ preventScroll: true });
    };
  }, []);
  return ref;
}
