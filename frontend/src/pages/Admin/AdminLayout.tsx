import { Suspense, useEffect, useState } from 'react';
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router-dom';
import { LogOut, Menu } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { Logo } from '@/components/common/Logo';
import { Drawer } from '@/components/common/Drawer';
import { NotificationBell } from '@/components/layout/NotificationBell';
import { cn } from '@/utils/cn';

/** Capabilities, as the server names them (apps/accounts/roles.py). */
export const CAP = {
  dashboard: 'dashboard.view', sellers: 'sellers.manage', products: 'products.moderate', images: 'images.moderate', pricing: 'pricing.manage',
  categories: 'categories.manage', inventoryView: 'inventory.view', inventoryManage: 'inventory.manage', ordersView: 'orders.view',
  ordersManage: 'orders.manage', refunds: 'refunds.process', payments: 'payments.verify', delivery: 'delivery.manage', finance: 'finance.view',
  payouts: 'payouts.manage', customers: 'customers.view', restrict: 'customers.restrict', promotions: 'promotions.manage', deals: 'deals.manage',
  reviews: 'reviews.moderate', content: 'content.manage', support: 'support.handle', reports: 'reports.view', pos: 'pos.overview',
  staff: 'staff.manage', settings: 'settings.manage', audit: 'audit.view',
} as const;

/** Tabs of the Reports and analytics section. */
export const REPORT_NAV = [
  { to: '/admin/reports', label: 'Analytics' },
  { to: '/admin/reports/exports', label: 'Reports and exports' },
  { to: '/admin/reports/pos', label: 'In-store (POS)' },
];

interface Item { to: string; label: string; any: string[]; children?: Item[] }
/** The 17 sections of Part 4, with the pages they hold. Each person sees what their roles allow. */
const SECTIONS: Item[] = [
  { to: '/admin/overview', label: 'Overview', any: [CAP.dashboard] },
  { to: '/admin/sellers', label: 'Seller management', any: [CAP.sellers] },
  { to: '/admin/products', label: 'Product management', any: [CAP.products, CAP.reviews], children: [
    { to: '/admin/pricing', label: 'Pricing approvals', any: [CAP.pricing] },
  ] },
  { to: '/admin/images', label: 'Image moderation', any: [CAP.images] },
  { to: '/admin/orders', label: 'Order management', any: [CAP.ordersView], children: [
    { to: '/admin/fulfilment', label: 'Fulfilment monitor', any: [CAP.ordersView] },
  ] },
  { to: '/admin/finance', label: 'Payments and finance', any: [CAP.finance, CAP.payments, CAP.payouts, CAP.refunds] },
  { to: '/admin/customers', label: 'Customer management', any: [CAP.customers] },
  { to: '/admin/promotions', label: 'Promotions and campaigns', any: [CAP.promotions] },
  { to: '/admin/deals', label: '$2 Edit', any: [CAP.deals] },
  { to: '/admin/categories', label: 'Categories and attributes', any: [CAP.categories] },
  { to: '/admin/inventory', label: 'Inventory', any: [CAP.inventoryView] },
  { to: '/admin/support', label: 'Support and disputes', any: [CAP.support] },
  { to: '/admin/reports', label: 'Reports and analytics', any: [CAP.reports, CAP.pos] },
  { to: '/admin/content', label: 'Website content', any: [CAP.content] },
  { to: '/admin/staff', label: 'Staff management', any: [CAP.staff] },
  { to: '/admin/settings', label: 'System settings', any: [CAP.settings, CAP.delivery] },
  { to: '/admin/audit', label: 'Security and audit logs', any: [CAP.audit] },
];
const ALL = SECTIONS.flatMap((s) => [s, ...(s.children ?? [])]);

const ROLE_LABEL: Record<string, string> = {
  super_admin: 'Super Admin', admin_staff: 'Admin Staff', product_moderator: 'Product Moderator', finance_admin: 'Finance Administrator',
  order_manager: 'Order Manager', support_agent: 'Customer Support', marketing_manager: 'Marketing Manager',
};

export function useCan() {
  const { user } = useAuth();
  return (...caps: string[]) => !!user && caps.some((c) => user.capabilities.includes(c));
}

