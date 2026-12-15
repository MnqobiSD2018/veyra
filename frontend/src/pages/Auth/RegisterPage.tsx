import { useCallback, useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Checkbox } from '@/components/common/Checkbox';
import { Field } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { GoogleButton } from '@/components/common/GoogleButton';
import { PasswordField, passwordStrength } from '@/components/common/PasswordField';
import { focusFirstError } from '@/utils/scroll';
import { apiErrors } from '@/utils/forms';
import { isEmail, isPhone } from '@/utils/validation';
import { returnPath } from '@/utils/returnPath';
import { AuthShell } from './AuthShell';

const FIELDS = ['firstName', 'lastName', 'email', 'phone', 'password', 'passwordConfirm', 'acceptTerms'] as const;
type FieldName = (typeof FIELDS)[number];

export default function RegisterPage() {
  useTitle('Create an account');
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = returnPath(location.state);
  const [f, setF] = useState({ firstName: '', lastName: '', email: '', phone: '', password: '', passwordConfirm: '' });
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState<{ fields: Partial<Record<FieldName, string>>; form?: string }>({ fields: {} });
  const onGoogleError = useCallback((m: string) => setServer({ fields: {}, form: m }), []);
  // Only redirect while this is the current page: during its exit animation it already sees the next location.
  if (user && location.pathname === '/register') return <Navigate to={from} replace />;

  const check = (): Partial<Record<FieldName, string>> => ({
    firstName: f.firstName.trim() ? undefined : 'Enter your first name.',
    lastName: f.lastName.trim() ? undefined : 'Enter your last name.',
    email: isEmail(f.email) ? undefined : 'Enter an email address like name@example.com.',
    phone: isPhone(f.phone) ? undefined : 'Enter a mobile number such as 077 123 4567, or an international number starting with +.',
    password: f.password.length >= 8 ? undefined : 'Use at least 8 characters.',
    passwordConfirm: f.passwordConfirm === f.password ? undefined : 'The passwords don’t match.',
    acceptTerms: acceptTerms ? undefined : 'Please accept the terms and privacy policy to continue.',
  });
  const local = tried ? check() : {};
  const errors = Object.fromEntries(FIELDS.map((k) => [k, local[k] ?? server.fields[k]])) as Partial<Record<FieldName, string>>;
  const bind = (k: Exclude<FieldName, 'acceptTerms'>) => ({
    value: f[k], error: errors[k],
    onChange: (e: { target: { value: string } }) => {
      setF((c) => ({ ...c, [k]: e.target.value }));
      if (server.fields[k]) setServer((s) => ({ ...s, fields: { ...s.fields, [k]: undefined } }));
    },
  });

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setServer({ fields: {} });
    if (Object.values(check()).some(Boolean)) return focusFirstError(form);
    setBusy(true);
    try {
      await register({ ...f, firstName: f.firstName.trim(), lastName: f.lastName.trim(), email: f.email.trim(), acceptTerms });
      navigate(from, { replace: true, state: { welcome: true } });
    } catch (err) {
      setServer(apiErrors(err, FIELDS));
      setBusy(false);
      focusFirstError(form);
    }
  };
  const weak = f.password && passwordStrength(f.password).score <= 1;
  return (
    <AuthShell title="Create an account" intro="Save addresses, follow orders and keep your wishlist close.">
      <GoogleButton context="signup" onError={onGoogleError} />
      <form onSubmit={submit} noValidate className="mt-8 space-y-4">
        {server.form && <FormAlert>{server.form}</FormAlert>}
        <div className="grid gap-4 sm:grid-cols-2"><Field label="First name" autoComplete="given-name" {...bind('firstName')} /><Field label="Last name" autoComplete="family-name" {...bind('lastName')} /></div>
        <Field label="Email" type="email" autoComplete="email" {...bind('email')} />
        <Field label="Mobile number" type="tel" autoComplete="tel" placeholder="077 123 4567" {...bind('phone')} />
        <PasswordField label="Password" autoComplete="new-password" meter hint={weak ? 'Try a longer phrase, or mix in capitals, numbers and symbols.' : 'At least 8 characters. Avoid common words and number runs.'} {...bind('password')} />
        <PasswordField label="Confirm password" autoComplete="new-password" {...bind('passwordConfirm')} />
        <Checkbox checked={acceptTerms} onChange={(v) => { setAcceptTerms(v); setServer((s) => ({ ...s, fields: { ...s.fields, acceptTerms: undefined } })); }} error={errors.acceptTerms} className="pt-1">
          I agree to VEYRA’s <Link to="/info/terms" target="_blank" className="underline">Terms and Conditions</Link> and <Link to="/info/privacy" target="_blank" className="underline">Privacy Policy</Link>.
        </Checkbox>
        <Button type="submit" disabled={busy} className="w-full">{busy ? 'Creating your account' : 'Create account'}</Button>
      </form>
      <p className="mt-6">Already have an account? <Link to="/login" state={{ from }} className="link-drawn font-medium">Log in</Link></p>
    </AuthShell>
  );
}
