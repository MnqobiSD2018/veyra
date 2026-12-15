import { useState, type FormEvent } from 'react';
import { motion } from 'framer-motion';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useLocalStorage } from '@/hooks/useLocalStorage';
import { useTitle } from '@/hooks/useTitle';
import { authService } from '@/services/auth';
import { Button } from '@/components/common/Button';
import { FormAlert } from '@/components/common/FormAlert';
import { PasswordField } from '@/components/common/PasswordField';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { cn } from '@/utils/cn';
import { PanelHead } from './PanelHead';

const options = [
  { id: 'orders', title: 'Order updates', text: 'Dispatch and delivery messages.' },
  { id: 'arrivals', title: 'New arrivals', text: 'A short note when something good lands.' },
  { id: 'wishlist', title: 'Wishlist price drops', text: 'When a saved piece goes on sale.' },
];

export function Settings() {
  useTitle('Settings');
  const [prefs, setPrefs] = useLocalStorage<Record<string, boolean>>('veyra.prefs', { orders: true, arrivals: false, wishlist: true });
  return (
    <>
      <PanelHead title="Settings" text="Your password and the messages you’d like from us." />
      <PasswordSection />
      <section className="mt-14 max-w-2xl">
        <h3 className="display text-2xl">Messages</h3>
        <p className="mt-2 mb-4 text-sm text-soft">These choices are kept on this device for now. They’ll move to your account when VEYRA starts sending these messages.</p>
        <ul className="border-t border-line">
          {options.map((o) => {
            const on = !!prefs[o.id];
            return (
              <li key={o.id} className="border-b border-line">
                <button type="button" role="switch" aria-checked={on} onClick={() => setPrefs((p) => ({ ...p, [o.id]: !on }))} className="flex w-full items-center justify-between gap-6 py-5 text-left">
                  <span><span className="block font-medium">{o.title}</span><span className="text-sm text-soft">{o.text}</span></span>
                  <span className={cn('flex h-7 w-12 shrink-0 items-center rounded-full p-1 transition-colors duration-300', on ? 'justify-end bg-ink' : 'justify-start bg-champagne')}><motion.span layout transition={{ type: 'spring', stiffness: 500, damping: 34 }} className="size-5 rounded-full bg-paper" /></span>
                </button>
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}

const FIELDS = ['currentPassword', 'newPassword'] as const;

function PasswordSection() {
  const { user, refreshUser } = useAuth();
  const { toast } = useToast();
  const setting = !user!.hasPassword; // signed up with Google: choose a first password, no current one to give
  const [f, setF] = useState({ currentPassword: '', newPassword: '' });
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState<ReturnType<typeof apiErrors<(typeof FIELDS)[number]>>>({ fields: {} });
  const local = tried ? {
    currentPassword: setting || f.currentPassword ? undefined : 'Enter your current password.',
    newPassword: f.newPassword.length >= 8 ? undefined : 'Use at least 8 characters.',
  } : {};

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setServer({ fields: {} });
    if ((!setting && !f.currentPassword) || f.newPassword.length < 8) return focusFirstError(form);
    setBusy(true);
    try {
      await authService.changePassword(f.currentPassword, f.newPassword);
      setF({ currentPassword: '', newPassword: '' });
      setTried(false);
      if (setting) await refreshUser();
      toast(setting ? 'Password set. You can now also log in with your email.' : 'Password changed. Other devices have been signed out.');
    } catch (error) {
      setServer(apiErrors(error, FIELDS));
      focusFirstError(form);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="max-w-2xl">
      <h3 className="display text-2xl">{setting ? 'Set a password' : 'Change password'}</h3>
      <p className="mt-2 mb-5 text-sm text-soft">{setting ? 'You signed up with Google. Add a password to also log in with your email.' : 'Changing it signs you out on every other device.'}</p>
      <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
        {server.form && <FormAlert className="sm:col-span-2">{server.form}</FormAlert>}
        {!setting && <PasswordField label="Current password" autoComplete="current-password" value={f.currentPassword} onChange={(e) => setF((c) => ({ ...c, currentPassword: e.target.value }))} error={local.currentPassword ?? server.fields.currentPassword} />}
        <PasswordField label="New password" autoComplete="new-password" meter value={f.newPassword} onChange={(e) => setF((c) => ({ ...c, newPassword: e.target.value }))} error={local.newPassword ?? server.fields.newPassword} />
        <div className="sm:col-span-2"><Button type="submit" variant="outline" disabled={busy}>{busy ? 'Saving' : setting ? 'Set password' : 'Change password'}</Button></div>
      </form>
    </section>
  );
}
