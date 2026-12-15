import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useTitle } from '@/hooks/useTitle';
import { authService } from '@/services/auth';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { isEmail } from '@/utils/validation';
import { AuthShell } from './AuthShell';

export default function ForgotPasswordPage() {
  useTitle('Reset your password');
  const [email, setEmail] = useState((useLocation().state as { email?: string } | null)?.email ?? '');
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const error = tried && !isEmail(email) ? 'Enter an email address like name@example.com.' : undefined;

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setFormError(undefined);
    if (!isEmail(email)) return focusFirstError(form);
    setBusy(true);
    try {
      await authService.requestPasswordReset(email.trim());
      setSentTo(email.trim());
    } catch (err) {
      setFormError(apiErrors(err, []).form);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Forgotten your password?" intro="Enter your email and we’ll send you a link to choose a new one.">
      {sentTo ? (
        <div className="mt-8 space-y-6">
          <FormAlert tone="success">If an account uses <strong>{sentTo}</strong>, a reset link is on its way. It expires in 3 hours. Check your spam folder if it doesn’t arrive.</FormAlert>
          <Link to="/login" className="link-drawn font-medium">Back to log in</Link>
        </div>
      ) : (
        <>
          <form onSubmit={submit} noValidate className="mt-8 space-y-4">
            {formError && <FormAlert>{formError}</FormAlert>}
            <Field label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={error} />
            <Button type="submit" disabled={busy} className="w-full">{busy ? 'Sending' : 'Send reset link'}</Button>
          </form>
          <p className="mt-6">Remembered it? <Link to="/login" className="link-drawn font-medium">Log in</Link></p>
        </>
      )}
    </AuthShell>
  );
}
