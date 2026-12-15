import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useTitle } from '@/hooks/useTitle';
import { authService } from '@/services/auth';
import { Button } from '@/components/common/Button';
import { FormAlert } from '@/components/common/FormAlert';
import { PasswordField } from '@/components/common/PasswordField';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { AuthShell } from './AuthShell';

const FIELDS = ['password', 'passwordConfirm', 'token'] as const;

export default function ResetPasswordPage() {
  useTitle('Choose a new password');
  const [params] = useSearchParams();
  const uid = params.get('uid') ?? '';
  const token = params.get('token') ?? '';
  const [f, setF] = useState({ password: '', passwordConfirm: '' });
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [server, setServer] = useState<ReturnType<typeof apiErrors<(typeof FIELDS)[number]>>>({ fields: {} });

  const local = tried ? {
    password: f.password.length >= 8 ? undefined : 'Use at least 8 characters.',
    passwordConfirm: f.passwordConfirm === f.password ? undefined : 'The passwords don’t match.',
  } : {};
  const deadLink = !uid || !token ? 'This reset link is incomplete. Please request a new one.' : server.fields.token;

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setServer({ fields: {} });
    if (f.password.length < 8 || f.passwordConfirm !== f.password) return focusFirstError(form);
    setBusy(true);
    try {
      await authService.confirmPasswordReset(uid, token, f.password, f.passwordConfirm);
      setDone(true);
    } catch (err) {
      setServer(apiErrors(err, FIELDS));
      focusFirstError(form);
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <AuthShell title="Password changed" intro="Your new password is ready. For your security, you’ve been signed out everywhere.">
        <Link to="/login" className="mt-8 inline-block"><Button>Log in</Button></Link>
      </AuthShell>
    );
  }
  return (
    <AuthShell title="Choose a new password" intro="Pick something you haven’t used here before.">
      {deadLink ? (
        <div className="mt-8 space-y-6">
          <FormAlert>{deadLink}</FormAlert>
          <Link to="/forgot-password" className="link-drawn font-medium">Request a new link</Link>
        </div>
      ) : (
        <form onSubmit={submit} noValidate className="mt-8 space-y-4">
          {server.form && <FormAlert>{server.form}</FormAlert>}
          <PasswordField label="New password" autoComplete="new-password" meter value={f.password} onChange={(e) => setF((c) => ({ ...c, password: e.target.value }))} error={local.password ?? server.fields.password} hint="At least 8 characters." />
          <PasswordField label="Confirm new password" autoComplete="new-password" value={f.passwordConfirm} onChange={(e) => setF((c) => ({ ...c, passwordConfirm: e.target.value }))} error={local.passwordConfirm ?? server.fields.passwordConfirm} />
          <Button type="submit" disabled={busy} className="w-full">{busy ? 'Saving' : 'Save new password'}</Button>
        </form>
      )}
    </AuthShell>
  );
}
