/**
 * The one place the app talks to the VEYRA API.
 *
 * - Base URL comes from VITE_API_BASE_URL (default `/api/v1`, which the Vite dev server proxies to Django).
 * - Cookies are always sent, because sign-in uses HttpOnly cookies the browser keeps (Step 2), never tokens in storage.
 * - Unsafe requests carry Django's CSRF token from its cookie.
 * - Every failure becomes an ApiError with the API's error shape: { code, message, fields }.
 * - Django speaks snake_case and the app speaks camelCase: request bodies are converted on the way out,
 *   responses (including error field names) on the way back, so forms can match errors to fields directly.
 */

/** Fired when the server says the session has ended, so the app can show the signed-out state. */
export const SIGNED_OUT_EVENT = 'veyra:signed-out';

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '');
const TIMEOUT_MS = 30000; // generous: password checks are deliberately slow, and some connections are too

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string[]>;

  constructor(status: number, code: string, message: string, fields: Record<string, string[]> = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }

  /** First message for a form field, ready to show under that field. */
  field(name: string): string | undefined {
    return this.fields[name]?.[0];
  }
}

const toCamel = (k: string) => k.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());
const toSnake = (k: string) => k.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);

/** Converts object keys deeply. Plain objects and arrays only; FormData, Blobs and dates pass through. */
export function convertKeys(value: unknown, convert: (k: string) => string): unknown {
  if (Array.isArray(value)) return value.map((v) => convertKeys(v, convert));
  if (value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [convert(k), convertKeys(v, convert)]));
  }
  return value;
}

function cookie(name: string): string | undefined {
  return document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))?.split('=')[1];
}

type Query = Record<string, string | number | boolean | undefined | null | (string | number)[]>;

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  query?: Query;
  body?: unknown;
  timeoutMs?: number;
}

export function buildUrl(path: string, query?: Query): string {
  const url = `${BASE_URL}/${path.replace(/^\//, '')}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === '') continue;
    for (const v of Array.isArray(value) ? value : [value]) params.append(key, String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export async function request<T>(path: string, { query, body, timeoutMs = TIMEOUT_MS, headers, ...init }: RequestOptions = {}): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase();
  const isForm = body instanceof FormData;
  const finalHeaders = new Headers(headers);
  finalHeaders.set('Accept', 'application/json');
  if (body !== undefined && !isForm) finalHeaders.set('Content-Type', 'application/json');
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = cookie('csrftoken');
    if (csrf) finalHeaders.set('X-CSRFToken', csrf);
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  init.signal?.addEventListener('abort', () => controller.abort());

  let res: Response;
  try {
    res = await fetch(buildUrl(path, query), {
      ...init,
      method,
      headers: finalHeaders,
      credentials: 'include',
      signal: controller.signal,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(convertKeys(body, toSnake)),
    });
  } catch (err) {
    const aborted = err instanceof DOMException && err.name === 'AbortError';
    throw new ApiError(0, aborted ? 'timeout' : 'network_error', aborted
      ? 'The server took too long to respond. Please try again.'
      : 'We couldn’t reach VEYRA. Check your connection and try again.');
  } finally {
    clearTimeout(timer);
  }

  if (res.status === 204) return undefined as T;
  const data = convertKeys(await res.json().catch(() => null), toCamel) as { error?: { code: string; message: string; fields?: Record<string, string[]> } } | null;
  if (!res.ok) {
    if (res.status === 403 && data?.error?.code === 'not_authenticated') window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
    const e = data?.error;
    if (!e && res.status >= 500) {
      throw new ApiError(res.status, 'server_unavailable', 'VEYRA is temporarily unavailable. Please try again in a moment.');
    }
    throw new ApiError(res.status, e?.code ?? 'http_error', e?.message ?? 'Something went wrong. Please try again.', e?.fields);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query, init?: RequestOptions) => request<T>(path, { ...init, query }),
  post: <T>(path: string, body?: unknown, init?: RequestOptions) => request<T>(path, { ...init, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, init?: RequestOptions) => request<T>(path, { ...init, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, init?: RequestOptions) => request<T>(path, { ...init, method: 'PATCH', body }),
  delete: <T>(path: string, init?: RequestOptions) => request<T>(path, { ...init, method: 'DELETE' }),
};

/** DRF's paginated list shape. */
export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
