import { useState, type FormEvent, type ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Check } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { sellerOrdersApi, type FulfilStep, type SellerOrder } from '@/services/seller';
import { Button } from '@/components/common/Button';
import { Field, Select, TextArea } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { formatDate, money } from '@/utils/format';
import { cn } from '@/utils/cn';

export default function OrderPage() {
  const { number = '' } = useParams();
  useTitle(`Order ${number}`);
  const { data, notFound } = useApi(() => sellerOrdersApi.get(number), [number]);
  const [changed, setChanged] = useState<SellerOrder | null>(null);
  const o = changed ?? data;
  const back = <Link to="/seller/orders" className="link-drawn text-sm">Back to orders</Link>;
  if (notFound) return <div className="px-6 py-10">{back}<p className="mt-6">No order with that number in your store.</p></div>;
  if (!o) return <div className="skeleton m-6 h-96" />;
  const open = o.issues.filter((i) => !i.resolvedAt);

  return (
    <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_24rem]">
      <div>
        {back}
        <h1 className="display mt-4 text-4xl">Order {o.number}</h1>
        <p className="mt-1 text-soft">Placed {formatDate(o.placedAt, true)}{o.paidAt && `, paid ${formatDate(o.paidAt, true)}`} · {o.statusLabel}</p>

        {open.map((i) => (
          <p key={i.id} role="status" className="mt-6 border-l-2 border-ink pl-4">
            <strong>{i.raisedBy === 'customer' ? 'The customer reported a problem' : 'You reported a problem'}:</strong> {i.kindLabel}. {i.message}
            <span className="block text-sm text-soft">VEYRA is looking into it. Your payment for this order waits until it’s resolved.</span>
          </p>
        ))}
        {o.refundedAt && <p role="status" className="mt-6 border-l-2 border-ink pl-4">This order was refunded to the customer on {formatDate(o.refundedAt)}.</p>}

        <Progress o={o} />

        <h2 className="display mt-10 text-2xl">Pieces to send</h2>
        <ul className="mt-4 divide-y divide-line border-y border-line">
          {o.lines.map((l) => (
            <li key={l.id} className="flex gap-4 py-4">
              <div className="relative h-24 w-18 shrink-0 overflow-hidden bg-beige">{l.photoId && <Photo shot={l.photoId} alt="" ratio="3:4" sizes="72px" maxWidth={240} />}</div>
              <div className="min-w-0 flex-1">
                <p className="font-medium">{l.productName}</p>
                <p className="text-sm text-soft">{l.colour}{l.size !== 'One size' && `, size ${l.size}`} · SKU {l.sku}</p>
                <p className="mt-1 text-lg">× {l.quantity}</p>
              </div>
              <p className="text-right text-sm tabular-nums"><span className="block">{money(l.sellerPayable)}</span><span className="text-soft">{l.quantity} × {money(l.unitSupplierPrice)}</span></p>
            </li>
          ))}
        </ul>
        <p className="mt-3 flex justify-between"><span>VEYRA pays you</span><span className="tabular-nums font-medium">{money(o.sellerPayable)}</span></p>
      </div>

      <aside className="space-y-6 self-start">
        <NextStep o={o} onChange={setChanged} />
        <dl className="space-y-4 bg-ivory p-6 text-sm">
          {o.delivery ? (
            <div>
              <dt className="text-soft">{o.isCollection ? 'Collecting' : 'Deliver to'}</dt>
              <dd className="mt-1 text-base">{o.delivery.name}<br />{o.isCollection ? `From your store (${o.delivery.city})` : [o.delivery.addressLine1, o.delivery.suburb, o.delivery.city].filter(Boolean).join(', ')}</dd>
              <dd className="mt-1"><a href={`tel:${o.delivery.phone}`} className="link-drawn">{o.delivery.phone}</a></dd>
              {o.delivery.instructions && <dd className="mt-2">“{o.delivery.instructions}”</dd>}
            </div>
          ) : <div><dt className="text-soft">Customer</dt><dd className="mt-1 text-base">{o.customerName}, {o.city}</dd></div>}
          <div><dt className="text-soft">Delivery</dt><dd className="mt-1">{o.deliveryMethod}</dd></div>
          {o.dispatchBy && <div><dt className="text-soft">Send by</dt><dd className="mt-1 font-medium">{formatDate(o.dispatchBy)}</dd></div>}
          {o.trackingReference && <div><dt className="text-soft">Tracking</dt><dd className="mt-1">{o.courier} {o.trackingReference}</dd></div>}
          {o.receivedBy && <div><dt className="text-soft">Received by</dt><dd className="mt-1">{o.receivedBy}</dd></div>}
          {o.deliveryNote && <div><dt className="text-soft">Delivery note</dt><dd className="mt-1">{o.deliveryNote}</dd></div>}
          {o.settlement && <div><dt className="text-soft">Your payment</dt><dd className="mt-1">{money(o.settlement.amount)} · {o.settlement.label}</dd></div>}
        </dl>
      </aside>
    </div>
  );
}

