import { AlertCircle, CheckCircle2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

/** A message about the whole form (wrong password, link expired, email sent). Announced to screen readers. */
export function FormAlert({ tone = 'error', children, className }: { tone?: 'error' | 'success'; children: ReactNode; className?: string }) {
  const Icon = tone === 'error' ? AlertCircle : CheckCircle2;
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={cn('flex gap-3 border-l-2 p-4 text-sm', tone === 'error' ? 'border-sale bg-sale/5' : 'border-ink bg-ivory', className)}>
      <Icon size={18} strokeWidth={1.5} className={cn('mt-px shrink-0', tone === 'error' ? 'text-sale' : 'text-ink')} />
      <div>{children}</div>
    </div>
  );
}
