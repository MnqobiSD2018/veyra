import { useEffect, useState, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ChevronDown, SlidersHorizontal, X } from 'lucide-react';
import type { Product, SortKey } from '@/types';
import { sortOptions } from '@/services/catalogue';
import { useCatalogueFilters, type ListKey } from '@/hooks/useCatalogueFilters';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { money, plural } from '@/utils/format';
import { cn } from '@/utils/cn';
import { FilterDrawer } from './FilterDrawer';
import { FilterPanel } from './FilterPanel';
import { ProductGrid } from './ProductGrid';

const PAGE = 16;

/** Filterable, sortable product listing used by every category, collection and search page. */
export function Catalogue({ products, defaultSort = 'recommended' }: { products: Product[]; defaultSort?: SortKey }) {
  const f = useCatalogueFilters(products, defaultSort);
  const [sheet, setSheet] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const signature = JSON.stringify([f.filters, f.sort, products.length]);
  useEffect(() => setShown(PAGE), [signature]);

  const chips: { key: ListKey; value: string }[] = [
    ...f.filters.types.map((value) => ({ key: 'type' as const, value })), ...f.filters.sizes.map((value) => ({ key: 'size' as const, value })),
    ...f.filters.colours.map((value) => ({ key: 'colour' as const, value })), ...f.filters.brands.map((value) => ({ key: 'brand' as const, value })),
  ];
  const { minPrice, maxPrice } = f.filters;

  return (
    <div className="shell pb-20 lg:pb-28">
      <div className="sticky top-16 z-30 -mx-[clamp(1rem,4vw,3.5rem)] border-b border-line bg-paper px-[clamp(1rem,4vw,3.5rem)] lg:top-19">
        <div className="flex h-14 items-center justify-between gap-4">
          <button type="button" onClick={() => setSheet(true)} className="flex min-h-11 items-center gap-2 font-medium lg:hidden"><SlidersHorizontal size={17} strokeWidth={1.5} />Filter{f.active > 0 && ` (${f.active})`}</button>
          <p aria-live="polite" className="text-sm text-soft max-lg:hidden">{plural(f.results.length, 'item')}</p>
          <label className="relative flex items-center text-sm">
            <span className="mr-2 text-soft max-sm:sr-only">Sort by</span>
            <select value={f.sort} onChange={(e) => f.setSort(e.target.value as SortKey)} className="min-h-11 appearance-none bg-transparent pr-6 font-medium focus:outline-none focus-visible:outline-2">
              {sortOptions.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
            <ChevronDown size={15} strokeWidth={1.6} className="pointer-events-none absolute right-0" />
          </label>
        </div>
      </div>

      <div className="grid gap-x-10 pt-6 lg:grid-cols-[13.5rem_minmax(0,1fr)] lg:pt-8 2xl:gap-x-14">
        <aside aria-label="Filters" className="no-scrollbar sticky top-36 hidden max-h-[calc(100dvh-10rem)] self-start overflow-y-auto pb-6 lg:block"><FilterPanel f={f} /></aside>
        <div className="min-w-0">
          {f.active > 0 && (
            <ul className="mb-6 flex flex-wrap items-center gap-2" aria-label="Active filters">
              {chips.map((c) => <Chip key={c.key + c.value} onRemove={() => f.toggle(c.key, c.value)}>{c.value}</Chip>)}
              {(minPrice !== undefined || maxPrice !== undefined) && <Chip onRemove={() => f.setPrice(null)}>{`${money(minPrice ?? 0)} to ${money(maxPrice ?? 0)}`.replaceAll('.00', '')}</Chip>}
              {f.filters.inStock && <Chip onRemove={() => f.setStock(false)}>In stock</Chip>}
              <li><button type="button" onClick={f.clear} className="link-drawn min-h-9 px-1 text-sm">Clear all</button></li>
            </ul>
          )}
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={signature} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }}>
              {f.results.length
                ? <ProductGrid products={f.results.slice(0, shown)} priorityCount={4} />
                : <EmptyState title="Nothing matches yet" text="No pieces fit all of those filters together. Remove one or two and look again."><Button onClick={f.clear}>Clear filters</Button></EmptyState>}
            </motion.div>
          </AnimatePresence>
          {f.results.length > 0 && (
            <div className="mt-14 flex flex-col items-center gap-5">
              <p className="text-sm text-soft">Showing {Math.min(shown, f.results.length)} of {f.results.length}</p>
              {shown < f.results.length && <Button variant="outline" onClick={() => setShown((n) => n + PAGE)}>Show more</Button>}
            </div>
          )}
        </div>
      </div>
      <FilterDrawer f={f} open={sheet} onClose={() => setSheet(false)} />
    </div>
  );
}

function Chip({ children, onRemove }: { children: ReactNode; onRemove: () => void }) {
  return <li><button type="button" onClick={onRemove} className={cn('flex min-h-9 items-center gap-2 bg-ivory px-3 text-sm transition-colors hover:bg-beige')}><span className="sr-only">Remove filter </span>{children}<X size={13} strokeWidth={1.7} /></button></li>;
}
