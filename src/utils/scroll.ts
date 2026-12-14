/** Scripted scrolling ignores the CSS reduced-motion rule, so ask for the right behaviour each time. */
export const scrollBehaviour = (): ScrollBehavior => (matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');

/**
 * Centres an element once the pending render has landed.
 * Starting sooner lets new content, such as an error line, shift the page and cancel the scroll.
 */
export function centreInView(target: () => Element | null | undefined) {
  setTimeout(() => target()?.scrollIntoView({ block: 'center', behavior: scrollBehaviour() }), 80);
}

/** After a failed submit, moves focus to the first field marked invalid and brings it into view. */
export function focusFirstError(form: HTMLFormElement) {
  setTimeout(() => {
    const field = form.querySelector<HTMLElement>('[aria-invalid="true"]');
    field?.focus({ preventScroll: true });
    field?.scrollIntoView({ block: 'center', behavior: scrollBehaviour() });
  }, 80);
}
