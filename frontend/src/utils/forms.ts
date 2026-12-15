import { ApiError } from '@/services/api';

/**
 * Splits an API failure into per-field messages (matched to the form's own field names) and one message
 * for the whole form. Field errors the form doesn't show are folded into the form message so nothing is lost.
 */
export function apiErrors<K extends string>(err: unknown, shown: readonly K[]): { fields: Partial<Record<K, string>>; form?: string } {
  if (!(err instanceof ApiError)) return { fields: {}, form: 'Something went wrong. Please try again.' };
  const fields: Partial<Record<K, string>> = {};
  const extra: string[] = [];
  for (const [k, msgs] of Object.entries(err.fields)) {
    if ((shown as readonly string[]).includes(k)) fields[k as K] = msgs[0];
    else extra.push(msgs[0]);
  }
  const form = Object.keys(err.fields).length ? extra[0] : err.message;
  return { fields, form };
}
