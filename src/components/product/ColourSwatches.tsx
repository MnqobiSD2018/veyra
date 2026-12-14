import type { ProductColour } from '@/types';
import { cn } from '@/utils/cn';

interface Props { colours: ProductColour[]; selected: string; onSelect: (name: string) => void; size?: 'sm' | 'lg' }

export function ColourSwatches({ colours, selected, onSelect, size = 'sm' }: Props) {
  const lg = size === 'lg';
  return (
    <ul className={cn('flex flex-wrap', lg ? '-ml-1.5 gap-1' : '-ml-1.5')} aria-label="Colours">
      {colours.map((c) => {
        const on = c.name === selected;
        return (
          <li key={c.name}>
            <button type="button" aria-pressed={on} aria-label={c.name} title={c.name} onClick={() => onSelect(c.name)} className={cn('grid place-items-center', lg ? 'size-11' : 'size-6')}>
              <span className={cn('grid place-items-center rounded-full border transition-colors duration-200', on ? 'border-ink' : 'border-transparent', lg ? 'size-9' : 'size-[17px]')}>
                <span className={cn('rounded-full border border-ink/15', lg ? 'size-7' : 'size-[11px]')} style={{ background: c.hex }} />
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
