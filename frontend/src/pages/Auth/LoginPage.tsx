import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { focusFirstError } from '@/utils/scroll';
import { isEmail } from '@/utils/validation';
import { AuthShell } from './AuthShell';

export default function LoginPage() {
  useTitle('Log in');
  const { user, login } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/account';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={from} replace />;

  const errors = tried ? { email: isEmail(email) ? undefined : 'Enter an email address like name@example.com.', password: password ? undefined : 'Enter a password. Anything will do here.' } : {};
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (!isEmail(email) || !password) return focusFirstError(e.currentTarget);
    setBusy(true);
    await login(email.trim(), password);
  };
  return (
    <AuthShell title="Welcome back" intro="Log in to see your orders, addresses and saved pieces.">
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        <Field label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} />
        <Field label="Password" type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
        <Button type="submit" disabled={busy} className="w-full">{busy ? 'Logging in' : 'Log in'}</Button>
      </form>
      <p className="mt-6">New to VEYRA? <Link to="/register" state={{ from }} className="link-drawn font-medium">Create an account</Link></p>
    </AuthShell>
  );
}
