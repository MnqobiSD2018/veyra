import { Link, useParams } from 'react-router-dom';
import { findOrder } from '@/services/orders';
import { useTitle } from '@/hooks/useTitle';
import { OrderItems, OrderTotals } from '@/components/common/OrderSummary';
import { OrderTimeline } from '@/components/common/OrderTimeline';
import { PanelHead } from '@/pages/Account/PanelHead';
import { formatDate } from '@/utils/format';

export default function OrderDetail() {
  const { id } = useParams();
  const order = findOrder(id);
  useTitle(order ? `Order ${order.id}` : 'Order not found');
  const back = <Link to="/account/orders" className="link-drawn mb-6 inline-block text-sm">Back to orders</Link>;
  if (!order) return <>{back}<PanelHead title="Order not found" text="It may have been placed in a different browser." /></>;
  return (
    <>
      {back}
      <PanelHead title={`Order ${order.id}`} text={`Placed ${formatDate(order.placedAt)}. ${order.stage === 'delivered' ? 'Delivered.' : `Expected ${formatDate(order.estimated)}.`}`} />
      <div className="border border-line p-5 sm:p-8"><OrderTimeline order={order} /></div>
      <div className="mt-10 grid gap-10 xl:grid-cols-[1.2fr_1fr] xl:gap-16">
        <div><OrderItems order={order} /><OrderTotals order={order} /></div>
        <dl className="space-y-5 self-start bg-ivory p-6">
          <div><dt className="text-sm text-soft">Delivering to</dt><dd>{order.customer.fullName}<br />{[order.address.line1, order.address.suburb, order.address.city].filter(Boolean).join(', ')}</dd></div>
          <div><dt className="text-sm text-soft">Delivery method</dt><dd>{order.deliveryMethod}</dd></div>
          <div><dt className="text-sm text-soft">Payment method chosen</dt><dd>{order.paymentMethod}</dd></div>
          {order.address.instructions && <div><dt className="text-sm text-soft">Instructions</dt><dd>{order.address.instructions}</dd></div>}
        </dl>
      </div>
    </>
  );
}
