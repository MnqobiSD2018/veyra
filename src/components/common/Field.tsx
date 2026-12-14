import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import { ChevronDown } from 'lucide-react';
import { cn } from '@/utils/cn';

const control = 'w-full border bg-paper px-4 text-base transition-colors duration-200 placeholder:text-muted hover:border-ink/50 focus:border-ink focus:outline-none focus:ring-1 focus:ring-ink';

interface Shell { label: string; error?: string; hint?: string; optional?: boolean; className?: string }

function Wrap({ id, label, error, hint, optional, className, children }: Shell & { id: string; children: ReactNode }) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">{label}{optional && <span className="font-normal text-soft"> (optional)</span>}</label>
      {children}
      {(error || hint) && <p id={`${id}-note`} className={cn('mt-1.5 text-sm', error ? 'text-sale' : 'text-soft')}>{error ?? hint}</p>}
    </div>
  );
}

const aria = (id: string, error?: string, hint?: string) => ({ id, 'aria-invalid': !!error || undefined, 'aria-describedby': error || hint ? `${id}-note` : undefined });

export function Field({ label, error, hint, optional, className, ...rest }: Shell & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return <Wrap {...{ id, label, error, hint, optional, className }}><input {...aria(id, error, hint)} className={cn(control, 'h-12', error ? 'border-sale' : 'border-line')} {...rest} /></Wrap>;
}

export function TextArea({ label, error, hint, optional, className, ...rest }: Shell & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return <Wrap {...{ id, label, error, hint, optional, className }}><textarea rows={3} {...aria(id, error, hint)} className={cn(control, 'py-3', error ? 'border-sale' : 'border-line')} {...rest} /></Wrap>;
}

export function Select({ label, error, hint, optional, className, children, ...rest }: Shell & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <Wrap {...{ id, label, error, hint, optional, className }}>
      <div className="relative">
        <select {...aria(id, error, hint)} className={cn(control, 'h-12 appearance-none pr-10', error ? 'border-sale' : 'border-line')} {...rest}>{children}</select>
        <ChevronDown size={16} strokeWidth={1.5} className="pointer-events-none absolute top-1/2 right-4 -translate-y-1/2" />
      </div>
    </Wrap>
  );
}
