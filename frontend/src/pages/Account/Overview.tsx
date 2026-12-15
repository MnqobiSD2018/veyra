import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useWishlist } from '@/context/WishlistContext';
import { getOrders } from '@/services/orders';
import { useTitle } from '@/hooks/useTitle';
import { OrderTimeline } from '@/components/common/OrderTimeline';
import { Photo } from '@/components/common/Photo';
import { formatDate } from '@/utils/format';

export function Overview() {
  useTitle('My account');
  const { addresses } = useAuth();
  const { items } = useWishlist();
  const active = getOrders().find((o) => o.stage !== 'delivered');
  const home = addresses.find((a) => a.isDefault) ?? addresses[0];
  return (
    <div className="space-y-5">
      {active && (
        <section className="border border-line p-5 sm:p-8">
          <div className="mb-8 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
            <div><h2 className="display text-2xl sm:text-3xl">On its way to you</h2><p className="mt-1 text-soft">Order {active.id}, expected {formatDate(active.estimated)}</p></div>
            <Link to={`/account/orders/${active.id}`} className="link-drawn text-sm font-medium">View order</Link>
          </div>
          <OrderTimeline order={active} />
        </section>
      )}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="flex flex-col bg-ivory p-5 sm:p-7">
          <h2 className="display text-2xl">Wishlist</h2>
          {items.length ? (
            <ul className="mt-4 grid grid-cols-3 gap-2">{items.slice(0, 3).map((p) => <li key={p.id}><Link to={`/product/${p.slug}`} aria-label={p.name} className="relative block aspect-[3/4] overflow-hidden bg-beige"><Photo shot={p.colours[0].images[0]} alt="" ratio="3:4" sizes="140px" maxWidth={360} /></Link></li>)}</ul>
          ) : <p className="mt-2 text-soft">Nothing saved yet. Tap a heart to start.</p>}
          <Link to="/account/wishlist" className="link-drawn mt-5 self-start text-sm font-medium">View wishlist</Link>
        </section>
        <section className="flex flex-col bg-ivory p-5 sm:p-7">
          <h2 className="display text-2xl">Delivery address</h2>
          {home ? <address className="mt-3 not-italic text-soft">{home.fullName}<br />{home.line1}<br />{home.suburb}, {home.city}<br />{home.phone}</address> : <p className="mt-2 text-soft">Save an address and checkout fills itself in.</p>}
          <Link to="/account/addresses" className="link-drawn mt-5 self-start text-sm font-medium">{home ? 'Manage addresses' : 'Add an address'}</Link>
        </section>
      </div>
    </div>
  );
}
