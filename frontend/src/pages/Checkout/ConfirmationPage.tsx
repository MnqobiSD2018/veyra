import { useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { expectedBy, ordersApi } from '@/services/orders';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { OrderItems, OrderTotals, PaymentDue } from '@/components/common/OrderSummary';
import { NotFoundPage } from '@/pages/Info/NotFoundPage';
import { formatDate } from '@/utils/format';
import { EASE } from '@/utils/motion';

export default function ConfirmationPage() {
  const { id = '' } = useParams();
  const { data: order, loading } = useApi(() => ordersApi.get(id), [id]);
  useTitle('Order placed');
  if (loading && !order) return <LoadingSkeleton />;
  if (!order) return <NotFoundPage />;
  const expected = expectedBy(order);
  const address = order.isCollection ? order.city : [order.addressLine1, order.suburb, order.city].filter(Boolean).join(', ');
  return (
    <div className="shell grid gap-12 pt-12 pb-24 lg:grid-cols-[1.1fr_1fr] lg:gap-24 lg:pt-20">
      <div>
        <svg viewBox="0 0 48 48" className="size-14" fill="none" stroke="currentColor" strokeWidth="1.3" aria-hidden>
          <motion.circle cx="24" cy="24" r="22" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: EASE, delay: 0.2 }} />
          <motion.path d="M15 24.500l6.500 6.500L34 17.500" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.5, ease: EASE, delay: 0.9 }} />
        </svg>
        <h1 className="display mt-7 text-[clamp(2.5rem,6vw,5rem)]">Thank you, {order.fullName.split(' ')[0]}.</h1>
        <p className="mt-4 max-w-lg text-lg text-soft">Your order is in. Keep this number to follow it: <strong className="font-semibold whitespace-nowrap text-ink">{order.number}</strong></p>
        <div className="mt-8"><PaymentDue order={order} /></div>
        <dl className="mt-9 grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {expected && <Info label={order.isCollection ? 'Ready to collect by' : 'Estimated delivery'}>{formatDate(expected)}{order.status === 'awaiting_payment' && <span className="block text-sm font-normal text-soft">once payment is confirmed</span>}</Info>}
          <Info label="Delivery method">{order.deliveryMethodName}</Info>
          <Info label={order.isCollection ? 'Collecting in' : 'Delivering to'}>{address}</Info>
          <Info label="Payment method">{order.payment?.method ?? '—'}</Info>
        </dl>
        <div className="mt-10 flex flex-wrap gap-3"><Button to={`/track?order=${order.number}`}>Track this order</Button><Button variant="outline" to="/shop">Continue shopping</Button></div>
      </div>
      <aside className="self-start bg-ivory p-6 sm:p-9"><h2 className="display mb-6 text-2xl">What you ordered</h2><OrderItems order={order} /><OrderTotals order={order} /></aside>
    </div>
  );
}

const Info = ({ label, children }: { label: string; children: React.ReactNode }) => <div><dt className="text-sm text-soft">{label}</dt><dd className="mt-0.5 font-medium">{children}</dd></div>;
