import { useId, useState, type FormEvent } from 'react';
import { ArrowRight, Check } from 'lucide-react';
import { useLocalStorage } from '@/hooks/useLocalStorage';
import { isEmail } from '@/utils/validation';
import { cn } from '@/utils/cn';

/** Prototype sign-up: the address is kept in this browser and sent nowhere. */
export function NewsletterForm({ dark = false, label = 'Email address' }: { dark?: boolean; label?: string }) {
  const id = useId();
  const [saved, setSaved] = useLocalStorage('veyra.newsletter', '');
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) return setError('Enter an email address like name@example.com.');
    setError('');
    setSaved(email.trim());
  };

  if (saved) return <p role="status" className="flex min-h-13 items-center gap-3"><Check size={18} strokeWidth={1.5} className="shrink-0" />Thank you, you’re on the list.</p>;
  return (
    <form onSubmit={submit} noValidate>
      <label htmlFor={id} className="sr-only">{label}</label>
      <div className={cn('flex border-b transition-colors', dark ? 'border-paper/50 focus-within:border-paper' : 'border-ink/40 focus-within:border-ink')}>
        <input id={id} type="email" autoComplete="email" placeholder={label} value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error || undefined} aria-describedby={error ? `${id}-e` : undefined}
          className={cn('h-13 min-w-0 flex-1 bg-transparent text-base outline-none', dark ? 'placeholder:text-paper/70' : 'placeholder:text-soft')} />
        <button type="submit" className="caps group flex min-h-11 items-center gap-2 pl-4">Subscribe<ArrowRight size={16} strokeWidth={1.5} className="transition-transform duration-300 group-hover:translate-x-1" /></button>
      </div>
      {error && <p id={`${id}-e`} role="alert" className="mt-2 text-sm">{error}</p>}
    </form>
  );
}
