/** Where to go after signing in: only same-site app paths, never back to the sign-in pages themselves. */
export function returnPath(state: unknown, fallback = '/account'): string {
  const from = (state as { from?: unknown } | null)?.from;
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//')) return fallback;
  return /^\/(login|register|forgot-password|reset-password)(\/|$|\?)/.test(from) ? fallback : from;
}
