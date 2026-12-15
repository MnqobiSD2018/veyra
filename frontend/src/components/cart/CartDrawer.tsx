import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { useCart } from '@/context/CartContext';
import { useUI } from '@/context/UIContext';
import { Button } from '@/components/common/Button';
import { Drawer } from '@/components/common/Drawer';
import { EmptyState } from '@/components/common/EmptyState';
import { Ticker } from '@/components/common/Ticker';
import { money } from '@/utils/format';
import { CartLineItem } from './CartLineItem';
import { DeliveryMeter } from './DeliveryMeter';

export function CartDrawer() {
  const { panel, close } = useUI();
  const { lines, count, subtotal, loading } = useCart();

  return (
    <Drawer
      open={panel === 'bag'} onClose={close} label="Shopping bag"
      header={<h2 className="display flex items-baseline gap-2 text-2xl">Your bag{count > 0 && <span className="font-sans text-sm tracking-normal text-soft">(<Ticker value={count} />)</span>}</h2>}
      footer={lines.length > 0 && (
        <div className="px-5 py-5 sm:px-6">
          <div className="flex items-baseline justify-between"><span className="font-medium">Subtotal</span><Ticker value={money(subtotal)} className="display text-2xl" /></div>
          <p className="mt-1 text-sm text-soft">Delivery is worked out at checkout.</p>
          <Button to="/checkout" className="mt-4 w-full" onClick={close}>Proceed to checkout</Button>
          <div className="mt-2 flex justify-between text-sm">
            <button type="button" onClick={close} className="min-h-11 underline-offset-4 hover:underline">Continue shopping</button>
            <Link to="/cart" onClick={close} className="flex min-h-11 items-center underline-offset-4 hover:underline">View full bag</Link>
          </div>
        </div>
      )}
    >
      <AnimatePresence mode="wait" initial={false}>
        {loading && !lines.length ? <div role="status" aria-label="Loading your bag" className="skeleton m-5 h-28 sm:m-6" /> : lines.length ? (
          <motion.div key="lines" exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>
            <DeliveryMeter subtotal={subtotal} />
            <ul className="px-5 sm:px-6"><AnimatePresence initial={false}>{lines.map((l) => <CartLineItem key={l.key} line={l} onNavigate={close} />)}</AnimatePresence></ul>
          </motion.div>
        ) : (
          <motion.div key="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <EmptyState title="Nothing in here yet" text="Good things take a little browsing. Start with what has just arrived.">
              <Button to="/new" onClick={close}>Shop new arrivals</Button>
              <Button variant="outline" to="/wishlist" onClick={close}>View wishlist</Button>
            </EmptyState>
          </motion.div>
        )}
      </AnimatePresence>
    </Drawer>
  );
}
