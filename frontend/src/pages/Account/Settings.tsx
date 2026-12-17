import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useApi } from '@/hooks/useApi';
import { notificationsApi, type Preference } from '@/services/notifications';
import { useTitle } from '@/hooks/useTitle';
import { authService } from '@/services/auth';
import { Button } from '@/components/common/Button';
import { FormAlert } from '@/components/common/FormAlert';
import { PasswordField } from '@/components/common/PasswordField';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { cn } from '@/utils/cn';
import { PanelHead } from './PanelHead';

export function Settings() {
  useTitle('Settings');
  return (
    <>
      <PanelHead title="Settings" text="Your password and the emails you’d like from us." />
      <PasswordSection />
      <EmailSettings />
    </>
  );
}

const GROUPS: { audience: Preference['audience']; title: string }[] = [
  { audience: 'customer', title: 'Shopping' }, { audience: 'seller', title: 'Your store' }, { audience: 'staff', title: 'VEYRA team alerts' },
];

/** Which notifications are also emailed. Everything still appears under Notifications; some emails always go. */
export function EmailSettings() {
  const { toast } = useToast();
  const { data, error } = useApi(notificationsApi.preferences, []);
  const [prefs, setPrefs] = useState<Preference[] | null>(null);
  useEffect(() => { if (data) setPrefs(data); }, [data]);
  const toggle = (p: Preference) => {
    const on = !p.email;
    setPrefs((list) => list?.map((x) => (x.category === p.category ? { ...x, email: on } : x)) ?? null);
    notificationsApi.setPreferences({ [p.category]: on }).then(setPrefs, (e: Error) => {
      setPrefs((list) => list?.map((x) => (x.category === p.category ? { ...x, email: !on } : x)) ?? null);
      toast(e.message);
    });
  };
  return (
    <section id="notifications" className="mt-14 max-w-2xl scroll-mt-28">
      <h3 className="display text-2xl">Emails</h3>
      <p className="mt-2 mb-4 text-sm text-soft">Everything also appears under <Link to="/account/notifications" className="link-drawn">Notifications</Link>. Emails about payments, your account and anything you’ve asked us always go.</p>
      {error && <FormAlert>{error.message}</FormAlert>}
      {!prefs && !error && <div className="skeleton h-48" />}
      {prefs && GROUPS.filter((g) => prefs.some((p) => p.audience === g.audience)).map((g) => (
        <div key={g.audience} className="mt-6 first-of-type:mt-0">
          {prefs.some((p) => p.audience !== 'customer') && <h4 className="caps mb-2 text-soft">{g.title}</h4>}
          <ul className="border-t border-line">
            {prefs.filter((p) => p.audience === g.audience).map((p) => (
              <li key={p.category} className="border-b border-line">
                {p.optional ? (
                  <button type="button" role="switch" aria-checked={p.email} onClick={() => toggle(p)} className="flex w-full items-center justify-between gap-6 py-5 text-left">
                    <span><span className="block font-medium">{p.label}</span><span className="text-sm text-soft">{p.help}</span></span>
                    <span className={cn('flex h-7 w-12 shrink-0 items-center rounded-full p-1 transition-colors duration-300', p.email ? 'justify-end bg-ink' : 'justify-start bg-champagne')}><motion.span layout transition={{ type: 'spring', stiffness: 500, damping: 34 }} className="size-5 rounded-full bg-paper" /></span>
                  </button>
                ) : (
                  <div className="flex items-center justify-between gap-6 py-5">
                    <span><span className="block font-medium">{p.label}</span><span className="text-sm text-soft">{p.help}</span></span>
                    <span className="shrink-0 text-sm text-soft">Always sent</span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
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
