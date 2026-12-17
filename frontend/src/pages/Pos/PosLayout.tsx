import { Suspense } from 'react';
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router-dom';
import { LogOut } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { Logo } from '@/components/common/Logo';
import { NotificationBell } from '@/components/layout/NotificationBell';
import { CAN } from '@/services/pos';
import { cn } from '@/utils/cn';

const ROLE: Record<string, string> = { owner: 'Owner', manager: 'Manager', cashier: 'Cashier', inventory_assistant: 'Inventory assistant' };

const links = [
  { to: '/seller/pos', label: 'Sell', end: true, need: CAN.sell },
  { to: '/seller/pos/sales', label: 'Sales', need: CAN.sell },
  { to: '/seller/pos/today', label: 'Takings', need: CAN.reports },
  { to: '/seller/pos/stock', label: 'Stock', need: CAN.stock },
  { to: '/seller/orders', label: 'Orders', need: CAN.orders },
  { to: '/seller/products', label: 'Photos', need: CAN.products },
  { to: '/seller/deals', label: '$2 Edit', need: CAN.deals },
  { to: '/seller/payouts', label: 'Payouts', need: CAN.finance },
  { to: '/seller/pos/staff', label: 'Staff', need: CAN.staff },
  { to: '/seller/support', label: 'Support', need: '' },
];

/** The store area (till, online orders, payouts) has its own plain frame: no storefront header, so nothing distracts at the counter. */
export function PosLayout() {
  const { user, ready, logout } = useAuth();
  const { pathname } = useLocation();
  if (!ready) return <div className="grid min-h-dvh place-items-center" aria-busy="true"><div className="skeleton h-10 w-48" /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: pathname }} />;
  if (!user.store) {
    // Applied but not (or no longer) approved: say where things stand rather than a generic "not for you".
    const s = user.seller;
    const [title, text] = s?.status === 'suspended' ? [`${s.storeName} is suspended`, s.note || 'Your store is closed for now. Reply to our email if you think this is a mistake.']
      : s?.status === 'pending' ? [`${s.storeName} is being reviewed`, 'We check every application by hand and will email you when it’s decided, usually within two working days.']
      : s?.status === 'rejected' ? ['Your application needs changes', s.note]
      : s?.status === 'draft' ? ['Your application isn’t sent yet', 'Finish it and send it, and we’ll review it.']
      : user.accountType === 'store_staff' ? ['This store is closed', 'Your store isn’t open on VEYRA at the moment. Ask the store owner.']
      : ['The store area is for VEYRA sellers', 'Sellers and the staff they add sell online and in their shops here, from one stock.'];
    const apply = user.accountType === 'customer' || (user.accountType === 'seller' && s?.status !== 'suspended');
    return (
      <div className="grid min-h-dvh place-items-center bg-ivory p-6 text-center">
        <div className="max-w-md"><Logo className="mx-auto h-5" /><h1 className="display mt-10 text-4xl">{title}</h1>
          <p className="mt-3 text-soft">{text}</p>
          <p className="mt-8 flex justify-center gap-6">{apply && s?.status !== 'pending' && <Link to="/sell" className="link-drawn">{s ? 'Open your application' : 'Apply to sell'}</Link>}
            <Link to="/" className="link-drawn">Back to the shop</Link></p></div>
      </div>
    );
  }
  const can = (c: string) => !c || user.store!.capabilities.includes(c);
  const allowed = links.filter((l) => can(l.need));
  // A page the role can't use (typed in, or an old link) sends them to the first one they can.
  const page = links.filter((l) => !l.end).find((l) => pathname.startsWith(l.to)) ?? (pathname === '/seller/pos' ? links[0] : null);
  if ((page && !can(page.need)) || pathname.replace(/\/$/, '') === '/seller') return <Navigate to={allowed[0]?.to ?? '/'} replace />;
  return (
    <div className="flex min-h-dvh flex-col bg-paper">
      <header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur print:hidden">
        <div className="flex h-14 items-center gap-4 px-4 sm:px-6">
          <Link to="/seller/pos" aria-label="Till home"><Logo className="h-4" /></Link>
          <span className="hidden min-w-0 truncate border-l border-line pl-4 text-sm sm:block"><span className="font-medium">{user.store.name}</span><span className="text-soft"> · {ROLE[user.store.role]}</span></span>
          <nav aria-label="Store" className="no-scrollbar ml-auto flex min-w-0 items-center gap-1 overflow-x-auto">
            {allowed.map((l) => (
              <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => cn('caps whitespace-nowrap px-3 py-2 text-[0.7rem] transition-colors', isActive ? 'bg-ink text-paper' : 'hover:bg-ivory')}>{l.label}</NavLink>
            ))}
          </nav>
          <NotificationBell to="/seller/notifications" className="size-10 shrink-0" />
          <span className="hidden text-sm text-soft md:block">{user.firstName || user.email}</span>
          <button type="button" onClick={() => void logout()} aria-label="Sign out" className="grid size-10 place-items-center hover:bg-ivory"><LogOut size={18} strokeWidth={1.5} /></button>
        </div>
      </header>
      <main className="flex min-h-0 flex-1 flex-col"><Suspense fallback={<div className="skeleton m-6 h-64" />}><Outlet /></Suspense></main>
    </div>
  );
}
