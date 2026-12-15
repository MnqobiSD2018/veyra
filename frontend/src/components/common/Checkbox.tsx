import { useId, type ReactNode } from 'react';
import { Check } from 'lucide-react';
import { cn } from '@/utils/cn';

export function Checkbox({ checked, onChange, children, error, className }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode; error?: string; className?: string }) {
  const id = useId();
  return (
    <div className={className}>
      <label className="group/check flex cursor-pointer items-start gap-3">
        <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" aria-invalid={!!error || undefined} aria-describedby={error ? `${id}-err` : undefined} />
        <span className={cn('mt-0.5 grid size-4.5 shrink-0 place-items-center border transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ink', checked ? 'border-ink bg-ink text-paper' : error ? 'border-sale' : 'border-champagne group-hover/check:border-ink')}>{checked && <Check size={12} strokeWidth={2.5} />}</span>
        <span className="text-sm leading-relaxed">{children}</span>
      </label>
      {error && <p id={`${id}-err`} className="mt-1.5 text-sm text-sale">{error}</p>}
    </div>
  );
}
