import { useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { ApiError } from '@/services/api';
import { CAN, posApi, type Sale } from '@/services/pos';
import { Button } from '@/components/common/Button';
import { TextArea } from '@/components/common/Field';
import { ChoiceCard } from '@/components/common/ChoiceCard';
import { formatDate } from '@/utils/format';
import { Receipt, ReceiptActions } from './Receipt';

const STOCK = [
  { value: 'restock', title: 'Back on sale', detail: 'The pieces came back unworn. They go back into stock.' },
  { value: 'damaged', title: 'Returned damaged', detail: 'Kept apart as damaged stock, not sold again.' },
  { value: 'none', title: 'Not returned', detail: 'The customer kept the pieces. Stock doesn’t change.' },
] as const;

export default function SaleDetail() {
  const { number = '' } = useParams();
  useTitle(`Receipt ${number}`);
  const { user } = useAuth();
  const { toast } = useToast();
  const { data, notFound } = useApi(() => posApi.sale(number), [number]);
  const [changed, setChanged] = useState<Sale | null>(null);
  const [reversing, setReversing] = useState(false);
  const [reason, setReason] = useState('');
  const [stock, setStock] = useState<(typeof STOCK)[number]['value']>('restock');
  const [busy, setBusy] = useState(false);
  const sale = changed ?? data;
  const back = <Link to="/seller/pos/sales" className="link-drawn text-sm print:hidden">Back to sales</Link>;
  if (notFound) return <div className="px-6 py-10">{back}<p className="mt-6">No sale with that receipt number, or it isn’t one you can see.</p></div>;
  if (!sale || !user?.store) return <div className="skeleton m-6 h-96" />;
  const canReverse = user.store.capabilities.includes(CAN.reverse) && sale.status === 'completed';

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!reason.trim()) return toast('Say why the sale is being reversed.');
    if (!window.confirm(`Reverse sale ${sale.number}? This can’t be undone.`)) return;
    setBusy(true);
    try { setChanged(await posApi.reverse(sale.number, reason.trim(), stock)); setReversing(false); toast('Sale reversed.'); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'We couldn’t reverse the sale. Please try again.'); }
    finally { setBusy(false); }
  };

  return (
    <div className="mx-auto grid w-full max-w-5xl gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_22rem]">
      <div className="print:hidden">
        {back}
        <h1 className="display mt-4 text-4xl">Sale {sale.number}</h1>
        <p className="mt-1 text-soft">{formatDate(sale.createdAt, true)} · {sale.cashier} · {sale.location}</p>
        {sale.status === 'reversed' && (
          <p className="mt-6 border-l-2 border-ink pl-4">Reversed {sale.reversedAt && formatDate(sale.reversedAt, true)} by {sale.reversedBy}. {sale.reversalReason}
            <span className="block text-sm text-soft">Pieces: {STOCK.find((s) => s.value === sale.stockOnReversal)?.title.toLowerCase()}.</span></p>
        )}
        <div className="mt-6"><ReceiptActions number={sale.number} /></div>
        {canReverse && !reversing && <button type="button" onClick={() => setReversing(true)} className="link-drawn mt-8 text-sm">Reverse this sale</button>}
        {reversing && (
          <form onSubmit={submit} className="mt-8 space-y-4 border border-line p-5">
            <h2 className="display text-2xl">Reverse this sale</h2>
            <p className="text-sm text-soft">Use this for a refund or a sale recorded by mistake. The sale stays on record, marked reversed.</p>
            <TextArea label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: customer returned it, wrong size rung up" />
            <div role="radiogroup" aria-label="What happened to the pieces" className="space-y-2">
              {STOCK.map((s) => <ChoiceCard key={s.value} name="stock" value={s.value} checked={stock === s.value} onChange={() => setStock(s.value)} title={s.title} detail={s.detail} />)}
            </div>
            <div className="flex gap-3"><Button type="submit" disabled={busy}>{busy ? 'Reversing' : 'Reverse sale'}</Button><Button variant="outline" onClick={() => setReversing(false)}>Keep it</Button></div>
          </form>
        )}
      </div>
      <div className="bg-ivory p-4 print:bg-paper print:p-0"><Receipt sale={sale} store={user.store.name} /></div>
    </div>
  );
}
