import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { CAN, posApi } from '@/services/pos';
import { Button } from '@/components/common/Button';
import { Field, Select } from '@/components/common/Field';
import { formatDate, money } from '@/utils/format';
import { cn } from '@/utils/cn';

export default function SalesPage() {
  useTitle('Sales');
  const { user } = useAuth();
  const all = user?.store?.capabilities.includes(CAN.allSales);
  const { data: setup } = useApi(posApi.setup, []);
  const [q, setQ] = useState('');
  const [filters, setFilters] = useState({ q: '', dateFrom: '', dateTo: '', paymentMethod: '', status: '' });
  const [page, setPage] = useState(1);
  useEffect(() => { const t = setTimeout(() => { setFilters((f) => ({ ...f, q: q.trim() })); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const { data, loading } = useApi(() => posApi.sales({ ...filters, page }), [filters, page]);
  const set = (k: keyof typeof filters) => (e: { target: { value: string } }) => { setFilters((f) => ({ ...f, [k]: e.target.value })); setPage(1); };

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="display text-4xl">Sales</h1>
      <p className="mt-1 text-soft">{all ? 'Every sale recorded at your tills.' : 'The sales you recorded.'}</p>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Field label="Search" className="lg:col-span-2" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Receipt, customer, product or SKU" />
        <Field label="From" type="date" value={filters.dateFrom} onChange={set('dateFrom')} />
        <Field label="To" type="date" value={filters.dateTo} onChange={set('dateTo')} />
        <Select label="Paid by" value={filters.paymentMethod} onChange={set('paymentMethod')}>
          <option value="">Any method</option>
          {setup?.paymentMethods.map((m) => <option key={m.code} value={m.code}>{m.name.replace(/ \(.*\)$/, '')}</option>)}
        </Select>
      </div>
      <div className="mt-3 flex gap-2" role="group" aria-label="Status">
        {[['', 'All'], ['completed', 'Completed'], ['reversed', 'Reversed']].map(([v, l]) => (
          <button key={v} type="button" aria-pressed={filters.status === v} onClick={() => { setFilters((f) => ({ ...f, status: v })); setPage(1); }}
            className={cn('caps border px-3 py-2 text-[0.68rem]', filters.status === v ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>{l}</button>
        ))}
      </div>
      {loading && !data ? <div className="skeleton mt-8 h-64" /> : !data?.results.length ? <p className="mt-12 text-center text-soft">No sales match.</p> : (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full min-w-[40rem] text-left text-sm">
            <thead className="border-b border-ink text-soft"><tr><th className="py-3 font-normal">Receipt</th><th className="font-normal">When</th>{all && <th className="font-normal">Cashier</th>}<th className="font-normal">Paid by</th><th className="font-normal">Pieces</th><th className="text-right font-normal">Total</th></tr></thead>
            <tbody>
              {data.results.map((s) => (
                <tr key={s.number} className="border-b border-line hover:bg-ivory">
                  <td className="py-3"><Link to={`/seller/pos/sales/${s.number}`} className="font-medium hover:opacity-65">{s.number}</Link>{s.status === 'reversed' && <span className="ml-2 bg-ink px-1.5 py-0.5 text-[0.65rem] text-paper">REVERSED</span>}{s.customerName && <span className="block text-soft">{s.customerName}</span>}</td>
                  <td>{formatDate(s.createdAt, true)}</td>{all && <td>{s.cashier}</td>}<td>{s.paymentMethodName.replace(/ \(.*\)$/, '')}</td><td className="tabular-nums">{s.units}</td>
                  <td className={cn('text-right tabular-nums', s.status === 'reversed' && 'text-soft line-through')}>{money(s.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-5 flex items-center justify-between text-sm text-soft">
            <span>{data.count} sale{data.count === 1 ? '' : 's'}</span>
            <span className="flex gap-2">{page > 1 && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page - 1)}>Newer</Button>}{data.next && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page + 1)}>Older</Button>}</span>
          </div>
        </div>
      )}
    </div>
  );
}