const STAGES: { label: string; at: (o: SellerOrder) => string | null }[] = [
  { label: 'Paid', at: (o) => o.paidAt },
  { label: 'Stock confirmed', at: (o) => o.stockConfirmedAt },
  { label: 'Accepted', at: (o) => o.acceptedAt },
  { label: 'Sent', at: (o) => o.dispatchedAt ?? (o.isCollection ? o.readyAt : null) },
  { label: 'Delivered', at: (o) => o.deliveredAt },
];

function Progress({ o }: { o: SellerOrder }) {
  return (
    <ol className="mt-8 grid grid-cols-5 gap-2" aria-label="Progress">
      {STAGES.map((s) => {
        const at = s.at(o);
        return (
          <li key={s.label} className={cn('border-t-2 pt-2 text-xs sm:text-sm', at ? 'border-ink' : 'border-line text-soft')}>
            <span className="flex items-center gap-1">{at && <Check size={13} strokeWidth={2} />}{s.label === 'Sent' && o.isCollection ? 'Ready' : s.label}</span>
            {at && <span className="block text-soft">{formatDate(at)}</span>}
          </li>
        );
      })}
    </ol>
  );
}

function NextStep({ o, onChange }: { o: SellerOrder; onChange: (o: SellerOrder) => void }) {
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);
  const [courier, setCourier] = useState('');
  const [tracking, setTracking] = useState('');
  const [receivedBy, setReceivedBy] = useState('');
  const [note, setNote] = useState('');
  const [form, setForm] = useState<'failed' | 'return' | 'report' | null>(null);
  const [kind, setKind] = useState<'cannot_fulfil' | 'other'>('cannot_fulfil');
  const can = (a: string) => o.actions.includes(a as never);

  const run = async (step: FulfilStep, body = {}, done?: string) => {
    setBusy(true);
    try { onChange(await sellerOrdersApi.step(o.number, step, body)); setForm(null); setNote(''); if (done) toast(done); }
    catch (e) { toast(e instanceof ApiError ? e.message : 'That didn’t save. Please try again.'); }
    finally { setBusy(false); }
  };
  const submit = (step: FulfilStep, body: object, done: string) => (e: FormEvent) => { e.preventDefault(); void run(step, body, done); };
  const report = async (e: FormEvent) => {
    e.preventDefault();
    if (!note.trim()) return toast('Tell VEYRA what happened.');
    setBusy(true);
    try { onChange(await sellerOrdersApi.report(o.number, kind, note.trim())); setForm(null); setNote(''); toast('VEYRA has been told and will contact you.'); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'That didn’t send. Please try again.'); }
    finally { setBusy(false); }
  };

  let main: ReactNode = null;
  if (can('confirm_stock')) {
    main = <Panel title="Check you have it" text="Find the pieces and make sure they’re in perfect condition before you confirm.">
      <Button disabled={busy} className="w-full" onClick={() => void run('confirm_stock', {}, 'Stock confirmed.')}>I have the stock</Button>
    </Panel>;
  } else if (can('accept')) {
    main = <Panel title="Accept the order" text="Accepting means you’ll prepare and send it by the date shown.">
      <Button disabled={busy} className="w-full" onClick={() => void run('accept', {}, 'Order accepted.')}>Accept order</Button>
    </Panel>;
  } else if (can('ready')) {
    main = <Panel title="Prepare it" text={o.isCollection ? 'Pack the pieces. When they’re ready, the customer is told they can collect.' : 'Pack the pieces for the courier.'}>
      <Button disabled={busy} className="w-full" onClick={() => void run('ready', {}, o.isCollection ? 'The customer has been told it’s ready.' : 'Marked ready.')}>{o.isCollection ? 'Ready for collection' : 'Packed and ready'}</Button>
    </Panel>;
  }
  if (can('dispatch')) {
    main = <Panel title={o.status === 'delivery_failed' ? 'Send it again' : 'Send it'} text="Hand it to the courier, then enter their tracking reference. The customer is emailed it.">
      <form onSubmit={submit('dispatch', { courier, trackingReference: tracking }, 'Marked as sent. The customer has been told.')} className="space-y-3">
        <Field label="Courier" optional value={courier} onChange={(e) => setCourier(e.target.value)} placeholder="e.g. Courier Guy" />
        <Field label="Tracking reference" value={tracking} onChange={(e) => setTracking(e.target.value)} />
        <Button type="submit" disabled={busy} className="w-full">Mark as sent</Button>
      </form>
    </Panel>;
  }
  if (can('deliver')) {
    main = <Panel title={o.isCollection ? 'Collected' : 'Delivered'} text={o.isCollection ? 'When the customer collects, record who took it.' : 'Once the courier confirms delivery, record who signed for it.'}>
      <form onSubmit={submit('deliver', { receivedBy }, 'Marked delivered.')} className="space-y-3">
        <Field label={o.isCollection ? 'Collected by' : 'Received by'} value={receivedBy} onChange={(e) => setReceivedBy(e.target.value)} />
        <Button type="submit" disabled={busy} className="w-full">{o.isCollection ? 'Mark collected' : 'Mark delivered'}</Button>
      </form>
      {can('delivery_failed') && <button type="button" onClick={() => setForm('failed')} className="link-drawn mt-4 text-sm">Delivery didn’t happen</button>}
    </Panel>;
  }

  return (
    <div className="space-y-4">
      {main}
      {can('return') && <button type="button" onClick={() => setForm('return')} className="link-drawn block text-sm">It came back to the store</button>}
      {form === 'failed' && <NoteForm title="Delivery didn’t happen" note={note} setNote={setNote} busy={busy} label="What happened?"
        onSubmit={submit('delivery_failed', { note }, 'Recorded. The customer has been told.')} onCancel={() => setForm(null)} />}
      {form === 'return' && <NoteForm title="Returned to the store" note={note} setNote={setNote} busy={busy} label="What happened?"
        onSubmit={submit('return', { note }, 'Recorded. VEYRA will arrange the refund.')} onCancel={() => setForm(null)} />}
      {can('report') && form !== 'report' && <button type="button" onClick={() => setForm('report')} className="link-drawn block text-sm">I can’t fulfil this order</button>}
      {form === 'report' && (
        <form onSubmit={report} className="space-y-3 border border-line p-5">
          <h2 className="display text-xl">Tell VEYRA</h2>
          <Select label="Problem" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
            <option value="cannot_fulfil">I can’t fulfil it</option><option value="other">Something else</option>
          </Select>
          <TextArea label="What happened?" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          <div className="flex gap-3"><Button type="submit" disabled={busy}>Send</Button><Button variant="outline" onClick={() => setForm(null)}>Cancel</Button></div>
        </form>
      )}
      {!o.actions.length && !main && <p className="text-sm text-soft">{o.paid ? 'Nothing to do on this order.' : 'Waiting for the customer to pay. Don’t send anything yet.'}</p>}
    </div>
  );
}

function Panel({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return <section className="border border-ink p-5"><h2 className="display text-2xl">{title}</h2><p className="mt-1 mb-4 text-sm text-soft">{text}</p>{children}</section>;
}

function NoteForm({ title, label, note, setNote, busy, onSubmit, onCancel }: { title: string; label: string; note: string; setNote: (v: string) => void;
  busy: boolean; onSubmit: (e: FormEvent) => void; onCancel: () => void }) {
  return (
    <form onSubmit={onSubmit} className="space-y-3 border border-line p-5">
      <h2 className="display text-xl">{title}</h2>
      <TextArea label={label} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} />
      <div className="flex gap-3"><Button type="submit" disabled={busy}>Save</Button><Button variant="outline" onClick={onCancel}>Cancel</Button></div>
    </form>
  );
}
