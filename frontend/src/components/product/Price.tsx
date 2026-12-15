import type { Product } from '@/types';
import { money } from '@/utils/format';
import { cn } from '@/utils/cn';

export function Price({ product: p, className }: { product: Pick<Product, 'price' | 'originalPrice'>; className?: string }) {
  return (
    <p className={cn('flex flex-wrap items-baseline gap-x-2 tabular-nums', className)}>
      {p.originalPrice && <span className="sr-only">Sale price</span>}
      <span className={p.originalPrice ? 'text-sale' : undefined}>{money(p.price)}</span>
      {p.originalPrice && <><span className="sr-only">Original price</span><s className="text-[0.92em] text-muted">{money(p.originalPrice)}</s></>}
    </p>
  );
}
