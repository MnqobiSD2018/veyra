import { Link } from 'react-router-dom';
import type { Order } from '@/types';
import { stageIndex, stages } from '@/data/orders';
import { useProductLookup } from '@/hooks/useProductLookup';
import { getOrders } from '@/services/orders';
import { useTitle } from '@/hooks/useTitle';
import { Photo } from '@/components/common/Photo';
import { PanelHead } from '@/pages/Account/PanelHead';
import { formatDate, money, plural } from '@/utils/format';
import { cn } from '@/utils/cn';

export default function OrderHistory() {
  useTitle('Order history');
  return <><PanelHead title="Orders" text="Orders you place in this browser appear first, followed by three sample orders." /><ul className="border-t border-line">{getOrders().map((o) => <OrderRow key={o.id} order={o} />)}</ul></>;
}

export function OrderRow({ order: o }: { order: Order }) {
  const count = o.items.reduce((n, i) => n + i.quantity, 0);
  const { get: getProduct } = useProductLookup(o.items.slice(0, 2).map((i) => i.productId));
  return (
    <li className="border-b border-line">
      <Link to={`/account/orders/${o.id}`} className="group flex items-center gap-4 py-5 sm:gap-6">
        <span className="flex shrink-0">
          {o.items.slice(0, 2).map((i, n) => {
            const p = getProduct(i.productId);
            const image = p && (p.colours.find((c) => c.name === i.colour) ?? p.colours[0]).images[0];
            return image && <span key={n} className={cn('relative h-20 w-15 overflow-hidden bg-ivory', n > 0 && '-ml-9 border-l-2 border-paper max-sm:hidden')}><Photo shot={image} alt="" ratio="3:4" sizes="60px" maxWidth={240} /></span>;
          })}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block font-medium">{o.id}</span>
          <span className="block text-sm text-soft">{formatDate(o.placedAt)}, {plural(count, 'item')}</span>
          <span className="mt-1 flex items-center gap-2 text-sm"><span className={cn('size-1.5 rounded-full', o.stage === 'delivered' ? 'bg-[#5c7a5a]' : 'bg-champagne')} />{stages[stageIndex(o.stage)].label}</span>
        </span>
        <span className="text-right"><span className="block font-medium tabular-nums">{money(o.total)}</span><span className="link-drawn mt-1 inline-block text-sm">View<span className="max-sm:hidden"> order</span></span></span>
      </Link>
    </li>
  );
}
