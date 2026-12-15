import type { Product } from '@/types';
import { RevealGroup, RevealItem } from '@/components/common/Reveal';
import { cn } from '@/utils/cn';
import { ProductCard } from './ProductCard';

/** Two columns on phones, three on small desktops, four when there is room. */
export function ProductGrid({ products, className, priorityCount = 0 }: { products: Product[]; className?: string; priorityCount?: number }) {
  return (
    <RevealGroup className={cn('grid grid-cols-2 gap-x-3 gap-y-9 sm:gap-x-4 md:grid-cols-3 lg:gap-x-5 lg:gap-y-12 xl:grid-cols-4', className)}>
      {products.map((p, i) => <RevealItem key={p.id}><ProductCard product={p} priority={i < priorityCount} /></RevealItem>)}
    </RevealGroup>
  );
}
