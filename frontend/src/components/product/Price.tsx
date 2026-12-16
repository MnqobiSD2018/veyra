import type { Product } from '@/types';
import { money } from '@/utils/format';
import { cn } from '@/utils/cn';

/** The price shoppers pay, with the earlier price struck through. $2 Edit prices stay in ink: a find, not a clearance. */
export function Price({ product: p, className }: { product: Pick<Product, 'price' | 'originalPrice'> & { offer?: Product['offer'] }; className?: string }) {
  const deal = p.offer?.kind === 'deal';
  return (
    <p className={cn('flex flex-wrap items-baseline gap-x-2 tabular-nums', className)}>
      {p.originalPrice && <span className="sr-only">{deal ? 'The $2 Edit price' : 'Sale price'}</span>}
      <span className={deal ? 'font-medium' : p.originalPrice ? 'text-sale' : undefined}>{money(p.price)}</span>
      {p.originalPrice && <><span className="sr-only">Usual price</span><s className="text-[0.92em] text-muted">{money(p.originalPrice)}</s></>}
    </p>
  );
}

/** "Only 3 left at $2": shown when a $2 Edit piece is nearly gone. */
export function DealStock({ product: p, className }: { product: Pick<Product, 'offer' | 'stock'>; className?: string }) {
  if (p.offer?.kind !== 'deal' || p.offer.unitsLeft == null) return null;
  const left = Math.min(p.offer.unitsLeft, p.stock);
  if (left > 5 || left <= 0) return null;
  return <p className={cn('text-[13px] text-soft', className)}>Only {left} left at {money(2)}</p>;
}
