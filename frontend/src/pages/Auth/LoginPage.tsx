import { useCallback, useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Checkbox } from '@/components/common/Checkbox';
import { Field } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { GoogleButton } from '@/components/common/GoogleButton';
import { PasswordField } from '@/components/common/PasswordField';
import { focusFirstError } from '@/utils/scroll';
import { apiErrors } from '@/utils/forms';
import { isEmail } from '@/utils/validation';
import { returnPath } from '@/utils/returnPath';
import { AuthShell } from './AuthShell';

export default function LoginPage() {
  useTitle('Log in');
  const { user, login } = useAuth();
  const location = useLocation();
  const from = returnPath(location.state);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(true);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string>();
  const onGoogleError = useCallback((m: string) => setFormError(m), []);
  // Only redirect while this is the current page: during its exit animation it already sees the next location.
  // Sellers and their store staff go to the till unless they were on their way somewhere.
  const target = user?.store && !(location.state as { from?: string } | null)?.from ? '/seller/pos' : from;
  if (user && location.pathname === '/login') return <Navigate to={target} replace />;

  const errors = tried ? { email: isEmail(email) ? undefined : 'Enter an email address like name@example.com.', password: password ? undefined : 'Enter your password.' } : {};
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setFormError(undefined);
    if (!isEmail(email) || !password) return focusFirstError(form);
    setBusy(true);
    try {
      await login(email.trim(), password, remember);
      // The redirect above runs once the signed-in user arrives, and picks the till for store people.
    } catch (err) {
      setFormError(apiErrors(err, []).form);
      setBusy(false);
    }
  };
  return (
    <AuthShell title="Welcome back" intro="Log in to see your orders, addresses and saved pieces.">
      <GoogleButton context="signin" onError={onGoogleError} />
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        {formError && <FormAlert>{formError}</FormAlert>}
        <Field label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <PasswordField label="Password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Checkbox checked={remember} onChange={setRemember}>Keep me signed in</Checkbox>
          <Link to="/forgot-password" state={{ email }} className="link-drawn text-sm">Forgotten your password?</Link>
        </div>
        <Button type="submit" disabled={busy} className="w-full">{busy ? 'Logging in' : 'Log in'}</Button>
      </form>
      <p className="mt-6">New to VEYRA? <Link to="/register" state={{ from }} className="link-drawn font-medium">Create an account</Link></p>
    </AuthShell>
  );
}
