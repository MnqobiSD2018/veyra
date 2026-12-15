import { useState, type FormEvent } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { PasswordField } from '@/components/common/PasswordField';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { isEmail, isPhone } from '@/utils/validation';
import { PanelHead } from './PanelHead';

const FIELDS = ['firstName', 'lastName', 'email', 'phone', 'currentPassword'] as const;
type Name = (typeof FIELDS)[number];

export function Profile() {
  useTitle('Profile');
  const { user, updateProfile } = useAuth();
  const { toast } = useToast();
  const [f, setF] = useState({ firstName: user!.firstName, lastName: user!.lastName, email: user!.email, phone: user!.phone, currentPassword: '' });
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState<{ fields: Partial<Record<Name, string>>; form?: string }>({ fields: {} });
  const emailChanging = f.email.trim().toLowerCase() !== user!.email;
  const needsPassword = emailChanging && user!.hasPassword;

  const check = (): Partial<Record<Name, string>> => ({
    firstName: f.firstName.trim() ? undefined : 'Enter your first name.',
    email: isEmail(f.email) ? undefined : 'Enter an email address like name@example.com.',
    phone: !f.phone || isPhone(f.phone) ? undefined : 'Enter a mobile number such as 077 123 4567, or an international number starting with +.',
    currentPassword: !needsPassword || f.currentPassword ? undefined : 'Enter your current password to change your email.',
  });
  const local = tried ? check() : {};
  const err = (k: Name) => local[k] ?? server.fields[k];
  const set = (k: Name) => (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value }));

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setServer({ fields: {} });
    if (Object.values(check()).some(Boolean)) return focusFirstError(form);
    setBusy(true);
    try {
      const { currentPassword, ...rest } = f;
      const next = await updateProfile(needsPassword ? { ...rest, currentPassword } : rest);
      setF((c) => ({ ...c, email: next.email, phone: next.phone, currentPassword: '' }));
      setTried(false);
      toast(emailChanging ? `Profile saved. Check ${next.email} to confirm your new address.` : 'Profile saved.');
    } catch (error) {
      setServer(apiErrors(error, FIELDS));
      focusFirstError(form);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <PanelHead title="Profile" text="Used to fill in your details at checkout." />
      <form onSubmit={submit} noValidate className="grid max-w-2xl gap-4 sm:grid-cols-2">
        {server.form && <FormAlert className="sm:col-span-2">{server.form}</FormAlert>}
        <Field label="First name" value={f.firstName} onChange={set('firstName')} error={err('firstName')} autoComplete="given-name" />
        <Field label="Last name" optional value={f.lastName} onChange={set('lastName')} error={err('lastName')} autoComplete="family-name" />
        <Field label="Email" type="email" value={f.email} onChange={set('email')} error={err('email')} autoComplete="email" hint={emailChanging ? 'We’ll send a link to confirm the new address.' : undefined} />
        <Field label="Mobile number" optional type="tel" value={f.phone} onChange={set('phone')} error={err('phone')} placeholder="077 123 4567" autoComplete="tel" />
        {needsPassword && <PasswordField label="Current password" autoComplete="current-password" value={f.currentPassword} onChange={set('currentPassword')} error={err('currentPassword')} className="sm:col-span-2" />}
        <div className="pt-2 sm:col-span-2"><Button type="submit" disabled={busy}>{busy ? 'Saving' : 'Save profile'}</Button></div>
      </form>
    </>
  );
}
