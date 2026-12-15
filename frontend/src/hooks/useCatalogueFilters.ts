import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { Facets, Filters, Product, SortKey } from '@/types';
import { fetchProducts, sortOptions, type Scope } from '@/services/catalogue';
import { ApiError } from '@/services/api';

export type ListKey = 'type' | 'size' | 'colour' | 'brand';
export const PAGE_SIZE = 24;
const EMPTY_FACETS: Facets = { type: [], size: [], colour: [], brand: [], price: [0, 0] };

/**
 * Filters live in the URL, so a filtered view can be shared, bookmarked and returned to with Back.
 * The server does the filtering and sorting; this keeps the pages it has sent and asks for more.
 */
export function useCatalogueFilters(scope: Scope, defaultSort: SortKey) {
  const [params, setParams] = useSearchParams();

  const filters = useMemo<Filters>(() => {
    const num = (k: string) => { const v = params.get(k); return v && !Number.isNaN(+v) ? +v : undefined; };
    return { types: params.getAll('type'), sizes: params.getAll('size'), colours: params.getAll('colour'), brands: params.getAll('brand'), minPrice: num('min'), maxPrice: num('max'), inStock: params.get('stock') === '1' };
  }, [params]);

  const requested = params.get('sort') as SortKey | null;
  const sort = sortOptions.some((o) => o.key === requested) ? requested! : defaultSort;

  const query = useMemo(() => ({
    type: filters.types, size: filters.sizes, colour: filters.colours, brand: filters.brands,
    min_price: filters.minPrice, max_price: filters.maxPrice, in_stock: filters.inStock ? '1' : undefined,
    sort: sort === 'recommended' && scope.q ? 'relevance' : sort,
  }), [filters, sort, scope.q]);

  const scopeKey = JSON.stringify(scope);
  const signature = JSON.stringify([scopeKey, query]);
  const [state, setState] = useState<{ signature: string; results: Product[]; count: number; page: number; facets: Facets; error: string | null }>(
    { signature: '', results: [], count: 0, page: 0, facets: EMPTY_FACETS, error: null });
  const [loadingMore, setLoadingMore] = useState(false);
  const facetsFor = useRef<{ scope: string; facets: Facets } | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    // Facets describe the page before narrowing, so they only need asking for when the page itself changes.
    const needFacets = facetsFor.current?.scope !== scopeKey;
    fetchProducts(scope, { ...query, page_size: PAGE_SIZE, facets: needFacets ? '1' : undefined }, { signal: controller.signal })
      .then((page) => {
        if (page.facets) facetsFor.current = { scope: scopeKey, facets: page.facets };
        setState({ signature, results: page.results, count: page.count, page: 1, facets: facetsFor.current?.facets ?? EMPTY_FACETS, error: null });
      })
      .catch((e: unknown) => {
        if (controller.signal.aborted) return;
        setState((s) => ({ ...s, signature, results: [], count: 0, error: e instanceof ApiError ? e.message : 'Something went wrong.' }));
      });
    return () => controller.abort();
  }, [signature, retry]); // eslint-disable-line react-hooks/exhaustive-deps

  const loading = state.signature !== signature;

  const loadMore = useCallback(async () => {
    if (loadingMore) return;
    setLoadingMore(true);
    try {
      const page = await fetchProducts(scope, { ...query, page_size: PAGE_SIZE, page: state.page + 1 });
      setState((s) => (s.signature === signature ? { ...s, results: [...s.results, ...page.results.filter((p) => !s.results.some((r) => r.id === p.id))], page: s.page + 1, count: page.count } : s));
    } catch {
      // The button stays, so the shopper can try again.
    } finally {
      setLoadingMore(false);
    }
  }, [loadingMore, scope, query, state.page, signature]);

  const change = useCallback((fn: (p: URLSearchParams) => void) => setParams((cur) => { const next = new URLSearchParams(cur); fn(next); return next; }, { replace: true, preventScrollReset: true }), [setParams]);

  const toggle = useCallback((key: ListKey, value: string) => change((p) => {
    const cur = p.getAll(key);
    p.delete(key);
    (cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value]).forEach((v) => p.append(key, v));
  }), [change]);
  const only = useCallback((key: ListKey, value: string | null) => change((p) => { p.delete(key); if (value) p.append(key, value); }), [change]);
  const setPrice = useCallback((range: [number, number] | null) => change((p) => {
    p.delete('min'); p.delete('max');
    if (range) { p.set('min', String(range[0])); p.set('max', String(range[1])); }
  }), [change]);
  const setStock = useCallback((on: boolean) => change((p) => { if (on) p.set('stock', '1'); else p.delete('stock'); }), [change]);
  const setSort = useCallback((s: SortKey) => change((p) => { if (s === defaultSort) p.delete('sort'); else p.set('sort', s); }), [change, defaultSort]);
  const clear = useCallback(() => change((p) => ['type', 'size', 'colour', 'brand', 'min', 'max', 'stock'].forEach((k) => p.delete(k))), [change]);

  const active = filters.types.length + filters.sizes.length + filters.colours.length + filters.brands.length + Number(filters.minPrice !== undefined || filters.maxPrice !== undefined) + Number(filters.inStock);
  return {
    filters, facets: state.facets, results: state.results, count: state.count, error: state.error, loading, loadingMore,
    hasMore: state.results.length < state.count, loadMore, retry: () => setRetry((n) => n + 1), shown: state.signature,
    sort, active, toggle, only, setPrice, setStock, setSort, clear,
  };
}
export type CatalogueFilters = ReturnType<typeof useCatalogueFilters>;
