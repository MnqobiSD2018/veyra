import { AnimatePresence, motion } from 'framer-motion';
import { useWishlist } from '@/context/WishlistContext';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { ProductCard } from '@/components/product/ProductCard';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

/** Saved pieces. The card's own heart removes; its Quick add moves a piece into the bag. */
export function WishlistGrid({ narrow }: { narrow?: boolean }) {
  const { items } = useWishlist();
  if (!items.length) return <EmptyState title="Save the ones you love" text="Tap the heart on any piece and it will wait for you here."><Button to="/new">Shop new arrivals</Button></EmptyState>;
  return (
    <ul className={cn('grid grid-cols-2 gap-x-3 gap-y-9 sm:gap-x-4 md:grid-cols-3 lg:gap-x-5', !narrow && 'xl:grid-cols-4')}>
      <AnimatePresence mode="popLayout">
        {items.map((p) => (
          <motion.li key={p.id} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={{ duration: 0.4, ease: EASE }}><ProductCard product={p} /></motion.li>
        ))}
      </AnimatePresence>
    </ul>
  );
}
