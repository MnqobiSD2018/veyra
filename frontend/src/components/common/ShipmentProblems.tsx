import { useState, type FormEvent } from 'react';
import { ApiError } from '@/services/api';
import { ordersApi, type Order, type ProblemKind, type Shipment } from '@/services/orders';
import { useToast } from '@/context/ToastContext';
import { Button } from './Button';
import { Select, TextArea } from './Field';

const KINDS: { value: ProblemKind; label: string }[] = [
  { value: 'missing', label: 'It hasn’t arrived' },
  { value: 'delayed', label: 'It’s late' },
  { value: 'damaged', label: 'It arrived damaged or wrong' },
  { value: 'other', label: 'Something else' },
];

/** Lets a customer tell us about a missing, late or wrong parcel, per shipment. */
export function ShipmentProblems({ order, onChange }: { order: Order; onChange: (o: Order) => void }) {
  const open = order.shipments.filter((s) => s.canReport || s.openProblem);
  if (!open.length) return null;
  return (
    <section aria-labelledby="problems" className="mt-12 border-t border-line pt-8">
      <h2 id="problems" className="display text-2xl">Something not right?</h2>
      <div className="mt-4 space-y-4">
        {open.map((s) => <Problem key={s.number} order={order} shipment={s} many={order.shipments.length > 1} onChange={onChange} />)}
      </div>
    </section>
  );
}

function Problem({ order, shipment: s, many, onChange }: { order: Order; shipment: Shipment; many: boolean; onChange: (o: Order) => void }) {
  const { toast } = useToast();
  const [formOpen, setFormOpen] = useState(false);
  const [kind, setKind] = useState<ProblemKind>('missing');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const label = many ? `The pieces from ${s.sellerName}` : 'Your order';
  if (s.openProblem) {
    return <p className="text-soft">{label}: you reported a problem ({s.openProblem.toLowerCase()}). We’re looking into it and will be in touch.</p>;
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!message.trim()) return toast('Tell us what happened.');
    setBusy(true);
    try { onChange(await ordersApi.report(order, s.number, kind, message.trim())); toast('Thank you. We’ll be in touch soon.'); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'We couldn’t send that. Please try again.'); }
    finally { setBusy(false); }
  };
  if (!formOpen) {
    return <button type="button" onClick={() => setFormOpen(true)} className="link-drawn text-sm">Report a problem{many ? ` with the pieces from ${s.sellerName}` : ''}</button>;
  }
  return (
    <form onSubmit={submit} className="max-w-lg space-y-4 border border-line p-5">
      <p className="font-medium">{label}</p>
      <Select label="What’s wrong?" value={kind} onChange={(e) => setKind(e.target.value as ProblemKind)}>
        {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
      </Select>
      <TextArea label="Tell us more" value={message} onChange={(e) => setMessage(e.target.value)} maxLength={500} />
      <div className="flex gap-3"><Button type="submit" disabled={busy}>{busy ? 'Sending' : 'Send'}</Button><Button variant="outline" onClick={() => setFormOpen(false)}>Cancel</Button></div>
    </form>
  );
}
