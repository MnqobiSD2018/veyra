import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { sampleOrders } from '@/data/orders';
import { findOrder } from '@/services/orders';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { OrderItems, OrderTotals } from '@/components/common/OrderSummary';
import { OrderTimeline } from '@/components/common/OrderTimeline';
import { EASE } from '@/utils/motion';
import { formatDate } from '@/utils/format';

export default function TrackPage() {
  useTitle('Track an order');
  const [params, setParams] = useSearchParams();
  const id = params.get('order') ?? '';
  const [value, setValue] = useState(id);
  useEffect(() => setValue(id), [id]);
  const order = id ? findOrder(id) : undefined;
  const submit = (e: FormEvent) => { e.preventDefault(); if (value.trim()) setParams({ order: value.trim().toUpperCase() }); };

  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <div className="grid gap-8 lg:grid-cols-2 lg:items-end lg:gap-20">
        <div><h1 className="display text-[clamp(2.4rem,6vw,4.75rem)]">Track an order</h1><p className="mt-3 max-w-md text-soft">Enter the order number from your confirmation page. It starts with VY.</p></div>
        <form onSubmit={submit} className="flex items-end gap-3">
          <Field label="Order number" className="min-w-0 flex-1" placeholder="VY-203366" value={value} onChange={(e) => setValue(e.target.value)} autoCapitalize="characters" autoComplete="off" />
          <Button type="submit">Track</Button>
        </form>
      </div>

      <AnimatePresence mode="wait">
        <motion.div key={id} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.45, ease: EASE }} className="mt-12 lg:mt-16">
          {order ? (
            <>
              <div className="border border-line p-5 sm:p-9 lg:p-12">
                <div className="mb-10 flex flex-wrap items-end justify-between gap-4 lg:mb-14">
                  <div><p className="text-soft">{order.id}</p><h2 className="display mt-1 text-[clamp(1.8rem,3.5vw,2.75rem)]">{order.stage === 'delivered' ? `Delivered ${formatDate(order.timeline.delivered!)}` : `Expected ${formatDate(order.estimated)}`}</h2></div>
                  <p className="text-sm text-soft sm:text-right">{order.deliveryMethod}<br />{[order.address.suburb, order.address.city].filter(Boolean).join(', ')}</p>
                </div>
                <OrderTimeline order={order} />
              </div>
              <div className="mt-10 grid gap-10 lg:grid-cols-2 lg:gap-20"><div><h2 className="display mb-6 text-2xl">In this order</h2><OrderItems order={order} /></div><OrderTotals order={order} /></div>
            </>
          ) : (
            <div className="bg-ivory p-6 sm:p-10">
              {id && <p role="alert" className="mb-5 font-medium">We can’t find an order numbered {id}. Check the number and try again.</p>}
              <h2 className="display text-2xl">Try a sample order</h2>
              <p className="mt-2 max-w-lg text-soft">This prototype has three sample orders at different stages. Orders you place here can be tracked too.</p>
              <div className="mt-6 flex flex-wrap gap-3">{sampleOrders.map((o) => <Button key={o.id} variant="outline" onClick={() => setParams({ order: o.id })}>{o.id}</Button>)}</div>
            </div>
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
