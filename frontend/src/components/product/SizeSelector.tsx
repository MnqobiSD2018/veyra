import type { Product } from '@/types';
import { cn } from '@/utils/cn';

/** Sizes for one colour: a size can be sold out in black and still available in ivory. */
export function SizeSelector({ product: p, colour, selected, onSelect }: { product: Product; colour: string; selected: string | null; onSelect: (s: string) => void }) {
  return (
    <div role="radiogroup" aria-label="Size" className={cn('grid gap-2', p.group === 'accessories' ? 'grid-cols-4 max-xs:grid-cols-2' : 'grid-cols-5 max-xs:grid-cols-4')}>
      {p.sizes.map((s) => {
        const out = (p.variants.find((v) => v.colour === colour && v.size === s)?.stock ?? 0) <= 0;
        const on = selected === s;
        return (
          <button key={s} type="button" role="radio" aria-checked={on} disabled={out} aria-label={`${s}${out ? ', sold out' : ''}`} onClick={() => onSelect(s)}
            className={cn('relative min-h-12 overflow-hidden border text-sm font-medium whitespace-nowrap transition-colors duration-250',
              on ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink',
              out && 'text-muted hover:border-line after:absolute after:top-1/2 after:left-1/2 after:h-px after:w-[130%] after:-translate-x-1/2 after:-rotate-[38deg] after:bg-line')}>
            {s}
          </button>
        );
      })}
    </div>
  );
}
