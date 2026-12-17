import { useId, useState, type FormEvent } from 'react';
import { ArrowRight, Check } from 'lucide-react';
import { newsletterApi } from '@/services/content';
import { isEmail } from '@/utils/validation';
import { cn } from '@/utils/cn';

/** Newsletter sign-up. Nothing is added until the person confirms from the email we send (double opt-in). */
export function NewsletterForm({ dark = false, label = 'Email address', source = 'footer' }: { dark?: boolean; label?: string; source?: string }) {
  const id = useId();
  const [sent, setSent] = useState('');
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!isEmail(email)) return setError('Enter an email address like name@example.com.');
    setError('');
    setBusy(true);
    newsletterApi.subscribe(email.trim(), source).then(() => setSent(email.trim()), (err: Error) => { setError(err.message); setBusy(false); });
  };

  if (sent) return <p role="status" className="flex min-h-13 items-center gap-3"><Check size={18} strokeWidth={1.5} className="shrink-0" />Nearly there: confirm with the link we’ve sent to {sent}.</p>;
  return (
    <form onSubmit={submit} noValidate>
      <label htmlFor={id} className="sr-only">{label}</label>
      <div className={cn('flex border-b transition-colors', dark ? 'border-paper/50 focus-within:border-paper' : 'border-ink/40 focus-within:border-ink')}>
        <input id={id} type="email" autoComplete="email" placeholder={label} value={email} onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error || undefined} aria-describedby={error ? `${id}-e` : undefined}
          className={cn('h-13 min-w-0 flex-1 bg-transparent text-base outline-none', dark ? 'placeholder:text-paper/70' : 'placeholder:text-soft')} />
        <button type="submit" disabled={busy} className="caps group disabled:opacity-60 flex min-h-11 items-center gap-2 pl-4">Subscribe<ArrowRight size={16} strokeWidth={1.5} className="transition-transform duration-300 group-hover:translate-x-1" /></button>
      </div>
      {error && <p id={`${id}-e`} role="alert" className="mt-2 text-sm">{error}</p>}
    </form>
  );
}
