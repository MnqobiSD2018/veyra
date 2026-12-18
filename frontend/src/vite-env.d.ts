/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** API root, e.g. https://api.veyra.example/api/v1. Defaults to /api/v1 (proxied in development). */
  readonly VITE_API_BASE_URL?: string;
  /** Where the dev server proxies /api. Defaults to http://127.0.0.1:8000. */
  readonly VITE_API_PROXY_TARGET?: string;
  /** Public address of processed photos when the API keeps them in a bucket (its MEDIA_PUBLIC_URL). */
  readonly VITE_MEDIA_BASE_URL?: string;
}
interface ImportMeta { readonly env: ImportMetaEnv }
