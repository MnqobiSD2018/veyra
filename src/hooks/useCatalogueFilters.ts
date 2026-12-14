import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { Filters, Product, SortKey } from '@/types';
import { filterProducts, sortOptions, sortProducts } from '@/services/catalogue';

export type ListKey = 'type' | 'size' | 'colour' | 'brand';
const unique = (xs: string[]) => [...new Set(xs)];
const SIZE_ORDER = ['XS', 'S', 'M', 'L', 'XL', 'XXL'];
const sizeRank = (s: string) => { const i = SIZE_ORDER.indexOf(s); return i >= 0 ? i : 10 + (parseFloat(s) || 999); };

/** Filters live in the URL, so a filtered view can be shared, bookmarked and returned to with Back. */
export function useCatalogueFilters(base: Product[], defaultSort: SortKey) {
  const [params, setParams] = useSearchParams();

  const filters = useMemo<Filters>(() => {
    const num = (k: string) => { const v = params.get(k); return v && !Number.isNaN(+v) ? +v : undefined; };
    return { types: params.getAll('type'), sizes: params.getAll('size'), colours: params.getAll('colour'), brands: params.getAll('brand'), minPrice: num('min'), maxPrice: num('max'), inStock: params.get('stock') === '1' };
  }, [params]);

  const requested = params.get('sort') as SortKey | null;
  const sort = sortOptions.some((o) => o.key === requested) ? requested! : defaultSort;

  const facets = useMemo(() => {
    const prices = base.map((p) => p.price);
    return {
      type: unique(base.map((p) => p.type)).sort(),
      size: unique(base.flatMap((p) => p.sizes)).filter((s) => s !== 'One size').sort((a, b) => sizeRank(a) - sizeRank(b)),
      colour: unique(base.flatMap((p) => p.colours.map((c) => c.name))).sort(),
      brand: unique(base.map((p) => p.brand)).sort(),
      price: base.length ? [Math.floor(Math.min(...prices) / 10) * 10, Math.ceil(Math.max(...prices) / 10) * 10] as [number, number] : [0, 0] as [number, number],
    };
  }, [base]);

  const results = useMemo(() => sortProducts(filterProducts(base, filters), sort), [base, filters, sort]);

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
  return { filters, facets, results, sort, active, toggle, only, setPrice, setStock, setSort, clear };
}
export type CatalogueFilters = ReturnType<typeof useCatalogueFilters>;
