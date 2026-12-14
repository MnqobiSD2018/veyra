import { useState, type FormEvent } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { focusFirstError } from '@/utils/scroll';
import { isEmail, isZimPhone } from '@/utils/validation';
import { PanelHead } from './PanelHead';

export function Profile() {
  useTitle('Profile');
  const { user, updateUser } = useAuth();
  const { toast } = useToast();
  const [f, setF] = useState(user!);
  const [tried, setTried] = useState(false);
  const check = () => ({
    firstName: f.firstName.trim() ? undefined : 'Enter your first name.',
    email: isEmail(f.email) ? undefined : 'Enter an email address like name@example.com.',
    phone: !f.phone || isZimPhone(f.phone) ? undefined : 'Enter a Zimbabwean mobile number, such as 077 123 4567.',
  });
  const errors: Partial<ReturnType<typeof check>> = tried ? check() : {};
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value }));
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (Object.values(check()).some(Boolean)) return focusFirstError(e.currentTarget);
    updateUser(f);
    toast('Profile saved.');
  };
  return (
    <>
      <PanelHead title="Profile" text="Used to fill in your details at checkout." />
      <form onSubmit={submit} noValidate className="grid max-w-2xl gap-4 sm:grid-cols-2">
        <Field label="First name" value={f.firstName} onChange={set('firstName')} error={errors.firstName} autoComplete="given-name" />
        <Field label="Last name" optional value={f.lastName} onChange={set('lastName')} autoComplete="family-name" />
        <Field label="Email" type="email" value={f.email} onChange={set('email')} error={errors.email} autoComplete="email" />
        <Field label="Phone number" optional type="tel" value={f.phone} onChange={set('phone')} error={errors.phone} placeholder="077 123 4567" autoComplete="tel" />
        <div className="pt-2 sm:col-span-2"><Button type="submit">Save profile</Button></div>
      </form>
    </>
  );
}
