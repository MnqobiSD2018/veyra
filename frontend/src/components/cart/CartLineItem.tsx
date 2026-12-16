import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import type { CartLine } from '@/types';
import { useCart } from '@/context/CartContext';
import { useToast } from '@/context/ToastContext';
import { Photo } from '@/components/common/Photo';
import { Ticker } from '@/components/common/Ticker';
import { EASE } from '@/utils/motion';
import { money } from '@/utils/format';
import { cn } from '@/utils/cn';
import { QuantitySelector } from './QuantitySelector';

export function CartLineItem({ line, large, onNavigate }: { line: CartLine; large?: boolean; onNavigate?: () => void }) {
  const { setQuantity, remove, add } = useCart();
  const { toast } = useToast();
  const { product: p } = line;
  const href = `/product/${p.slug}?colour=${encodeURIComponent(line.colour)}`;

  const onRemove = () => {
    remove(line.key);
    toast(`${p.name} removed.`, { label: 'Undo', onClick: () => add(p, line.colour, line.size, line.quantity) });
  };

  return (
    <motion.li layout="position" className="overflow-hidden border-b border-line" exit={{ opacity: 0, height: 0, x: 40 }} transition={{ duration: 0.42, ease: EASE }}>
      <div className={cn('flex gap-4 py-5', large && 'sm:gap-6 sm:py-7')}>
        <Link to={href} onClick={onNavigate} tabIndex={-1} aria-hidden className={cn('relative h-30 w-[5.625rem] shrink-0 overflow-hidden bg-ivory', large && 'sm:h-44 sm:w-33')}>
          <Photo shot={line.image} alt="" sizes={large ? '132px' : '90px'} ratio="3:4" maxWidth={480} />
        </Link>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <Link to={href} onClick={onNavigate} className={cn('block font-medium text-balance hover:opacity-70', large && 'sm:text-lg')}>{p.name}</Link>
              <p className="mt-0.5 text-sm text-soft">{line.colour}{line.size !== 'One size' && `, size ${line.size}`}</p>
              <p className="text-sm text-soft">{money(line.unitPrice)} each</p>
            </div>
            <Ticker value={money(line.lineTotal)} className="shrink-0 font-medium" />
          </div>
          <div className="mt-auto flex items-center justify-between gap-3 pt-3">
            <QuantitySelector compact value={line.quantity} max={line.max} label={p.name} onChange={(n) => setQuantity(line.key, n)} />
            <button type="button" onClick={onRemove} aria-label={`Remove ${p.name}`} className="link-drawn min-h-10 text-sm text-soft hover:text-ink">Remove</button>
          </div>
          {line.quantity >= line.max && <p className="mt-2 text-sm text-soft">That’s all we have in stock.</p>}
        </div>
      </div>
    </motion.li>
  );
}
