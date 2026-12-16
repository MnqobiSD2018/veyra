import { Link } from 'react-router-dom';
import type { Order, OrderLine, Shipment } from '@/services/orders';
import { formatDate, money } from '@/utils/format';
import { Photo } from './Photo';

function Line({ line: l, delivered }: { line: OrderLine; delivered?: boolean }) {
  const name = l.productSlug ? <Link to={`/product/${l.productSlug}`} className="leading-snug font-medium hover:opacity-65">{l.productName}</Link>
    : <span className="leading-snug font-medium">{l.productName}</span>;
  return (
    <li className="flex gap-4">
      <div className="relative h-24 w-18 shrink-0 overflow-hidden bg-beige">{l.photoId && <Photo shot={l.photoId} alt="" ratio="3:4" sizes="72px" maxWidth={240} />}</div>
      <div className="min-w-0 flex-1">{name}<p className="text-sm text-soft">{l.colour}{l.size !== 'One size' && `, size ${l.size}`}</p><p className="text-sm text-soft">Quantity {l.quantity}</p>{delivered && !!l.productSlug && <Link to={`/product/${l.productSlug}#reviews`} className="link-drawn mt-1 inline-block text-sm">Write a review</Link>}</div>
      <div className="text-right tabular-nums">
        <p>{money(l.lineTotal)}</p>
        {l.offerKind && l.regularPrice > l.unitPrice && <p className="text-sm text-soft"><s className="text-muted">{money(l.regularPrice * l.quantity)}</s>{l.offerKind === 'deal' ? ' · $2 Edit' : ' · Flash sale'}</p>}
      </div>
    </li>
  );
}

function ShipmentNote({ s }: { s: Shipment }) {
  const where = s.trackingReference ? `${s.courier ? `${s.courier}, ` : ''}tracking ${s.trackingReference}` : null;
  const when = s.deliveredAt ? `Delivered ${formatDate(s.deliveredAt)}` : s.estimated ? `Expected ${formatDate(s.estimated)}` : null;
  return <p className="text-sm text-soft">{[s.statusLabel, when, where].filter(Boolean).join(' · ')}</p>;
}

/** The pieces in an order. Orders from more than one seller arrive in separate shipments, so they are grouped. */
export function OrderItems({ order }: { order: Order }) {
  if (order.shipments.length === 1) {
    return <ul className="space-y-5">{order.shipments[0].lines.map((l, i) => <Line key={i} line={l} delivered={!!order.shipments[0].deliveredAt && !order.shipments[0].refundedAt} />)}</ul>;
  }
  return (
    <div className="space-y-8">
      {order.shipments.map((s, n) => (
        <section key={s.number}>
          <div className="mb-4 border-b border-line pb-2"><h3 className="font-medium">Shipment {n + 1} of {order.shipments.length}, from {s.sellerName}</h3><ShipmentNote s={s} /></div>
          <ul className="space-y-5">{s.lines.map((l, i) => <Line key={i} line={l} delivered={!!s.deliveredAt && !s.refundedAt} />)}</ul>
        </section>
      ))}
    </div>
  );
}

export function OrderTotals({ order }: { order: Order }) {
  return (
    <dl className="mt-6 space-y-2 border-t border-champagne/60 pt-5 tabular-nums">
      <div className="flex justify-between text-soft"><dt>Subtotal</dt><dd>{money(order.subtotal)}</dd></div>
      <div className="flex justify-between text-soft"><dt>Delivery{order.shipments.length > 1 && `, ${order.shipments.length} shipments`}</dt><dd>{order.deliveryTotal ? money(order.deliveryTotal) : 'Free'}</dd></div>
      {order.discountTotal > 0 && <div className="flex justify-between text-soft"><dt>{order.couponCode ? `Code ${order.couponCode}` : 'Discount'}</dt><dd>−{money(order.discountTotal)}</dd></div>}
      <div className="flex items-baseline justify-between pt-2"><dt className="font-medium">Total <span className="font-normal text-soft">{order.currency}</span></dt><dd className="display text-2xl">{money(order.total)}</dd></div>
    </dl>
  );
}

/** How to pay, while the order is waiting for payment. */
export function PaymentDue({ order }: { order: Order }) {
  const p = order.payment;
  if (order.status !== 'awaiting_payment' || !p?.instructions) return null;
  const bank = Object.entries(p.instructions.bank ?? {});
  const labels: Record<string, string> = { bank: 'Bank', accountName: 'Account name', accountNumber: 'Account number', branch: 'Branch' };
  return (
    <section className="border border-champagne bg-ivory p-5 sm:p-7">
      <h2 className="display text-2xl">How to pay</h2>
      <p className="mt-2 text-soft">{p.instructions.message}</p>
      <dl className="mt-5 grid gap-x-8 gap-y-4 sm:grid-cols-2">
        <div><dt className="text-sm text-soft">Payment reference</dt><dd className="font-medium tracking-wide">{p.reference}</dd></div>
        <div><dt className="text-sm text-soft">Amount</dt><dd className="font-medium tabular-nums">{order.currency} {money(order.total)}</dd></div>
        {bank.map(([k, v]) => <div key={k}><dt className="text-sm text-soft">{labels[k] ?? k}</dt><dd className="font-medium">{v}</dd></div>)}
        <div><dt className="text-sm text-soft">Pay by</dt><dd className="font-medium">{formatDate(order.paymentDueAt, true)}</dd></div>
      </dl>
      <p className="mt-5 text-sm text-soft">Your order goes ahead once we have confirmed the money has arrived. If it isn’t paid by then, the order is cancelled and the pieces go back on sale.</p>
    </section>
  );
}

/** A short line for a cancelled or expired order. */
export function ClosedNote({ order }: { order: Order }) {
  if (order.status === 'cancelled') return <p role="status" className="border-l-2 border-champagne pl-4 text-soft">This order was cancelled. Nothing was charged.</p>;
  if (order.status === 'expired') return <p role="status" className="border-l-2 border-champagne pl-4 text-soft">This order wasn’t paid in time, so it was cancelled and the pieces went back on sale.</p>;
  if (order.status === 'needs_attention') return <p role="status" className="border-l-2 border-champagne pl-4 text-soft">We received your payment after the order had lapsed. Our team will contact you.</p>;
  if (order.status === 'refunded' && !order.refunds.length) return <p role="status" className="border-l-2 border-champagne pl-4 text-soft">This order was refunded.</p>;
  return null;
}

/** Money being returned, and when it was sent. */
export function RefundNote({ order }: { order: Order }) {
  if (!order.refunds.length) return null;
  const from = (n: string | null) => order.shipments.find((s) => s.number === n)?.sellerName;
  return (
    <div role="status" className="space-y-1 border-l-2 border-champagne pl-4">
      {order.refunds.map((r) => (
        <p key={r.number}>
          {r.status === 'paid' ? `We returned ${money(r.amount)} on ${formatDate(r.paidOn!)}` : `We’re refunding ${money(r.amount)}`}
          {r.shipment && order.shipments.length > 1 && from(r.shipment) ? ` for the pieces from ${from(r.shipment)}` : ''}.
          {r.status !== 'paid' && <span className="text-soft"> We’ll email you when the money has been sent.</span>}
        </p>
      ))}
    </div>
  );
}
