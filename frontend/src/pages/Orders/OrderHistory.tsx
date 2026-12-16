import { Link } from 'react-router-dom';
import { stageIndex, stages } from '@/data/orders';
import { isClosed, ordersApi, type OrderListItem } from '@/services/orders';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { Photo } from '@/components/common/Photo';
import { PanelHead } from '@/pages/Account/PanelHead';
import { formatDate, money, plural } from '@/utils/format';
import { cn } from '@/utils/cn';

export default function OrderHistory() {
  useTitle('Order history');
  const { data: orders, loading } = useApi(ordersApi.list, []);
  if (loading && !orders) return <><PanelHead title="Orders" /><LoadingSkeleton /></>;
  if (!orders?.length) {
    return <><PanelHead title="Orders" text="You haven’t placed an order yet." /><Button to="/shop">Start shopping</Button></>;
  }
  return <><PanelHead title="Orders" text="Every order on your account, newest first." /><ul className="border-t border-line">{orders.map((o) => <OrderRow key={o.number} order={o} />)}</ul></>;
}

export function OrderRow({ order: o }: { order: OrderListItem }) {
  const label = isClosed(o) || o.status === 'awaiting_payment' || o.status === 'needs_attention' ? o.statusLabel : stages[stageIndex(o.stage)].label;
  return (
    <li className="border-b border-line">
      <Link to={`/account/orders/${o.number}`} className="group flex items-center gap-4 py-5 sm:gap-6">
        <span className="flex shrink-0">
          {o.photoIds.slice(0, 2).map((id, n) => <span key={n} className={cn('relative h-20 w-15 overflow-hidden bg-ivory', n > 0 && '-ml-9 border-l-2 border-paper max-sm:hidden')}><Photo shot={id} alt="" ratio="3:4" sizes="60px" maxWidth={240} /></span>)}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block font-medium">{o.number}</span>
          <span className="block text-sm text-soft">{formatDate(o.placedAt)}, {plural(o.items, 'item')}</span>
          <span className="mt-1 flex items-center gap-2 text-sm"><span className={cn('size-1.5 rounded-full', o.stage === 'delivered' ? 'bg-[#5c7a5a]' : isClosed(o) ? 'bg-line' : 'bg-champagne')} />{label}</span>
        </span>
        <span className="text-right"><span className="block font-medium tabular-nums">{money(o.total)}</span><span className="link-drawn mt-1 inline-block text-sm">View<span className="max-sm:hidden"> order</span></span></span>
      </Link>
    </li>
  );
}
