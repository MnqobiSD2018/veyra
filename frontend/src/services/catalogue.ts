import type { Facets, Product, ProductDetail, SortKey } from '@/types';
import { api, type Page } from './api';

/* Every catalogue read goes through here. Products are cached by id so the bag, wishlist and order pages
   can show a piece without asking for it again. */

export const sortOptions: { key: SortKey; label: string }[] = [
  { key: 'recommended', label: 'Recommended' },
  { key: 'newest', label: 'Newest' },
  { key: 'price-asc', label: 'Price: Low to High' },
  { key: 'price-desc', label: 'Price: High to Low' },
  { key: 'best-selling', label: 'Best Selling' },
];

/** What a page shows before the shopper narrows it: a department, a collection, a search. */
export type Scope = Record<string, string | string[] | undefined>;

export interface ProductPage extends Page<Product> { sort: SortKey; facets?: Facets }

// ------------------------------------------------------------------ cache

const cache = new Map<string, Product | null>();
const listeners = new Set<() => void>();
let version = 0;

function remember(products: Product[]) {
  for (const p of products) cache.set(p.id, p);
  if (products.length) { version++; listeners.forEach((l) => l()); }
  return products;
}

export const productCache = {
  get: (id: string) => cache.get(id) ?? undefined,
  /** Whether the id has been asked about (null means it is no longer on sale). */
  known: (id: string) => cache.has(id),
  forget: (ids: string[]) => ids.forEach((id) => cache.set(id, null)),
  /** Store products another endpoint (the bag, the wishlist) already sent, so nothing asks for them again. */
  remember: (products: Product[]) => { remember(products); },
  subscribe: (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; },
  version: () => version,
};

const pending = new Set<string>();
let timer: ReturnType<typeof setTimeout> | undefined;

/** Ask for products by id. Calls in the same tick are sent as one request. */
export function requestProducts(ids: string[]) {
  ids.filter((id) => !cache.has(id) && /^[A-Za-z0-9-]{1,20}$/.test(id)).forEach((id) => pending.add(id));
  if (!pending.size || timer) return;
  timer = setTimeout(async () => {
    const batch = [...pending].slice(0, 100);
    batch.forEach((id) => pending.delete(id));
    timer = undefined;
    try {
      const page = await api.get<ProductPage>('catalogue/products/', { ids: batch.join(','), page_size: 100 });
      remember(page.results);
      // Bags and orders saved before the catalogue moved to the server hold style codes (vy-001) instead of ids.
      for (const p of page.results) if (batch.includes(p.styleCode.toLowerCase())) cache.set(p.styleCode.toLowerCase(), p);
      productCache.forget(batch.filter((id) => !cache.get(id)));
      version++; listeners.forEach((l) => l());
    } catch {
      // Offline or server down: leave them unknown so the next render asks again.
    }
    if (pending.size) requestProducts([]);
  }, 0);
}

// ------------------------------------------------------------------ reads

export async function fetchProducts(scope: Scope, query: Record<string, string | string[] | number | undefined>, init?: { signal?: AbortSignal }): Promise<ProductPage> {
  const page = await api.get<ProductPage>('catalogue/products/', { ...scope, ...query }, init);
  remember(page.results);
  return page;
}

export async function fetchProduct(slug: string): Promise<ProductDetail> {
  const p = await api.get<ProductDetail>(`catalogue/products/${encodeURIComponent(slug)}/`);
  remember([p]);
  return p;
}

export async function fetchRecommendations(slug: string) {
  const r = await api.get<{ completeTheLook: Product[]; related: Product[] }>(`catalogue/products/${encodeURIComponent(slug)}/recommendations/`);
  remember([...r.completeTheLook, ...r.related]);
  return r;
}

export async function fetchHome() {
  const r = await api.get<{ trending: Product[]; newArrivals: Product[]; bestSellers: Product[] }>('catalogue/home/');
  remember([...r.trending, ...r.newArrivals, ...r.bestSellers]);
  return r;
}

export async function fetchBestSellers(count = 8) {
  return (await fetchProducts({ best_seller: '1' }, { sort: 'best-selling', page_size: count })).results;
}

export async function suggest(q: string, init?: { signal?: AbortSignal }) {
  const r = await api.get<{ terms: string[]; products: Product[]; count: number }>('catalogue/search/suggest/', { q }, init);
  remember(r.products);
  return r;
}

export interface Collection { slug: string; title: string; intro: string; image: string; focus: string }
export const fetchCollections = () => api.get<Collection[]>('catalogue/collections/');
export const fetchCollection = (slug: string) => api.get<Collection>(`catalogue/collections/${encodeURIComponent(slug)}/`);
