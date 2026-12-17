import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { expectedBy, isClosed, ordersApi } from '@/services/orders';
import { ApiError } from '@/services/api';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { Button } from '@/components/common/Button';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { ClosedNote, OrderItems, OrderTotals, PaymentDue, RefundNote } from '@/components/common/OrderSummary';
import { ShipmentProblems } from '@/components/common/ShipmentProblems';
import { OrderTimeline } from '@/components/common/OrderTimeline';
import { PanelHead } from '@/pages/Account/PanelHead';
import { formatDate } from '@/utils/format';

export default function OrderDetail() {
  const { id = '' } = useParams();
  const { data: loaded, loading } = useApi(() => ordersApi.get(id), [id]);
  const [changed, setChanged] = useState<typeof loaded>(null);
  const [cancelling, setCancelling] = useState(false);
  const { toast } = useToast();
  const order = changed ?? loaded;
  useTitle(order ? `Order ${order.number}` : 'Order');
  const back = <Link to="/account/orders" className="link-drawn mb-6 inline-block text-sm">Back to orders</Link>;
  if (loading && !order) return <>{back}<LoadingSkeleton /></>;
  if (!order) return <>{back}<PanelHead title="Order not found" text="Check the number, or track it with the email it was placed with." /></>;

  const cancel = async () => {
    if (!window.confirm('Cancel this order? Your pieces go back on sale.')) return;
    setCancelling(true);
    try { setChanged(await ordersApi.cancel(order.number)); toast('Your order is cancelled.'); }
    catch (e) { toast(e instanceof ApiError ? e.message : 'We couldn’t cancel the order. Please try again.'); }
    finally { setCancelling(false); }
  };
  const expected = expectedBy(order);
  const headline = isClosed(order) ? order.statusLabel : order.stage === 'delivered' ? 'Delivered.' : expected ? `Expected ${formatDate(expected)}.` : '';
  return (
    <>
      {back}
      <PanelHead title={`Order ${order.number}`} text={`Placed ${formatDate(order.placedAt)}. ${headline}`} />
      <div className="space-y-5">
        <ClosedNote order={order} />
        <RefundNote order={order} />
        <PaymentDue order={order} />
        {!isClosed(order) && <div className="border border-line p-5 sm:p-8"><OrderTimeline order={order} /></div>}
      </div>
      <div className="mt-10 grid gap-10 xl:grid-cols-[1.2fr_1fr] xl:gap-16">
        <div><OrderItems order={order} /><OrderTotals order={order} /></div>
        <dl className="space-y-5 self-start bg-ivory p-6">
          <div><dt className="text-sm text-soft">{order.isCollection ? 'Collecting in' : 'Delivering to'}</dt><dd>{order.fullName}<br />{[order.addressLine1, order.suburb, order.city].filter(Boolean).join(', ')}</dd></div>
          <div><dt className="text-sm text-soft">Delivery method</dt><dd>{order.deliveryMethodName}</dd></div>
          <div><dt className="text-sm text-soft">Payment</dt><dd>{order.payment?.method}{order.paidAt && `, received ${formatDate(order.paidAt)}`}</dd></div>
          {order.instructions && <div><dt className="text-sm text-soft">Instructions</dt><dd>{order.instructions}</dd></div>}
          {order.canCancel && <Button variant="outline" onClick={cancel} disabled={cancelling}>{cancelling ? 'Cancelling' : 'Cancel order'}</Button>}
        </dl>
      </div>
      <ShipmentProblems order={order} onChange={setChanged} />
      <section className="mt-12 border-t border-line pt-8" aria-labelledby="order-help">
        <h2 id="order-help" className="display text-2xl">Need help with this order?</h2>
        <p className="mt-2 max-w-xl text-soft">Write to us and a person will reply, usually within one working day. A problem with one delivery can also be reported above.</p>
        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2">
          <Link to={`/account/support/new?kind=order&order=${order.number}`} className="link-drawn min-h-9">Ask about this order</Link>
          {order.status === 'paid' && <Link to={`/account/support/new?kind=refund&order=${order.number}`} className="link-drawn min-h-9">Request a refund</Link>}
        </div>
      </section>
    </>
  );
}
