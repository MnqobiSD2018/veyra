import { Suspense, useEffect, useState } from 'react';
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router-dom';
import { LogOut, Menu } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { Logo } from '@/components/common/Logo';
import { NotificationBell } from '@/components/layout/NotificationBell';
import { Drawer } from '@/components/common/Drawer';
import { CAN } from '@/services/pos';
import { cn } from '@/utils/cn';

const ROLE: Record<string, string> = { owner: 'Owner', manager: 'Manager', cashier: 'Cashier', inventory_assistant: 'Inventory assistant' };

interface NavItem { to: string; label: string; need: string; end?: boolean }
/** The seller's sidebar (Parts 5 and 32), grouped. Each person sees only what their role allows. */
const groups: { title: string; items: NavItem[] }[] = [
  { title: 'Store', items: [
    { to: '/seller/overview', label: 'Overview', need: CAN.stock },
    { to: '/seller/analytics', label: 'Sales analytics', need: CAN.finance },
    { to: '/seller/earnings', label: 'Earnings', need: CAN.finance },
    { to: '/seller/payouts', label: 'Settlements and payouts', need: CAN.finance },
  ] },
  { title: 'Products', items: [
    { to: '/seller/listings', label: 'My products', need: CAN.products },
    { to: '/seller/products', label: 'Photos', need: CAN.products },
    { to: '/seller/pos/stock', label: 'Inventory', need: CAN.stock },
    { to: '/seller/reviews', label: 'Customer reviews', need: CAN.products },
    { to: '/seller/promotions', label: 'Promotions', need: CAN.products },
    { to: '/seller/deals', label: '$2 Edit', need: CAN.deals },
  ] },
  { title: 'Selling', items: [
    { to: '/seller/orders', label: 'Online orders', need: CAN.orders },
    { to: '/seller/pos', label: 'POS: sell', end: true, need: CAN.sell },
    { to: '/seller/pos/sales', label: 'POS transactions', need: CAN.sell },
    { to: '/seller/pos/today', label: 'Takings', need: CAN.reports },
  ] },
  { title: 'Team and settings', items: [
    { to: '/seller/pos/staff', label: 'Store staff', need: CAN.staff },
    { to: '/seller/settings', label: 'Store settings', need: CAN.settings },
    { to: '/seller/notifications', label: 'Notifications', need: '' },
    { to: '/seller/support', label: 'Support', need: '' },
  ] },
];
const links = groups.flatMap((g) => g.items);

/** The store area (till, online orders, payouts) has its own plain frame: no storefront header, so nothing distracts at the counter. */
export function PosLayout() {
  const { user, ready, logout } = useAuth();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  useEffect(() => setMenu(false), [pathname]);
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
  const page = [...links].filter((l) => !l.end).sort((a, b) => b.to.length - a.to.length).find((l) => pathname.startsWith(l.to))
    ?? links.find((l) => l.end && pathname.replace(/\/$/, '') === l.to) ?? null;
  if ((page && !can(page.need)) || pathname.replace(/\/$/, '') === '/seller') return <Navigate to={allowed[0]?.to ?? '/'} replace />;
  const nav = (
    <nav aria-label="Store" className="space-y-6 text-sm">
      {groups.map((g) => {
        const items = g.items.filter((l) => can(l.need));
        if (!items.length) return null;
        return (
          <div key={g.title}>
            <p className="caps px-3 text-[0.65rem] text-soft">{g.title}</p>
            <ul className="mt-2 space-y-0.5">
              {items.map((l) => (
                <li key={l.to}><NavLink to={l.to} end={l.end} className={({ isActive }) => cn('block px-3 py-2 transition-colors', isActive ? 'bg-ink text-paper' : 'hover:bg-ivory')}>{l.label}</NavLink></li>
              ))}
            </ul>
          </div>
        );
      })}
      <div className="border-t border-line pt-4"><Link to="/account/settings" className="block px-3 py-2 hover:bg-ivory">Account settings</Link><Link to="/" className="block px-3 py-2 hover:bg-ivory">Back to the shop</Link></div>
    </nav>
  );
  return (
    <div className="flex min-h-dvh flex-col bg-paper">
      <header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur print:hidden">
        <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
          <button type="button" onClick={() => setMenu(true)} aria-label="Open the store menu" className="-ml-2 grid size-10 place-items-center hover:bg-ivory lg:hidden"><Menu size={20} strokeWidth={1.5} /></button>
          <Link to="/seller" aria-label="Store home"><Logo className="h-4" /></Link>
          <span className="hidden min-w-0 truncate border-l border-line pl-4 text-sm sm:block"><span className="font-medium">{user.store.name}</span><span className="text-soft"> · {ROLE[user.store.role]}</span></span>
          <span className="ml-auto" />
          {can(CAN.sell) && <NavLink to="/seller/pos" end className={({ isActive }) => cn('caps hidden px-3 py-2 text-[0.7rem] sm:block', isActive ? 'bg-ink text-paper' : 'border border-line hover:border-ink')}>Open the till</NavLink>}
          <NotificationBell to="/seller/notifications" className="size-10 shrink-0" />
          <span className="hidden text-sm text-soft md:block">{user.firstName || user.email}</span>
          <button type="button" onClick={() => void logout()} aria-label="Sign out" className="grid size-10 place-items-center hover:bg-ivory"><LogOut size={18} strokeWidth={1.5} /></button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="sticky top-14 hidden h-[calc(100dvh-3.5rem)] w-60 shrink-0 overflow-y-auto border-r border-line px-3 py-6 lg:block print:hidden">{nav}</aside>
        <main className="flex min-h-0 min-w-0 flex-1 flex-col"><Suspense fallback={<div className="skeleton m-6 h-64" />}><Outlet /></Suspense></main>
      </div>
      <Drawer open={menu} onClose={() => setMenu(false)} label="Store menu" side="left" header={<p className="font-medium">{user.store.name}<span className="block text-sm font-normal text-soft">{ROLE[user.store.role]}</span></p>}>
        <div className="px-3 py-4">{nav}</div>
      </Drawer>
    </div>
  );
}
