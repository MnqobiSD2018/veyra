import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { ApiError } from '@/services/api';
import { useSearchParams } from 'react-router-dom';
import { CAN, storeApi, type AdjustReason, type StockRow } from '@/services/pos';
import { Select } from '@/components/common/Field';
import { formatDate } from '@/utils/format';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { cn } from '@/utils/cn';

/** The store's stock: the same numbers the online shop and the till use. */
export default function StockPage() {
  useTitle('Stock');
  const { user } = useAuth();
  const canManage = user?.store?.capabilities.includes(CAN.stockManage);
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  const [low, setLow] = useState(useSearchParams()[0].get('low') === '1');
  const [page, setPage] = useState(1);
  const [changed, setChanged] = useState<Record<number, StockRow>>({});
  const [receiving, setReceiving] = useState<StockRow | null>(null);
  const [adjusting, setAdjusting] = useState<{ row: StockRow; damaged: boolean } | null>(null);
  const [history, setHistory] = useState<StockRow | null>(null);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const { data } = useApi(() => storeApi.stock({ q: query || undefined, low: low ? 1 : undefined, page }), [query, low, page]);
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="display text-4xl">Inventory</h1>
      <p className="mt-1 text-soft">One count for your shop and the online store. Pieces held for online orders can’t be sold at the till.</p>
      <div className="mt-6 flex flex-wrap items-end gap-3">
        <Field label="Search" type="search" className="min-w-64 flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Product, style code or SKU" />
        <button type="button" aria-pressed={low} onClick={() => { setLow(!low); setPage(1); }} className={cn('caps h-12 border px-4 text-[0.7rem]', low ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>Running low</button>
      </div>
      {!data ? <div className="skeleton mt-8 h-64" /> : !data.results.length ? <p className="mt-12 text-center text-soft">Nothing to show.</p> : (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full min-w-[44rem] text-left text-sm">
            <thead className="border-b border-ink text-soft"><tr><th className="py-3 font-normal">Piece</th><th className="font-normal">SKU</th><th className="text-right font-normal">In the shop</th><th className="text-right font-normal">Held online</th><th className="text-right font-normal">Can sell</th><th className="text-right font-normal">Damaged</th><th><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {data.results.map((r0) => {
                const r = changed[r0.id] ?? r0;
                return (
                  <tr key={r.id} className="border-b border-line">
                    <td className="py-3"><span className="font-medium">{r.product}</span><span className="block text-soft">{r.colour}{r.size !== 'One size' && `, ${r.size}`}</span></td>
                    <td>{r.sku}</td><td className="text-right tabular-nums">{r.onHand}</td><td className="text-right tabular-nums">{r.reserved}</td>
                    <td className={cn('text-right font-medium tabular-nums', r.lowStock && 'text-sale')}>{r.available}</td><td className="text-right tabular-nums">{r.damaged}</td>
                    <td className="text-right"><span className="inline-flex flex-wrap justify-end gap-x-3 gap-y-1 text-sm">
                      {canManage && <><button type="button" onClick={() => setReceiving(r)} className="link-drawn">Add stock</button>
                        <button type="button" onClick={() => setAdjusting({ row: r, damaged: false })} className="link-drawn">Adjust</button>
                        <button type="button" onClick={() => setAdjusting({ row: r, damaged: true })} className="link-drawn">Damaged</button></>}
                      <button type="button" onClick={() => setHistory(r)} className="link-drawn">History</button></span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="mt-5 flex justify-end gap-2">{page > 1 && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page - 1)}>Previous</Button>}{data.next && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page + 1)}>Next</Button>}</div>
        </div>
      )}
      {adjusting && <Adjust row={adjusting.row} damaged={adjusting.damaged} onClose={() => setAdjusting(null)} onDone={(r) => { setChanged((c) => ({ ...c, [r.id]: r })); setAdjusting(null); }} />}
      {history && <History row={history} onClose={() => setHistory(null)} />}
      {receiving && <Receive row={receiving} onClose={() => setReceiving(null)} onDone={(r) => { setChanged((c) => ({ ...c, [r.id]: r })); setReceiving(null); }} />}
    </div>
  );
}

function Receive({ row, onClose, onDone }: { row: StockRow; onClose: () => void; onDone: (r: StockRow) => void }) {
  const { toast } = useToast();
  const [qty, setQty] = useState('');
  const [ref, setRef] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const n = Number(qty);
    if (!Number.isInteger(n) || n < 1) return toast('Enter how many pieces arrived.');
    setBusy(true);
    try { const r = await storeApi.restock(row.id, n, ref.trim()); toast(`${n} added. ${r.available} can be sold now.`); onDone(r); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'We couldn’t record that. Please try again.'); setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <form onSubmit={submit} onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Receive stock" className="w-full max-w-md space-y-4 bg-paper p-6">
        <h2 className="display text-2xl">Receive stock</h2>
        <p className="text-soft">{row.product}, {row.colour}{row.size !== 'One size' && `, ${row.size}`}. {row.onHand} in the shop now.</p>
        <Field label="Pieces received" inputMode="numeric" autoFocus value={qty} onChange={(e) => setQty(e.target.value.replace(/\D/g, ''))} />
        <Field label="Delivery note or invoice" optional value={ref} onChange={(e) => setRef(e.target.value)} />
        <div className="flex gap-3"><Button type="submit" disabled={busy}>{busy ? 'Saving' : 'Add to stock'}</Button><Button variant="outline" onClick={onClose}>Cancel</Button></div>
      </form>
    </div>
  );
}

