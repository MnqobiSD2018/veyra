import { AnimatePresence, motion } from 'framer-motion';
import { Heart } from 'lucide-react';
import type { Product } from '@/types';
import { useWishlist } from '@/context/WishlistContext';
import { cn } from '@/utils/cn';

export function WishlistButton({ product, className, size = 19, onPhoto }: { product: Product; className?: string; size?: number; /** Adds a pale disc so the heart reads on any photograph. */ onPhoto?: boolean }) {
  const { has, toggle } = useWishlist();
  const saved = has(product.id);
  return (
    <button type="button" aria-pressed={saved} aria-label={`${saved ? 'Remove' : 'Save'} ${product.name} ${saved ? 'from' : 'to'} wishlist`} onClick={() => toggle(product.id)} className={cn('grid size-11 place-items-center', className)}>
      <span className={cn('relative grid size-8 place-items-center rounded-full', onPhoto && 'bg-paper/85')}>
      <AnimatePresence>
        {saved && <motion.span key="ring" aria-hidden className="absolute size-7 rounded-full border border-ink" initial={{ scale: 0.5, opacity: 0.7 }} animate={{ scale: 1.5, opacity: 0 }} transition={{ duration: 0.6, ease: 'easeOut' }} />}
      </AnimatePresence>
      <motion.span key={String(saved)} initial={{ scale: 0.7 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 420, damping: 16 }}>
        <Heart size={size} strokeWidth={1.4} className={cn('transition-[fill] duration-200', saved ? 'fill-ink' : 'fill-transparent')} />
      </motion.span>
      </span>
    </button>
  );
}
