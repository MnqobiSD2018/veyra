import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { cn } from '@/utils/cn';

type Variant = 'primary' | 'outline' | 'light' | 'ghost-light';

const base =
  'group/btn caps relative isolate inline-flex min-h-12 items-center justify-center gap-2.5 overflow-hidden px-7 py-3 text-center select-none ' +
  'transition-[color,border-color,transform,background-color] duration-400 ease-veyra active:scale-[0.985] ' +
  // The fill rises from the bottom edge on hover.
  'before:absolute before:inset-0 before:-z-10 before:origin-bottom before:scale-y-0 before:transition-transform before:duration-500 before:ease-veyra hover:before:scale-y-100 ' +
  'disabled:pointer-events-none';

const variants: Record<Variant, string> = {
  primary: 'bg-ink text-paper before:bg-champagne hover:text-ink disabled:bg-line disabled:text-soft',
  outline: 'border border-ink text-ink before:bg-ink hover:text-paper disabled:border-line disabled:text-muted',
  light: 'bg-paper text-ink before:bg-champagne',
  'ghost-light': 'border border-paper/70 text-paper before:bg-paper hover:text-ink',
};

export const buttonClass = (variant: Variant = 'primary', className?: string) => cn(base, variants[variant], className);

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> { variant?: Variant; to?: string; children: ReactNode }

export function Button({ variant = 'primary', to, className, children, type = 'button', ...rest }: Props) {
  if (to) return <Link to={to} className={buttonClass(variant, className)} onClick={rest.onClick as never}>{children}</Link>;
  return <button type={type} className={buttonClass(variant, className)} {...rest}>{children}</button>;
}
