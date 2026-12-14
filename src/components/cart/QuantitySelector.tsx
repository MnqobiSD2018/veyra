import { Minus, Plus } from 'lucide-react';
import { Ticker } from '@/components/common/Ticker';
import { cn } from '@/utils/cn';

interface Props { value: number; max: number; onChange: (n: number) => void; label: string; compact?: boolean }

export function QuantitySelector({ value, max, onChange, label, compact }: Props) {
  const btn = cn('grid place-items-center transition-colors hover:bg-ivory disabled:text-muted/50 disabled:hover:bg-transparent', compact ? 'size-10 sm:size-9' : 'size-12');
  return (
    <div role="group" aria-label={`Quantity, ${label}`} className="inline-flex items-center border border-line">
      <button type="button" className={btn} aria-label="Decrease quantity" disabled={value <= 1} onClick={() => onChange(value - 1)}><Minus size={14} strokeWidth={1.5} /></button>
      <span aria-live="polite" className="w-8 text-center text-sm font-medium"><Ticker value={value} className="w-full" /></span>
      <button type="button" className={btn} aria-label="Increase quantity" disabled={value >= max} onClick={() => onChange(value + 1)}><Plus size={14} strokeWidth={1.5} /></button>
    </div>
  );
}
