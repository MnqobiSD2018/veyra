import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { listingsApi, type ProductStatus } from '@/services/sellerDashboard';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { PageHead, StatusTag } from '@/components/seller/Figures';
import { cn } from '@/utils/cn';
import { money } from '@/utils/format';

const TABS: { key: '' | ProductStatus; label: string; count?: 'total' | 'active' | 'pending' | 'draft' | 'rejected' | 'archived' }[] = [
  { key: '', label: 'All', count: 'total' }, { key: 'published', label: 'Live', count: 'active' }, { key: 'pending', label: 'In review', count: 'pending' },
  { key: 'draft', label: 'Drafts', count: 'draft' }, { key: 'rejected', label: 'Need changes', count: 'rejected' }, { key: 'archived', label: 'Archived', count: 'archived' },
];

/** The store's products with what the seller needs per piece: their price and VEYRA's, review status, stock and sales. */
export default function ListingsPage() {
  useTitle('My products');
  const [params, setParams] = useSearchParams();
  const status = (params.get('status') ?? '') as '' | ProductStatus;
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => { const t = setTimeout(() => setQuery(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  // "In review" covers products approved but waiting for their price, too.
  const { data } = useApi(() => listingsApi.list({ q: query || undefined, status: status === 'pending' ? undefined : status || undefined }), [query, status]);
  const rows = data?.results.filter((r) => status !== 'pending' || r.status === 'pending' || r.status === 'approved');

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <PageHead title="My products" text="You set the supplier price you want to receive. VEYRA sets the price customers pay and checks every listing before it’s live.">
        <Button to="/seller/listings/new" className="min-h-11 px-5">Add a product</Button>
      </PageHead>
      <div className="mt-6 flex flex-wrap items-end justify-between gap-4">
        <div role="tablist" aria-label="Filter by status" className="no-scrollbar -mx-4 flex overflow-x-auto px-4 sm:mx-0 sm:px-0">
          {TABS.map((t) => (
            <button key={t.key} role="tab" type="button" aria-selected={status === t.key} onClick={() => setParams(t.key ? { status: t.key } : {})}
              className={cn('caps whitespace-nowrap border-b-2 px-3 py-2 text-[0.7rem]', status === t.key ? 'border-ink' : 'border-transparent text-soft hover:text-ink')}>
              {t.label}{data && t.count && <span className="ml-1 tabular-nums">{data.counts[t.count]}</span>}
            </button>
          ))}
        </div>
        <Field label="Search" type="search" className="w-full sm:w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or style code" />
      </div>

      {!rows ? <div className="skeleton mt-8 h-64" /> : !rows.length ? (
        <div className="mt-16 text-center"><p className="text-soft">{query || status ? 'No products match.' : 'You haven’t listed anything yet.'}</p>
          {!query && !status && <Button to="/seller/listings/new" className="mt-4">List your first product</Button>}</div>
      ) : (
        <ul className="mt-6 divide-y divide-line border-y border-line">
          {rows.map((p) => (
            <li key={p.id}>
              <Link to={`/seller/listings/${p.id}`} className="grid grid-cols-[3.75rem_1fr] gap-x-4 gap-y-3 py-4 hover:bg-ivory sm:px-2 md:grid-cols-[3.75rem_1fr_11rem_9rem_7rem]">
                <div className="relative row-span-2 h-20 w-15 overflow-hidden bg-beige md:row-span-1">{p.cover && <Photo shot={p.cover} alt="" ratio="3:4" sizes="60px" maxWidth={480} />}</div>
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2"><span className="font-medium">{p.name}</span><StatusTag status={p.status} label={p.status === 'approved' ? 'Approved, price pending' : p.statusLabel} /></p>
                  <p className="text-sm text-soft">{p.styleCode} · {p.category} · {p.colours} colour{p.colours === 1 ? '' : 's'}</p>
                  {p.status === 'rejected' && p.reviewNote && <p className="mt-1 text-sm text-sale">{p.reviewNote}</p>}
                  {(p.photosWaiting > 0 || p.photosRejected > 0) && <p className="mt-1 text-sm text-soft">{[p.photosWaiting && `${p.photosWaiting} photo${p.photosWaiting === 1 ? '' : 's'} being checked`, p.photosRejected && `${p.photosRejected} rejected`].filter(Boolean).join(' · ')}</p>}
                </div>
                <dl className="col-start-2 grid grid-cols-2 gap-x-3 text-sm md:col-start-auto md:block">
                  <div><dt className="text-soft md:sr-only">Your price</dt><dd>{p.pricing.submittedSupplierPrice != null ? p.pricing.payablePerUnit != null ? `You get ${money(p.pricing.payablePerUnit)}` : `You asked for ${money(p.pricing.submittedSupplierPrice)}` : 'No price yet'}</dd></div>
                  <div><dt className="text-soft md:sr-only">Customer price</dt><dd className="md:text-soft">{p.pricing.retailPrice != null ? `Sells at ${money(p.pricing.retailPrice)}` : p.pricing.statusLabel}</dd></div>
                </dl>
                <dl className="col-start-2 grid grid-cols-2 gap-x-3 text-sm md:col-start-auto md:block">
                  <div><dt className="text-soft md:sr-only">Stock</dt><dd className={cn(p.stock.low && p.status === 'published' && 'text-sale')}>{p.stock.available} available</dd></div>
                  <div><dt className="text-soft md:sr-only">Sold</dt><dd className="md:text-soft">{p.onlineUnits} online · {p.posUnits} in store</dd></div>
                </dl>
                <p className="col-start-2 text-sm md:col-start-auto md:text-right"><span className="link-drawn">{p.status === 'draft' || p.status === 'rejected' ? 'Continue' : 'Edit'}</span></p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
