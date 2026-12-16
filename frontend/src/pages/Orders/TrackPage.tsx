import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { LoaderCircle } from 'lucide-react';
import { expectedBy, isClosed, ordersApi, type Order } from '@/services/orders';
import { ApiError } from '@/services/api';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { ClosedNote, OrderItems, OrderTotals, PaymentDue, RefundNote } from '@/components/common/OrderSummary';
import { ShipmentProblems } from '@/components/common/ShipmentProblems';
import { OrderTimeline } from '@/components/common/OrderTimeline';
import { EASE } from '@/utils/motion';
import { formatDate } from '@/utils/format';
import { isEmail } from '@/utils/validation';

export default function TrackPage() {
  useTitle('Track an order');
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const id = params.get('order') ?? '';
  const [number, setNumber] = useState(id);
  const [email, setEmail] = useState(user?.email ?? '');
  const [order, setOrder] = useState<Order | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (user?.email) setEmail((e) => e || user.email); }, [user]);

  // An order placed in this browser, or on this account, opens straight from a link; anything else needs the email too.
  useEffect(() => {
    setNumber(id);
    if (!id) return setOrder(null);
    let live = true;
    ordersApi.get(id).then((o) => { if (live) setOrder(o); }, () => { if (live) setOrder((o) => (o?.number === id ? o : null)); });
    return () => { live = false; };
  }, [id, user]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (!number.trim() || !isEmail(email)) return setError('Enter your order number and the email you ordered with.');
    setBusy(true);
    try {
      const found = await ordersApi.track(number.trim(), email.trim());
      setOrder(found);
      setParams({ order: found.number });
    } catch (err) {
      setOrder(null);
      setError(err instanceof ApiError ? err.message : 'We couldn’t look that up. Please try again.');
    } finally { setBusy(false); }
  };

  const expected = order && expectedBy(order);
  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <div className="grid gap-8 lg:grid-cols-2 lg:items-end lg:gap-20">
        <div><h1 className="display text-[clamp(2.4rem,6vw,4.75rem)]">Track an order</h1><p className="mt-3 max-w-md text-soft">Enter the order number from your confirmation, which starts with VY, and the email you ordered with.</p></div>
        <form onSubmit={submit} noValidate className="grid gap-3 sm:grid-cols-[1fr_1.3fr_auto] sm:items-end">
          <Field label="Order number" placeholder="VY-203366" value={number} onChange={(e) => setNumber(e.target.value)} autoCapitalize="characters" autoComplete="off" />
          <Field label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" disabled={busy}>{busy ? <LoaderCircle size={17} strokeWidth={1.6} className="animate-spin" /> : 'Track'}</Button>
        </form>
      </div>
      {error && <p role="alert" className="mt-6 font-medium lg:text-right">{error}</p>}

      <AnimatePresence mode="wait">
        {order && (
          <motion.div key={order.number} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.45, ease: EASE }} className="mt-12 space-y-10 lg:mt-16">
            <ClosedNote order={order} />
            <RefundNote order={order} />
            <PaymentDue order={order} />
            {!isClosed(order) && (
              <div className="border border-line p-5 sm:p-9 lg:p-12">
                <div className="mb-10 flex flex-wrap items-end justify-between gap-4 lg:mb-14">
                  <div><p className="text-soft">{order.number}</p><h2 className="display mt-1 text-[clamp(1.8rem,3.5vw,2.75rem)]">{order.stage === 'delivered' ? 'Delivered' : order.status === 'awaiting_payment' ? 'Waiting for payment' : expected ? `Expected ${formatDate(expected)}` : order.statusLabel}</h2></div>
                  <p className="text-sm text-soft sm:text-right">{order.deliveryMethodName}<br />{[order.suburb, order.city].filter(Boolean).join(', ')}</p>
                </div>
                <OrderTimeline order={order} />
              </div>
            )}
            <div className="grid gap-10 lg:grid-cols-2 lg:gap-20"><div><h2 className="display mb-6 text-2xl">In this order</h2><OrderItems order={order} /></div><OrderTotals order={order} /></div>
            <ShipmentProblems order={order} onChange={setOrder} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
