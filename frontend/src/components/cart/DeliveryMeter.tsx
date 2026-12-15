import { motion } from 'framer-motion';
import { FREE_DELIVERY_FROM } from '@/data/checkout';
import { EASE } from '@/utils/motion';
import { money } from '@/utils/format';

/** How far the bag is from free courier delivery. */
export function DeliveryMeter({ subtotal }: { subtotal: number }) {
  const left = FREE_DELIVERY_FROM - subtotal;
  return (
    <div className="bg-ivory px-5 py-4 text-sm sm:px-6">
      <p>{left > 0 ? <>Spend <strong className="font-semibold">{money(left)}</strong> more for free nationwide delivery.</> : 'Your order qualifies for free nationwide delivery.'}</p>
      <div className="mt-2.5 h-px bg-champagne/60"><motion.div className="-mt-px h-[2px] origin-left bg-ink" initial={false} animate={{ scaleX: Math.min(1, subtotal / FREE_DELIVERY_FROM) }} transition={{ duration: 0.7, ease: EASE }} /></div>
    </div>
  );
}
