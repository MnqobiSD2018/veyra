import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { focusFirstError } from '@/utils/scroll';
import { isEmail } from '@/utils/validation';
import { AuthShell } from './AuthShell';

export default function RegisterPage() {
  useTitle('Create an account');
  const { user, register } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/account';
  const [f, setF] = useState({ firstName: '', lastName: '', email: '', password: '' });
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={from} replace />;

  const check = () => ({
    firstName: f.firstName.trim() ? undefined : 'Enter your first name.',
    lastName: f.lastName.trim() ? undefined : 'Enter your last name.',
    email: isEmail(f.email) ? undefined : 'Enter an email address like name@example.com.',
    password: f.password.length >= 8 ? undefined : 'Use at least 8 characters.',
  });
  const errors: Partial<ReturnType<typeof check>> = tried ? check() : {};
  const bind = (k: keyof typeof f) => ({ value: f[k], error: errors[k], onChange: (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value })) });
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (Object.values(check()).some(Boolean)) return focusFirstError(e.currentTarget);
    setBusy(true);
    await register({ firstName: f.firstName.trim(), lastName: f.lastName.trim(), email: f.email.trim(), phone: '' }, f.password);
  };
  return (
    <AuthShell title="Create an account" intro="Save addresses, follow orders and keep your wishlist close.">
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2"><Field label="First name" autoComplete="given-name" {...bind('firstName')} /><Field label="Last name" autoComplete="family-name" {...bind('lastName')} /></div>
        <Field label="Email" type="email" autoComplete="email" {...bind('email')} />
        <Field label="Password" type="password" autoComplete="off" hint="At least 8 characters." {...bind('password')} />
        <Button type="submit" disabled={busy} className="w-full">{busy ? 'Creating your account' : 'Create account'}</Button>
      </form>
      <p className="mt-6">Already have an account? <Link to="/login" state={{ from }} className="link-drawn font-medium">Log in</Link></p>
    </AuthShell>
  );
}
