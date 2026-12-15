import { useEffect, useState, type ReactNode } from 'react';
import { Check } from 'lucide-react';
import type { CatalogueFilters, ListKey } from '@/hooks/useCatalogueFilters';
import { colourHex } from '@/data/products';
import { Accordion } from '@/components/common/Accordion';
import { money } from '@/utils/format';
import { cn } from '@/utils/cn';

/** The filter controls, shared by the desktop sidebar and the mobile sheet. */
export function FilterPanel({ f }: { f: CatalogueFilters }) {
  const { filters, facets, toggle } = f;
  const checks = (key: ListKey, options: string[], picked: string[]) => (
    <ul>{options.map((o) => <li key={o}><CheckRow checked={picked.includes(o)} onChange={() => toggle(key, o)}>{o}</CheckRow></li>)}</ul>
  );
  return (
    <div className="border-t border-line">
      {facets.type.length > 1 && <Accordion title="Category" defaultOpen>{checks('type', facets.type, filters.types)}</Accordion>}
      <Accordion title="Price" defaultOpen><PriceRange f={f} /></Accordion>
      {facets.size.length > 0 && (
        <Accordion title="Size" defaultOpen={filters.sizes.length > 0}>
          <div className="grid grid-cols-4 gap-1.5 pt-1">
            {facets.size.map((s) => {
              const on = filters.sizes.includes(s);
              return <button key={s} type="button" aria-pressed={on} onClick={() => toggle('size', s)} className={cn('min-h-11 border text-[13px] whitespace-nowrap text-ink transition-colors lg:min-h-10', on ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink', s.includes('cm') && 'text-[12px]')}>{s}</button>;
            })}
          </div>
        </Accordion>
      )}
      {facets.colour.length > 1 && (
        <Accordion title="Colour" defaultOpen={filters.colours.length > 0}>
          <ul className="grid grid-cols-2">
            {facets.colour.map((c) => {
              const on = filters.colours.includes(c);
              return (
                <li key={c}>
                  <button type="button" aria-pressed={on} onClick={() => toggle('colour', c)} className="flex min-h-11 w-full items-center gap-2 text-left text-sm hover:text-ink lg:min-h-9">
                    <span className={cn('grid size-6 shrink-0 place-items-center rounded-full border', on ? 'border-ink' : 'border-transparent')}><span className="size-4 rounded-full border border-ink/15" style={{ background: colourHex(c) }} /></span>
                    <span className={cn('truncate', on && 'font-medium text-ink')}>{c}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </Accordion>
      )}
      {facets.brand.length > 1 && <Accordion title="Brand" defaultOpen={filters.brands.length > 0}>{checks('brand', facets.brand, filters.brands)}</Accordion>}
      <Accordion title="Availability" defaultOpen={filters.inStock}><CheckRow checked={filters.inStock} onChange={() => f.setStock(!filters.inStock)}>In stock only</CheckRow></Accordion>
    </div>
  );
}

function CheckRow({ checked, onChange, children }: { checked: boolean; onChange: () => void; children: ReactNode }) {
  return (
    <label className="group/check flex min-h-11 cursor-pointer items-center gap-3 hover:text-ink lg:min-h-9">
      <input type="checkbox" checked={checked} onChange={onChange} className="peer sr-only" />
      <span className={cn('grid size-4.5 shrink-0 place-items-center border transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ink', checked ? 'border-ink bg-ink text-paper' : 'border-champagne group-hover/check:border-ink')}>{checked && <Check size={12} strokeWidth={2.5} />}</span>
      <span className={checked ? 'font-medium text-ink' : undefined}>{children}</span>
    </label>
  );
}

function PriceRange({ f }: { f: CatalogueFilters }) {
  const [lo, hi] = f.facets.price;
  const urlMin = f.filters.minPrice ?? lo;
  const urlMax = f.filters.maxPrice ?? hi;
  const [range, setRange] = useState<[number, number]>([urlMin, urlMax]);
  useEffect(() => setRange([urlMin, urlMax]), [urlMin, urlMax]);
  // Apply on release, so the grid is not refiltered on every pixel of a drag.
  const commit = () => f.setPrice(range[0] <= lo && range[1] >= hi ? null : range);
  const pct = (v: number) => ((v - lo) / (hi - lo || 1)) * 100;
  const shared = { type: 'range', min: lo, max: hi, step: 5, onPointerUp: commit, onKeyUp: commit, onBlur: commit, className: 'range-thumb' } as const;
  return (
    <div className="pt-1">
      <div className="relative h-11 lg:h-8">
        <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
        <span className="absolute top-1/2 -mt-px h-[2px] bg-ink" style={{ left: `${pct(range[0])}%`, right: `${100 - pct(range[1])}%` }} />
        <input {...shared} aria-label="Minimum price" value={range[0]} onChange={(e) => setRange([Math.min(+e.target.value, range[1] - 5), range[1]])} />
        <input {...shared} aria-label="Maximum price" value={range[1]} onChange={(e) => setRange([range[0], Math.max(+e.target.value, range[0] + 5)])} />
      </div>
      <p className="flex justify-between text-sm tabular-nums"><span>{money(range[0]).replace('.00', '')}</span><span>{money(range[1]).replace('.00', '')}</span></p>
    </div>
  );
}