export function AdminLayout() {
  const { user, ready, logout } = useAuth();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  useEffect(() => setMenu(false), [pathname]);
  useEffect(() => {
    const page = [...ALL].sort((a, b) => b.to.length - a.to.length).find((i) => pathname.startsWith(i.to));
    if (page) document.title = `${page.label} | VEYRA admin`;
  }, [pathname]);
  if (!ready) return <div className="grid min-h-dvh place-items-center" aria-busy="true"><div className="skeleton h-10 w-48" /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: pathname }} />;
  if (user.accountType !== 'staff' || !user.capabilities.includes(CAP.dashboard)) {
    return (
      <div className="grid min-h-dvh place-items-center bg-ivory p-6 text-center">
        <div className="max-w-md"><Logo className="mx-auto h-5" /><h1 className="display mt-10 text-4xl">This area is for VEYRA staff</h1>
          <p className="mt-3 text-soft">You’re signed in as {user.email}, which isn’t a staff account.</p>
          <p className="mt-8"><Link to="/" className="link-drawn">Back to the shop</Link></p></div>
      </div>
    );
  }
  const can = (i: Item) => i.any.some((c) => user.capabilities.includes(c));
  const here = [...ALL].sort((a, b) => b.to.length - a.to.length).find((i) => pathname.startsWith(i.to));
  const first = ALL.find(can);
  if (pathname.replace(/\/$/, '') === '/admin' || (here && !can(here))) return <Navigate to={first?.to ?? '/'} replace />;
  const roles = user.staffRoles.map((r) => ROLE_LABEL[r] ?? r).join(', ') || 'Staff';

  const nav = (
    <nav aria-label="Admin" className="text-sm">
      <ul className="space-y-0.5">
        {SECTIONS.map((s) => {
          const children = (s.children ?? []).filter(can);
          if (!can(s) && !children.length) return null;
          const link = (i: Item, child = false) => (
            <NavLink to={i.to} className={({ isActive }) => cn('block py-2 pr-3 transition-colors', child ? 'pl-7 text-[0.8125rem]' : 'pl-3',
              isActive ? 'bg-ink text-paper' : 'hover:bg-ivory')}>{i.label}</NavLink>);
          return (
            <li key={s.to}>
              {can(s) ? link(s) : <span className="block px-3 py-2 text-soft">{s.label}</span>}
              {children.length > 0 && <ul className="space-y-0.5">{children.map((c) => <li key={c.to}>{link(c, true)}</li>)}</ul>}
            </li>
          );
        })}
      </ul>
      <div className="mt-6 border-t border-line pt-4">
        <Link to="/admin/notifications" className="block px-3 py-2 hover:bg-ivory">Notifications</Link>
        <Link to="/account/settings" className="block px-3 py-2 hover:bg-ivory">Account settings</Link>
        <Link to="/" className="block px-3 py-2 hover:bg-ivory">Back to the shop</Link>
      </div>
    </nav>
  );
  return (
    <div className="flex min-h-dvh flex-col bg-paper">
      <header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur print:hidden">
        <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
          <button type="button" onClick={() => setMenu(true)} aria-label="Open the admin menu" className="-ml-2 grid size-10 place-items-center hover:bg-ivory lg:hidden"><Menu size={20} strokeWidth={1.5} /></button>
          <Link to="/admin" aria-label="Admin home"><Logo className="h-4" /></Link>
          <span className="caps hidden border-l border-line pl-4 text-[0.7rem] sm:block">Admin</span>
          <span className="ml-auto" />
          <NotificationBell to="/admin/notifications" className="size-10 shrink-0" />
          <span className="hidden min-w-0 truncate text-sm md:block"><span>{user.firstName || user.email}</span><span className="text-soft"> · {roles}</span></span>
          <button type="button" onClick={() => void logout()} aria-label="Sign out" className="grid size-10 place-items-center hover:bg-ivory"><LogOut size={18} strokeWidth={1.5} /></button>
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="sticky top-14 hidden h-[calc(100dvh-3.5rem)] w-64 shrink-0 overflow-y-auto border-r border-line px-3 py-6 lg:block print:hidden">{nav}</aside>
        <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 sm:py-8">
          <Suspense fallback={<div className="skeleton h-64" />}><Outlet /></Suspense>
        </main>
      </div>
      <Drawer open={menu} onClose={() => setMenu(false)} label="Admin menu" side="left" header={<p className="font-medium">VEYRA admin<span className="block text-sm font-normal text-soft">{roles}</span></p>}>
        <div className="px-3 py-4">{nav}</div>
      </Drawer>
    </div>
  );
}
