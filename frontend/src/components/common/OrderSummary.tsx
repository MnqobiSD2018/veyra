import { Link } from 'react-router-dom';
import type { Order } from '@/types';
import { useProductLookup } from '@/hooks/useProductLookup';
import { money } from '@/utils/format';
import { Photo } from './Photo';

export function OrderItems({ order }: { order: Order }) {
  const { get: getProduct } = useProductLookup(order.items.map((i) => i.productId));
  return (
    <ul className="space-y-5">
      {order.items.map((i) => {
        const p = getProduct(i.productId);
        if (!p) return null;
        const image = (p.colours.find((c) => c.name === i.colour) ?? p.colours[0]).images[0];
        return (
          <li key={i.productId + i.colour + i.size} className="flex gap-4">
            <div className="relative h-24 w-18 shrink-0 overflow-hidden bg-beige"><Photo shot={image} alt="" ratio="3:4" sizes="72px" maxWidth={240} /></div>
            <div className="min-w-0 flex-1"><Link to={`/product/${p.slug}`} className="leading-snug font-medium hover:opacity-65">{p.name}</Link><p className="text-sm text-soft">{i.colour}{i.size !== 'One size' && `, size ${i.size}`}</p><p className="text-sm text-soft">Quantity {i.quantity}</p></div>
            <p className="tabular-nums">{money(i.unitPrice * i.quantity)}</p>
          </li>
        );
      })}
    </ul>
  );
}

export function OrderTotals({ order }: { order: Order }) {
  return (
    <dl className="mt-6 space-y-2 border-t border-champagne/60 pt-5 tabular-nums">
      <div className="flex justify-between text-soft"><dt>Subtotal</dt><dd>{money(order.subtotal)}</dd></div>
      <div className="flex justify-between text-soft"><dt>Delivery</dt><dd>{order.deliveryFee ? money(order.deliveryFee) : 'Free'}</dd></div>
      <div className="flex items-baseline justify-between pt-2"><dt className="font-medium">Total</dt><dd className="display text-2xl">{money(order.total)}</dd></div>
    </dl>
  );
}
