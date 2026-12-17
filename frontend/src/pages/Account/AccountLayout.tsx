import { Suspense, useState } from 'react';
import { Navigate, NavLink, useLocation, useOutlet } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { authService } from '@/services/auth';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

const links = [
  { to: '/account', label: 'Overview', end: true }, { to: '/account/orders', label: 'Orders' }, { to: '/account/wishlist', label: 'Wishlist' },
  { to: '/account/notifications', label: 'Notifications' }, { to: '/account/support', label: 'Support' },
  { to: '/account/addresses', label: 'Addresses' }, { to: '/account/profile', label: 'Profile' }, { to: '/account/settings', label: 'Settings' },
];

export function AccountLayout() {
  const { user, ready, logout } = useAuth();
  const { toast } = useToast();
  const { pathname } = useLocation();
  const outlet = useOutlet();
  const [resent, setResent] = useState<'idle' | 'sending' | 'sent'>('idle');
  if (!ready) return <div className="shell pt-8 pb-24 lg:pt-14" aria-busy="true"><div className="skeleton h-16 max-w-md" /><div className="skeleton mt-12 h-64" /></div>;
  // While this page animates out it can already see the next location; only redirect from account pages.
  if (!user) return pathname.startsWith('/account') ? <Navigate to="/login" replace state={{ from: pathname }} /> : null;
  const nav = [...links, ...(user.store ? [{ to: '/seller/pos', label: 'Store till' }] : []),
    ...(user.capabilities.includes('dashboard.view') ? [{ to: '/admin', label: 'Admin dashboard' }] : [])];
  const resend = () => {
    setResent('sending');
    authService.resendVerification().then(
      () => { setResent('sent'); toast(`We’ve sent a new link to ${user.email}.`); },
      (e: Error) => { setResent('idle'); toast(e.message); },
    );
  };
  return (
    <div className="shell pt-8 pb-24 lg:pt-14">
      <div className="flex items-end justify-between gap-4">
        <h1 className="display text-[clamp(2.2rem,5.5vw,4.5rem)] break-words">Hello, {user.firstName}</h1>
        <button type="button" onClick={() => { logout().then(() => toast('You are logged out.')); }} className="link-drawn mb-2 min-h-9 shrink-0 text-sm">Log out</button>
      </div>
      {!user.emailVerified && (
        <div role="status" className="mt-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 bg-ivory px-5 py-4 text-sm">
          <p>Please confirm your email address. We sent a link to <strong className="font-medium">{user.email}</strong>.</p>
          <button type="button" onClick={resend} disabled={resent !== 'idle'} className="link-drawn min-h-9 font-medium disabled:opacity-60">{resent === 'sent' ? 'Link sent' : resent === 'sending' ? 'Sending' : 'Send a new link'}</button>
        </div>
      )}
      <div className="mt-6 grid gap-8 lg:mt-12 lg:grid-cols-[12rem_minmax(0,1fr)] lg:gap-16 xl:gap-24">
        <nav aria-label="Account" className="no-scrollbar -mx-[clamp(1rem,4vw,3.5rem)] overflow-x-auto border-b border-line px-[clamp(1rem,4vw,3.5rem)] lg:mx-0 lg:border-0 lg:px-0">
          <ul className="flex gap-6 lg:sticky lg:top-28 lg:flex-col lg:gap-0">
            {nav.map((l) => (
              <li key={l.to}>
                <NavLink to={l.to} end={l.end} className={({ isActive }) => cn('relative flex min-h-12 items-center whitespace-nowrap transition-colors lg:min-h-11', isActive ? 'font-medium' : 'text-soft hover:text-ink')}>
                  {({ isActive }) => <>{l.label}{isActive && <motion.span layoutId="account-tab" className="absolute inset-x-0 bottom-0 h-[2px] bg-ink lg:inset-y-3 lg:right-auto lg:-left-4 lg:h-auto lg:w-[2px]" transition={{ duration: 0.4, ease: EASE }} />}</>}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <motion.div key={pathname} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE }} className="min-w-0"><Suspense fallback={<div className="skeleton h-64" />}>{outlet}</Suspense></motion.div>
      </div>
    </div>
  );
}
