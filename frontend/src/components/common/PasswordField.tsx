import { useId, useState, type InputHTMLAttributes } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { cn } from '@/utils/cn';

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: string;
  error?: string;
  hint?: string;
  /** Show a strength meter under the field (for new passwords). The server's rules are the final word. */
  meter?: boolean;
}

/** A rough guide only: length and variety. Django's validators decide what is accepted. */
export function passwordStrength(pw: string): { score: 0 | 1 | 2 | 3 | 4; label: string } {
  if (!pw) return { score: 0, label: '' };
  let score = 0;
  if (pw.length >= 8) score++;
  if (pw.length >= 12) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score++;
  if (pw.length < 8 || /^(?:password|12345678|qwerty)/i.test(pw)) score = Math.min(score, 1);
  const s = Math.min(score, 4) as 0 | 1 | 2 | 3 | 4;
  return { score: s, label: ['Too short', 'Weak', 'Fair', 'Good', 'Strong'][s] };
}

export function PasswordField({ label, error, hint, meter, className, value, ...rest }: Props) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const strength = meter ? passwordStrength(String(value ?? '')) : null;
  const note = error ?? hint;
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">{label}</label>
      <div className="relative">
        <input
          id={id}
          type={shown ? 'text' : 'password'}
          value={value}
          aria-invalid={!!error || undefined}
          aria-describedby={note || strength?.label ? `${id}-note` : undefined}
          className={cn('h-12 w-full border bg-paper pr-12 pl-4 text-base transition-colors duration-200 hover:border-ink/50 focus:border-ink focus:ring-1 focus:ring-ink focus:outline-none', error ? 'border-sale' : 'border-line')}
          {...rest}
        />
        <button
          type="button"
          onClick={() => setShown((s) => !s)}
          aria-label={shown ? 'Hide password' : 'Show password'}
          aria-pressed={shown}
          className="absolute inset-y-0 right-0 grid w-12 place-items-center text-soft hover:text-ink"
        >
          {shown ? <EyeOff size={18} strokeWidth={1.5} /> : <Eye size={18} strokeWidth={1.5} />}
        </button>
      </div>
      {strength && strength.score > 0 && (
        <div className="mt-2 flex items-center gap-3" aria-hidden="true">
          <div className="grid flex-1 grid-cols-4 gap-1">
            {[1, 2, 3, 4].map((n) => <span key={n} className={cn('h-1 transition-colors duration-300', n <= strength.score ? (strength.score <= 1 ? 'bg-sale' : strength.score === 2 ? 'bg-champagne' : 'bg-ink') : 'bg-line')} />)}
          </div>
          <span className="w-16 text-right text-xs text-soft">{strength.label}</span>
        </div>
      )}
      <p id={`${id}-note`} className={cn('mt-1.5 text-sm', error ? 'text-sale' : 'text-soft', !note && 'sr-only')}>
        {note ?? (strength?.label ? `Password strength: ${strength.label}` : '')}
      </p>
    </div>
  );
}
