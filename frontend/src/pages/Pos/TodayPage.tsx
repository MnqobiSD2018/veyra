import { useState } from 'react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { posApi, today } from '@/services/pos';
import { Field } from '@/components/common/Field';
import { money } from '@/utils/format';

/** Takings for the day (or any period), to count the till against. This is the store's own money. */
export default function TodayPage() {
  useTitle('Takings');
  const [from, setFrom] = useState(today());
  const [to, setTo] = useState(today());
  const { data: s, loading } = useApi(() => posApi.summary(from, to || from), [from, to]);
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><h1 className="display text-4xl">Takings</h1><p className="mt-1 text-soft">Payments taken at your tills. This money is yours: it isn’t part of your VEYRA online sales or payouts.</p></div>
        <div className="flex gap-3"><Field label="From" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /><Field label="To" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
      </div>
      {!s ? <div className="skeleton mt-8 h-64" aria-busy={loading} /> : (
        <>
          <dl className="mt-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[['Takings', money(s.gross)], ['Sales', String(s.transactions)], ['Pieces sold', String(s.units)], ['Reversed', `${s.reversed.transactions} · ${money(s.reversed.amount)}`]].map(([k, v]) => (
              <div key={k} className="bg-ivory p-5"><dt className="text-sm text-soft">{k}</dt><dd className="display mt-1 text-3xl tabular-nums">{v}</dd></div>
            ))}
          </dl>
          <div className="mt-10 grid gap-10 lg:grid-cols-2">
            <Table title="By payment method" note="Count the cash drawer against the cash line." head={['Method', 'Sales', 'Amount']}
              rows={s.byPaymentMethod.map((m) => [m.method, m.transactions, money(m.amount)])} />
            <Table title="By cashier" head={['Cashier', 'Sales', 'Amount']} rows={s.byCashier.map((c) => [c.name || c.email, c.transactions, money(c.amount)])} />
            <Table title="Best sellers" head={['Product', 'Pieces', 'Amount']} rows={s.bestProducts.map((p) => [p.productName, p.units, money(p.amount)])} />
            <Table title="Best sizes and colours" head={['Piece', 'Pieces', 'Amount']} rows={s.bestVariants.map((v) => [`${v.productName}, ${v.colour}${v.size === 'One size' ? '' : ` ${v.size}`}`, v.units, money(v.amount)])} />
            <Table title="Running low" head={['Piece', 'SKU', 'Left']} rows={s.lowStock.map((r) => [`${r.productName}, ${r.colour}${r.size === 'One size' ? '' : ` ${r.size}`}`, r.sku, r.available])} />
          </div>
        </>
      )}
    </div>
  );
}

function Table({ title, note, head, rows }: { title: string; note?: string; head: string[]; rows: (string | number)[][] }) {
  return (
    <section>
      <h2 className="display text-2xl">{title}</h2>{note && <p className="text-sm text-soft">{note}</p>}
      {!rows.length ? <p className="mt-3 text-soft">Nothing yet.</p> : (
        <table className="mt-3 w-full text-sm">
          <thead className="border-b border-ink text-left text-soft"><tr>{head.map((h, i) => <th key={h} className={i ? 'py-2 text-right font-normal' : 'py-2 font-normal'}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i} className="border-b border-line">{r.map((c, j) => <td key={j} className={j ? 'py-2.5 text-right tabular-nums' : 'py-2.5'}>{c}</td>)}</tr>)}</tbody>
        </table>
      )}
    </section>
  );
}
