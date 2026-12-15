import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

interface Props { name: string; value: string; checked: boolean; onChange: () => void; title: string; detail: string; aside?: ReactNode; disabled?: boolean }

/** A radio option with room for a description. */
export function ChoiceCard({ name, value, checked, onChange, title, detail, aside, disabled }: Props) {
  return (
    <label className={cn('flex items-center gap-4 border px-4 py-3.5 transition-colors duration-200 has-focus-visible:outline-2 has-focus-visible:outline-offset-2', disabled ? 'cursor-not-allowed border-line text-muted' : 'cursor-pointer hover:border-ink', checked ? 'border-ink bg-ivory' : 'border-line')}>
      <input type="radio" name={name} value={value} checked={checked} onChange={onChange} disabled={disabled} className="sr-only" />
      <span className={cn('grid size-5 shrink-0 place-items-center rounded-full border', checked ? 'border-ink' : 'border-champagne')}><span className={cn('size-2.5 rounded-full bg-ink transition-transform duration-300 ease-veyra', checked ? 'scale-100' : 'scale-0')} /></span>
      <span className="min-w-0 flex-1"><span className="block font-medium">{title}</span><span className={cn('block text-sm', !disabled && 'text-soft')}>{detail}</span></span>
      {aside && <span className="shrink-0 text-sm font-medium">{aside}</span>}
    </label>
  );
}