const REASONS: { value: AdjustReason; label: string }[] = [
  { value: 'count_correction', label: 'Stock count correction' }, { value: 'lost', label: 'Lost items' },
  { value: 'supplier_discrepancy', label: 'Supplier discrepancy' }, { value: 'returned', label: 'Returned items' }, { value: 'other', label: 'Other (describe it)' },
];

function Adjust({ row, damaged, onClose, onDone }: { row: StockRow; damaged: boolean; onClose: () => void; onDone: (r: StockRow) => void }) {
  const { toast } = useToast();
  const [qty, setQty] = useState('');
  const [direction, setDirection] = useState<'remove' | 'add'>('remove');
  const [reason, setReason] = useState<AdjustReason>(damaged ? 'damaged' : 'count_correction');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const n = Number(qty);
    if (!Number.isInteger(n) || n < 1) return toast('Enter how many pieces.');
    if (reason === 'other' && !note.trim()) return toast('Describe the reason.');
    const change = damaged || direction === 'remove' ? -n : n;
    setBusy(true);
    try { const r = await storeApi.adjust(row.id, change, reason, note.trim()); toast(damaged ? `${n} moved to damaged.` : 'Stock adjusted.'); onDone(r); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'We couldn’t record that. Please try again.'); setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <form onSubmit={submit} onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={damaged ? 'Record damaged stock' : 'Adjust stock'} className="w-full max-w-md space-y-4 bg-paper p-6">
        <h2 className="display text-2xl">{damaged ? 'Record damaged stock' : 'Adjust stock'}</h2>
        <p className="text-soft">{row.product}, {row.colour}{row.size !== 'One size' && `, ${row.size}`}. {row.onHand} on hand, {row.reserved} held for orders.</p>
        {damaged ? <p className="text-sm">Damaged pieces move out of sellable stock and are kept apart, so they’re never sold by mistake.</p> : (
          <div role="radiogroup" aria-label="Add or remove" className="flex border border-line text-sm">
            {(['remove', 'add'] as const).map((d) => <button key={d} type="button" role="radio" aria-checked={direction === d} onClick={() => setDirection(d)} className={cn('flex-1 py-2', direction === d && 'bg-ink text-paper')}>{d === 'remove' ? 'Remove pieces' : 'Add pieces'}</button>)}
          </div>
        )}
        <Field label="Pieces" inputMode="numeric" autoFocus value={qty} onChange={(e) => setQty(e.target.value.replace(/\D/g, ''))} />
        {!damaged && <Select label="Reason" value={reason} onChange={(e) => setReason(e.target.value as AdjustReason)}>{REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</Select>}
        <Field label="Note" optional={reason !== 'other'} value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} />
        <div className="flex gap-3"><Button type="submit" disabled={busy}>{busy ? 'Saving' : 'Save'}</Button><Button variant="outline" onClick={onClose}>Cancel</Button></div>
      </form>
    </div>
  );
}

function History({ row, onClose }: { row: StockRow; onClose: () => void }) {
  const [page, setPage] = useState(1);
  const { data } = useApi(() => storeApi.history(row.id, page), [row.id, page]);
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Stock history" className="max-h-[85dvh] w-full max-w-2xl overflow-y-auto bg-paper p-6">
        <div className="flex items-start justify-between gap-4"><div><h2 className="display text-2xl">Stock history</h2><p className="text-soft">{row.product}, {row.colour}{row.size !== 'One size' && `, ${row.size}`} · {row.sku}</p></div>
          <Button variant="outline" className="min-h-10 px-4" onClick={onClose}>Close</Button></div>
        {!data ? <div className="skeleton mt-6 h-40" /> : !data.results.length ? <p className="mt-6 text-soft">No movements yet.</p> : (
          <table className="mt-6 w-full text-left text-sm">
            <thead className="text-soft"><tr className="border-b border-ink"><th className="py-2 font-normal">When</th><th className="font-normal">What</th><th className="text-right font-normal">Change</th><th className="text-right font-normal">After</th></tr></thead>
            <tbody>{data.results.map((m) => (
              <tr key={m.id} className="border-b border-line align-top">
                <td className="py-2 pr-3 whitespace-nowrap">{formatDate(m.createdAt, true)}</td>
                <td className="pr-3">{m.typeLabel}{m.bucket !== 'on_hand' && <span className="text-soft"> ({m.bucket.replace('_', ' ')})</span>}<span className="block text-soft">{[m.reason, m.reference, m.user].filter(Boolean).join(' · ')}</span></td>
                <td className={cn('text-right tabular-nums', m.quantityChange < 0 && 'text-sale')}>{m.quantityChange > 0 ? `+${m.quantityChange}` : m.quantityChange}</td>
                <td className="text-right tabular-nums">{m.newQuantity}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
        <div className="mt-4 flex justify-end gap-2">{page > 1 && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page - 1)}>Newer</Button>}{data?.next && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page + 1)}>Older</Button>}</div>
      </div>
    </div>
  );
}
