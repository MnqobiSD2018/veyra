import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { sellerOrdersApi, type OrderTab } from '@/services/seller';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { formatDate, money, plural } from '@/utils/format';
import { cn } from '@/utils/cn';

const TABS: { tab: OrderTab; label: string; empty: string }[] = [
  { tab: 'new', label: 'New', empty: 'No new orders. When a customer pays, the order appears here for you to confirm.' },
  { tab: 'preparing', label: 'Preparing', empty: 'Nothing being prepared.' },
  { tab: 'dispatched', label: 'On the way', empty: 'Nothing on the way.' },
  { tab: 'delivered', label: 'Delivered', empty: 'Nothing delivered yet.' },
  { tab: 'problems', label: 'Problems', empty: 'No problems. Good.' },
  { tab: 'closed', label: 'Cancelled and returned', empty: 'Nothing cancelled or returned.' },
];

/** The store's online orders, sold through VEYRA. Only this store's part of each order is shown. */
export default function OrdersPage() {
  useTitle('Online orders');
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find((t) => t.tab === params.get('tab'))?.tab ?? 'new');
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 300); return () => clearTimeout(t); }, [q]);
  const { data } = useApi(() => sellerOrdersApi.list(tab, query, page), [tab, query, page]);
  const empty = TABS.find((t) => t.tab === tab)!.empty;

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display text-4xl">Online orders</h1>
          <p className="mt-1 max-w-xl text-soft">Paid orders for your pieces on VEYRA. Confirm the stock and accept each one, then send it and record the tracking.</p>
        </div>
        <Field label="Search" type="search" className="w-full sm:w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Order, customer or SKU" />
      </div>
      <div className="mt-6 flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label="Order status">
        {TABS.map((t) => {
          const n = data?.counts[t.tab];
          return (
            <button key={t.tab} type="button" role="tab" aria-selected={tab === t.tab} onClick={() => { setParams(t.tab === 'new' ? {} : { tab: t.tab }); setPage(1); }}
              className={cn('caps flex shrink-0 items-center gap-2 border px-3 py-2 text-[0.68rem]', tab === t.tab ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>
              {t.label}{!!n && <span className={cn('min-w-5 px-1 text-center tabular-nums', tab === t.tab ? 'bg-paper text-ink' : t.tab === 'problems' || t.tab === 'new' ? 'bg-ink text-paper' : 'bg-ivory')}>{n}</span>}
            </button>
          );
        })}
      </div>
      {!data ? <div className="skeleton mt-8 h-64" /> : !data.results.length ? <p className="mt-16 text-center text-soft">{query ? 'No orders match.' : empty}</p> : (
        <ul className="mt-6 divide-y divide-line border-y border-line">
          {data.results.map((o) => {
            const units = o.lines.reduce((n, l) => n + l.quantity, 0);
            const problem = o.issues.some((i) => !i.resolvedAt) || o.status === 'delivery_failed';
            return (
              <li key={o.number}>
                <Link to={`/seller/orders/${o.number}`} className="flex items-center gap-4 py-4 hover:bg-ivory sm:px-2">
                  <div className="flex shrink-0 -space-x-6">
                    {o.lines.slice(0, 3).map((l) => <div key={l.id} className="relative h-16 w-12 overflow-hidden border border-paper bg-beige">{l.photoId && <Photo shot={l.photoId} alt="" ratio="3:4" sizes="48px" maxWidth={160} />}</div>)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{o.number}{problem && <span className="ml-2 bg-ink px-1.5 py-0.5 text-[0.65rem] text-paper">NEEDS ATTENTION</span>}</p>
                    <p className="truncate text-sm text-soft">{plural(units, 'piece')} · {o.customerName}, {o.city} · {o.deliveryMethod}</p>
                  </div>
                  <div className="hidden text-right text-sm sm:block">
                    <p>{o.statusLabel}</p>
                    <p className="text-soft">{o.dispatchBy ? `Send by ${formatDate(o.dispatchBy)}` : formatDate(o.placedAt)}</p>
                  </div>
                  <p className="w-20 text-right tabular-nums">{money(o.sellerPayable)}</p>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
      {data && (data.next || page > 1) && (
        <div className="mt-5 flex justify-end gap-2">{page > 1 && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page - 1)}>Newer</Button>}{data.next && <Button variant="outline" className="min-h-10 px-4" onClick={() => setPage(page + 1)}>Older</Button>}</div>
      )}
      <p className="mt-8 text-sm text-soft">Amounts are what VEYRA pays you for each order. See them under Payouts.</p>
    </div>
  );
}
