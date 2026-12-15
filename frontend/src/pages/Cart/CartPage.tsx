import { AnimatePresence } from 'framer-motion';
import { useCart } from '@/context/CartContext';
import { useTitle } from '@/hooks/useTitle';
import { fetchBestSellers } from '@/services/catalogue';
import { useApi } from '@/hooks/useApi';
import { CartLineItem } from '@/components/cart/CartLineItem';
import { DeliveryMeter } from '@/components/cart/DeliveryMeter';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { SectionHead } from '@/components/common/SectionHead';
import { Ticker } from '@/components/common/Ticker';
import { ProductGrid } from '@/components/product/ProductGrid';
import { money, plural } from '@/utils/format';

export default function CartPage() {
  const { lines, count, subtotal, loading } = useCart();
  useTitle('Shopping bag');
  const { data: popular } = useApi(() => fetchBestSellers(8), []);
  const suggestions = (popular ?? []).filter((p) => !lines.some((l) => l.productId === p.id)).slice(0, 4);
  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <h1 className="display text-[clamp(2.4rem,6vw,4.75rem)]">Your bag</h1>
      {loading && !lines.length ? <div role="status" aria-label="Loading your bag" className="skeleton mt-10 h-40" /> : lines.length ? (
        <div className="mt-6 grid gap-x-16 gap-y-10 lg:mt-10 lg:grid-cols-[minmax(0,1fr)_23rem] xl:gap-x-24">
          <ul className="border-t border-line"><AnimatePresence initial={false}>{lines.map((l) => <CartLineItem key={l.key} line={l} large />)}</AnimatePresence></ul>
          <aside className="self-start border border-line lg:sticky lg:top-28">
            <DeliveryMeter subtotal={subtotal} />
            <div className="p-5 sm:p-6">
              <dl className="space-y-2">
                <div className="flex justify-between text-soft"><dt>{plural(count, 'item')}</dt><dd><Ticker value={money(subtotal)} /></dd></div>
                <div className="flex justify-between text-soft"><dt>Delivery</dt><dd>Chosen at checkout</dd></div>
                <div className="flex items-baseline justify-between border-t border-line pt-4"><dt className="font-medium">Subtotal</dt><dd><Ticker value={money(subtotal)} className="display text-3xl" /></dd></div>
              </dl>
              <Button to="/checkout" className="mt-5 w-full">Proceed to checkout</Button>
              <Button to="/shop" variant="outline" className="mt-2.5 w-full">Continue shopping</Button>
            </div>
          </aside>
        </div>
      ) : (
        <EmptyState title="Nothing in here yet" text="Good things take a little browsing. Start with what has just arrived."><Button to="/new">Shop new arrivals</Button><Button variant="outline" to="/wishlist">View wishlist</Button></EmptyState>
      )}
      <section className="pt-20 lg:pt-28"><SectionHead title="Popular right now" to="/shop?sort=best-selling" /><ProductGrid products={suggestions} className="md:grid-cols-4" /></section>
    </div>
  );
}
