import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { Photo } from '@/components/common/Photo';
import { Field, Select, TextArea } from '@/components/common/Field';
import { Button } from '@/components/common/Button';
import {
  Act, Block, Chips, errorText, Facts, Head, Notice, num, Pager, Panel, Resource, Search, SubNav, Table, Tag, usd, useData, useList, when, type Row,
} from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

function ProductNav() {
  const can = useCan();
  return <SubNav items={[
    ...(can(CAP.products) ? [{ to: '/admin/products', label: 'Products' }, { to: '/admin/products/collections', label: 'Collections' }] : []),
    ...(can(CAP.reviews) ? [{ to: '/admin/products/reviews', label: 'Customer reviews' }] : []),
    ...(can(CAP.pricing) ? [{ to: '/admin/pricing', label: 'Pricing approvals' }] : []),
  ]} />;
}

const P_STATUSES = [
  { value: 'pending', label: 'Waiting for review' }, { value: 'approved', label: 'Approved, price pending' }, { value: 'published', label: 'Live' },
  { value: 'rejected', label: 'Rejected' }, { value: 'draft', label: 'Drafts' }, { value: 'archived', label: 'Removed or archived' }, { value: '', label: 'All' },
];
const VERB: Record<string, { label: string; ask?: string; required?: boolean; primary?: boolean }> = {
  approve: { label: 'Approve', primary: true }, reject: { label: 'Reject', ask: 'What the seller needs to change', required: true },
  publish: { label: 'Put on sale' }, archive: { label: 'Remove from the shop', ask: 'Why it is removed (shown to the seller)', required: true },
  return_to_draft: { label: 'Back to draft' }, submit: { label: 'Send for review' },
};

/** Product management (Part 11): the review queue, every listing, and featuring. */
export default function ProductsPage() {
  const [params] = useSearchParams();
  const can = useCan();
  const list = useList('manage/catalogue/products/', { status: params.get('status') ?? (can(CAP.products) ? 'pending' : ''), q: '', flag: '' });
  const [open, setOpen] = useState<string | null>(null);
  if (!can(CAP.products)) return <div className="space-y-6"><Head title="Product management" /><ProductNav /><Notice>Your role covers customer reviews only.</Notice></div>;
  return (
    <div className="space-y-6">
      <Head title="Product management" text="Check each listing’s text, colours, sizes and photos before approving. A product goes on sale once both it and its price are approved." />
      <ProductNav />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status ?? '')} onChange={(v) => list.set({ status: v })} options={P_STATUSES} />
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <select aria-label="Show only" value={String(list.query.flag)} onChange={(e) => list.set({ flag: e.target.value })} className="h-10 border border-line bg-paper px-2 text-sm">
            <option value="">All products</option><option value="featured">Featured</option><option value="new">New arrivals</option><option value="best_seller">Best sellers</option>
          </select>
          <Search value={String(list.query.q ?? '')} onChange={(v) => list.set({ q: v })} placeholder="Name, style code, store or brand" />
        </div>
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.id)} empty="No products here."
        columns={[
          { key: 'name', label: 'Product', render: (r) => <>{r.name}<span className="block text-xs text-soft">{r.styleCode} · {r.category}</span></> },
          { key: 'store', label: 'Store' },
          { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> },
          { key: 'pricingStatus', label: 'Price', render: (r) => <>{r.price ? usd(r.price) : '–'}<span className="block text-xs text-soft">{r.pricingStatus}</span></> },
          { key: 'flags', label: 'Shown as', render: (r) => [r.isFeatured && 'Featured', r.isNew && 'New', r.isBestSeller && 'Best seller'].filter(Boolean).join(', ') || '–' },
          { key: 'submittedAt', label: 'Sent', render: (r) => when(r.submittedAt, false) },
        ]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={open !== null} onClose={() => setOpen(null)} title="Product">{open && <ProductDetail id={open} onChange={list.reload} />}</Panel>
    </div>
  );
}

function ProductDetail({ id, onChange }: { id: string; onChange: () => void }) {
  const { toast } = useToast();
  const { data: p, reload, setData } = useData<Row>(`manage/catalogue/products/${id}/`);
  const { data: photos } = useData<Row>(`manage/product-photos/${id}/`);
  if (!p) return <div className="skeleton h-64" />;
  const flag = async (key: string, value: boolean) => {
    try { setData(await api.patch<Row>(`manage/catalogue/products/${id}/`, { [key]: value })); toast('Saved.'); onChange(); } catch (err) { toast(errorText(err)); }
  };
  return (
    <>
      <div><div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{p.name}</h2><Tag status={p.status} /></div>
        <p className="mt-1 text-sm text-soft">{p.styleCode} · {p.store} · {p.brand} · {p.category}</p></div>
      <div className="flex flex-wrap gap-2">
        {p.actions.map((a: string) => {
          const v = VERB[a] ?? { label: a };
          return <Act key={a} label={v.label} variant={v.primary ? 'primary' : 'outline'} onDone={() => { void reload(); onChange(); }}
            run={(input) => api.post(`manage/catalogue/products/${id}/${a}/`, input)} done={`${v.label}: done.`}
            ask={v.ask ? { title: v.label, field: 'note', fieldLabel: v.ask, required: v.required, confirm: v.label } : undefined} />;
        })}
        <a className="self-center px-2 text-sm underline" href={`/product/${p.slug}`} target="_blank" rel="noreferrer">View in the shop</a>
      </div>
      {p.missing?.length > 0 && <Notice tone="alert">Before approval: {p.missing.join(' ')}</Notice>}
      {p.reviewNote && <Notice>Last note to the seller: {p.reviewNote}</Notice>}
      <Block title="Shown on the site">
        <div className="flex flex-wrap gap-5 text-sm">
          {[['isFeatured', 'Featured on the homepage'], ['isNew', 'New arrival'], ['isBestSeller', 'Best seller']].map(([k, l]) => (
            <label key={k} className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-ink" checked={!!p[k]} onChange={(e) => void flag(k.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`), e.target.checked)} />{l}</label>
          ))}
        </div>
      </Block>
      <Block title="Photographs">
        {photos ? photos.colours.map((c: Row) => (
          <div key={c.id} className="mb-4">
            <p className="mb-2 flex items-center gap-2 text-sm"><span className="size-4 border border-line" style={{ background: c.hex }} />{c.name}<span className="text-soft">· {c.inShop} in the shop</span></p>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
              {c.photos.length ? c.photos.map((ph: Row) => (
                <figure key={ph.id} className="text-xs">
                  <div className="relative aspect-[3/4] bg-ivory">{ph.preview ? <Photo shot={ph.preview} alt={`${c.name} photo`} ratio="3:4" sizes="160px" maxWidth={480} /> : <span className="absolute inset-0 grid place-items-center text-soft">No preview</span>}</div>
                  <figcaption className="mt-1"><Tag status={ph.status} label={ph.statusLabel} /></figcaption>
                </figure>)) : <p className="col-span-full text-sm text-sale">No photographs for this colour.</p>}
            </div>
          </div>)) : <div className="skeleton h-40" />}
        <a href="/admin/images" className="text-sm underline">Open image moderation</a>
      </Block>
      <Block title="Listing">
        <Facts items={[
          ['Department', p.department], ['Type', p.productType], ['Material', p.material], ['Tags', (p.tags ?? []).join(', ')],
          ['Colours and sizes', p.colours.map((c: Row) => `${c.name}: ${c.sizes.join(', ')}`).join(' · ')],
          ['Weight', p.weightG ? `${p.weightG} g` : ''], ['Package', p.packageLengthCm ? `${p.packageLengthCm} × ${p.packageWidthCm} × ${p.packageHeightCm} cm` : ''],
          ['Dispatch', `${p.dispatchDays} working days`], ['Note for VEYRA', p.fulfilmentNote], ['Price', p.price ? `${usd(p.price)} (${p.pricingStatus})` : p.pricingStatus],
        ]} />
        <p className="mt-4 text-sm whitespace-pre-line">{p.description}</p>
      </Block>
      {p.measurements?.length > 0 && <Block title="Measurements (cm)">
        <Table rowKey="size" rows={p.measurements.map((m: Row, i: number) => ({ ...m, id: i }))} columns={[
          { key: 'size', label: 'Size' }, { key: 'name', label: 'Measurement' }, { key: 'valueCm', label: 'cm', align: 'right' }]} />
      </Block>}
    </>
  );
}

// ------------------------------------------------------------------ collections

export function CollectionsPage() {
  const { toast } = useToast();
  const [open, setOpen] = useState<Row | null>(null);
  const [adding, setAdding] = useState('');
  const { data: found } = useData<Row>(adding.length > 1 ? 'manage/catalogue/products/' : null, { q: adding, status: 'published' });
  const refresh = async (id: number) => setOpen(await api.get<Row>(`manage/catalogue/collections/${id}/`));
  return (
    <div className="space-y-6">
      <Head title="Product management" text="Curated collections appear on the collections page and feed homepage rows when unlisted." />
      <ProductNav />
      <Resource path="manage/catalogue/collections/" newLabel="New collection" title={(r) => r.title}
        columns={[{ key: 'title', label: 'Collection' }, { key: 'slug', label: 'Address', render: (r) => `/collections/${r.slug}` },
          { key: 'products', label: 'Products', align: 'right', render: (r) => num(r.products?.length ?? 0) },
          { key: 'isListed', label: 'Listed', render: (r) => (r.isListed ? 'Yes' : 'No') }, { key: 'position', label: 'Order', align: 'right' }]}
        fields={[{ name: 'title', label: 'Title' }, { name: 'slug', label: 'Address (slug)', hint: 'Lower case, hyphens, e.g. summer-linen' },
          { name: 'intro', label: 'Introduction', type: 'textarea', optional: true }, { name: 'photoId', label: 'Header photo', optional: true, hint: 'A photo key or id from Website content' },
          { name: 'focus', label: 'Photo focus', optional: true, hint: 'e.g. 50% 30%' }, { name: 'position', label: 'Order', type: 'number' },
          { name: 'isListed', label: 'Show in the collections list', type: 'bool' }]} />
      <Block title="Products in a collection">
        <CollectionPicker onPick={(c) => void refresh(c.id)} />
        {open && (
          <div className="mt-4 space-y-3">
            <p className="font-medium">{open.title}</p>
            <ul className="divide-y divide-line border-y border-line text-sm">
              {open.products.map((p: Row) => (
                <li key={p.id} className="flex items-center justify-between gap-3 py-2">{p.name} <span className="text-soft">{p.styleCode}</span>
                  <Act small label="Remove" run={() => api.post(`manage/catalogue/collections/${open.id}/items/${p.id}/remove/`)} onDone={setOpen} done="Removed." /></li>))}
              {!open.products.length && <li className="py-2 text-soft">No products yet.</li>}
            </ul>
            <Field label="Add a live product" placeholder="Search by name or style code" value={adding} onChange={(e) => setAdding(e.target.value)} />
            {found?.results?.slice(0, 6).map((p: Row) => (
              <button key={p.id} type="button" className="block w-full border-b border-line py-2 text-left text-sm hover:bg-ivory"
                onClick={async () => { try { setOpen(await api.post<Row>(`manage/catalogue/collections/${open.id}/items/`, { product: Number(p.id) })); toast(`${p.name} added.`); setAdding(''); } catch (err) { toast(errorText(err)); } }}>
                {p.name} <span className="text-soft">{p.styleCode} · {p.store}</span></button>))}
          </div>
        )}
      </Block>
    </div>
  );
}

function CollectionPicker({ onPick }: { onPick: (c: Row) => void }) {
  const { data } = useData<Row[]>('manage/catalogue/collections/');
  return (
    <Select label="Collection" defaultValue="" onChange={(e) => { const c = data?.find((x) => String(x.id) === e.target.value); if (c) onPick(c); }}>
      <option value="" disabled>Choose a collection</option>{data?.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
    </Select>
  );
}

// ------------------------------------------------------------------ reviews

const REVIEW_REASONS = [
  { value: 'off_topic', label: 'Not about the product' }, { value: 'personal_data', label: 'Contains personal details' },
  { value: 'offensive', label: 'Offensive or abusive' }, { value: 'promotional', label: 'Advertising or links' },
  { value: 'delivery', label: 'About delivery or service, not the product' }, { value: 'other', label: 'Other' },
];

export function ReviewsPage() {
  const list = useList('manage/reviews/', { status: 'pending', search: '' });
  return (
    <div className="space-y-6">
      <Head title="Product management" text="Only customers whose piece was delivered can review it. Every review is read before it is published." />
      <ProductNav />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
          { value: 'pending', label: 'To read' }, { value: 'published', label: 'Published' }, { value: 'rejected', label: 'Not published' }, { value: 'hidden', label: 'Hidden' }, { value: '', label: 'All' }]} />
        <Search value={String(list.query.search)} onChange={(v) => list.set({ search: v })} placeholder="Product or words in the review" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      {list.loading && !list.data ? <div className="skeleton h-40" /> : (
        <ul className="divide-y divide-line border-y border-line">
          {list.data?.results.map((r: Row) => (
            <li key={r.id} className="space-y-2 py-4">
              <div className="flex flex-wrap items-center gap-3"><span aria-label={`${r.rating} out of 5`}>{'★'.repeat(r.rating)}<span className="text-line">{'★'.repeat(5 - r.rating)}</span></span>
                <span className="font-medium">{r.title}</span><Tag status={r.status} label={r.statusLabel} /></div>
              <p className="text-sm whitespace-pre-line">{r.body}</p>
              <p className="text-xs text-soft">{r.product?.name ?? r.product} · {r.colour} {r.size} · {r.displayName} ({r.customer}) · order {r.orderNumber} · {when(r.createdAt)}</p>
              <div className="flex flex-wrap gap-2">
                {r.status !== 'published' && <Act small variant="primary" label="Publish" run={() => api.post(`manage/reviews/${r.id}/publish/`)} onDone={list.reload} done="Published." />}
                {r.status === 'pending' && <Act small label="Don’t publish" run={(i) => api.post(`manage/reviews/${r.id}/reject/`, i)} onDone={list.reload} done="Not published."
                  ask={{ title: 'Don’t publish this review', field: 'reason', options: REVIEW_REASONS, note: 'note', confirm: 'Don’t publish' }} />}
                {r.status === 'published' && <Act small label="Hide" run={(i) => api.post(`manage/reviews/${r.id}/hide/`, i)} onDone={list.reload} done="Hidden."
                  ask={{ title: 'Hide this review', field: 'reason', options: REVIEW_REASONS, note: 'note', confirm: 'Hide' }} />}
              </div>
            </li>))}
          {list.data && !list.data.results.length && <li className="py-10 text-center text-soft">No reviews here.</li>}
        </ul>)}
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
    </div>
  );
}

// ------------------------------------------------------------------ images

export function ImagesPage() {
  const list = useList('manage/photos/', { status: 'pending_moderation', page_size: 24 });
  const { data: reasons } = useData<Row[]>('manage/photo-reasons/');
  const { data: usage } = useData<Row>('manage/photos/usage/');
  return (
    <div className="space-y-6">
      <Head title="Image moderation" text="Every seller photo is checked by a person. Reject with a reason the seller can act on; originals are never changed." />
      <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
        { value: 'pending_moderation', label: 'To review' }, { value: 'failed', label: 'Couldn’t be processed' }, { value: 'approved', label: 'Approved' },
        { value: 'rejected', label: 'Rejected' }, { value: '', label: 'All' }]} />
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      {list.loading && !list.data ? <div className="skeleton h-64" /> : list.data?.results.length ? (
        <ul className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
          {list.data.results.map((ph: Row) => (
            <li key={ph.id} className="border border-line">
              <div className="relative aspect-[3/4] bg-ivory">{ph.preview ? <Photo shot={ph.preview} alt={`${ph.product?.name} in ${ph.colourName}`} ratio="3:4" sizes="(min-width: 1280px) 30vw, (min-width: 640px) 45vw, 90vw" maxWidth={828} />
                : <span className="absolute inset-0 grid place-items-center text-soft">No preview yet</span>}</div>
              <div className="space-y-2 p-3 text-sm">
                <p className="font-medium">{ph.product?.name} <span className="font-normal text-soft">· {ph.colourName}</span></p>
                <p className="text-xs text-soft">{ph.store} · {ph.width}×{ph.height}px · {when(ph.createdAt)}</p>
                <Tag status={ph.status} label={ph.statusLabel} />
                {ph.checks?.filter((c: Row) => c.level !== 'ok').map((c: Row) => <p key={c.key} className={c.level === 'error' ? 'text-sale' : 'text-soft'}>{c.message}</p>)}
                {ph.rejectionLabel && <p className="text-sale">{ph.rejectionLabel}{ph.rejectionNote && `: ${ph.rejectionNote}`}</p>}
                <div className="flex flex-wrap gap-2 pt-1">
                  {['pending_moderation', 'failed', 'processed'].includes(ph.status) && ph.preview && <Act small variant="primary" label="Approve" run={() => api.post(`manage/photos/${ph.id}/approve/`)} onDone={list.reload} done="Approved." />}
                  {ph.status !== 'rejected' && ph.status !== 'removed' && <Act small label="Reject" run={(i) => api.post(`manage/photos/${ph.id}/reject/`, i)} onDone={list.reload} done="Rejected. The seller has been told why."
                    ask={{ title: 'Reject this photo', field: 'reason', options: (reasons ?? []).map((r) => ({ value: r.value, label: r.label })), note: 'note', confirm: 'Reject' }} />}
                  {['failed', 'approved', 'processed', 'pending_moderation'].includes(ph.status) && <Act small label="Reprocess" run={() => api.post(`manage/photos/${ph.id}/reprocess/`)} onDone={list.reload} done="Sent for reprocessing." />}
                  <a className="self-center text-xs underline" href={`/api/v1/manage/photos/${ph.id}/original/`} target="_blank" rel="noreferrer">Original</a>
                </div>
              </div>
            </li>))}
        </ul>) : <p className="border border-dashed border-line px-4 py-10 text-center text-soft">No photos here.</p>}
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      {(usage?.results?.length ?? 0) > 0 && <Block title="Processing by month">
        <Table rowKey="month" rows={usage!.results.map((u: Row, i: number) => ({ ...u, id: i }))} columns={[
          { key: 'month', label: 'Month' }, { key: 'provider', label: 'Provider' }, { key: 'processed', label: 'Processed', align: 'right' },
          { key: 'failed', label: 'Failed', align: 'right' }, { key: 'averageMs', label: 'Average time', align: 'right', render: (u) => (u.averageMs ? `${(u.averageMs / 1000).toFixed(1)} s` : '–') }]} />
      </Block>}
    </div>
  );
}

// ------------------------------------------------------------------ pricing (31.3)

export function PricingPage() {
  const [tab, setTab] = useState<'requests' | 'prices' | 'rules'>('requests');
  return (
    <div className="space-y-6">
      <Head title="Pricing approvals" text="Sellers send supplier prices; VEYRA sets the customer price. Approved prices apply to new orders only, never to orders already placed." />
      <Chips value={tab} onChange={(v) => setTab(v as typeof tab)} options={[{ value: 'requests', label: 'Price requests' }, { value: 'prices', label: 'Prices in force' }, { value: 'rules', label: 'Default markups' }]} />
      {tab === 'requests' && <PriceRequests />}
      {tab === 'prices' && <PricesInForce />}
      {tab === 'rules' && <Resource path="manage/pricing/markup-rules/" newLabel="New markup rule" title={(r) => r.name} canDelete={false}
        describe="Default markups only propose a price; each price is still approved by a person. One rule has no category: it is the fallback."
        columns={[{ key: 'name', label: 'Rule' }, { key: 'categoryName', label: 'Category', render: (r) => r.categoryName || 'All other categories' },
          { key: 'value', label: 'Markup', align: 'right', render: (r) => (r.markupType === 'percent' ? `${r.value}%` : usd(r.value)) }, { key: 'isActive', label: 'Active', render: (r) => (r.isActive ? 'Yes' : 'No') }]}
        fields={[{ name: 'name', label: 'Name' }, { name: 'category', label: 'Category id', type: 'number', optional: true, hint: 'Empty for the fallback rule' },
          { name: 'markupType', label: 'Markup type', type: 'select', options: [{ value: 'percent', label: 'Percentage of the supplier price' }, { value: 'fixed', label: 'Fixed amount' }] },
          { name: 'value', label: 'Value', type: 'number' }, { name: 'isActive', label: 'Active', type: 'bool' }]} />}
    </div>
  );
}

function PriceRequests() {
  const list = useList('manage/pricing/requests/', { status: 'pending' });
  const [open, setOpen] = useState<Row | null>(null);
  return (
    <>
      <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
        { value: 'pending', label: 'Waiting' }, { value: 'scheduled', label: 'Approved, starts later' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Rejected' }, { value: '', label: 'All' }]} />
      <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No price requests here." columns={[
        { key: 'product', label: 'Product', render: (r) => <>{r.product}<span className="block text-xs text-soft">{r.styleCode} · {r.seller}</span></> },
        { key: 'supplierPrice', label: 'Supplier price', align: 'right', render: (r) => usd(r.supplierPrice) },
        { key: 'proposed', label: 'Proposed markup', align: 'right', render: (r) => (r.proposed ? (r.proposed.markupType === 'percent' ? `${r.proposed.markupValue}%` : usd(r.proposed.markupValue)) : '–') },
        { key: 'calc', label: 'Customer price', align: 'right', render: (r) => usd(r.finalRetail ?? r.proposed?.retailPrice) },
        { key: 'current', label: 'Now', align: 'right', render: (r) => usd(r.currentRetail) },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'createdAt', label: 'Sent', render: (r) => when(r.createdAt, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open?.product ?? 'Price'}>{open && <PriceDecision req={open} onDone={() => { setOpen(null); void list.reload(); }} />}</Panel>
    </>
  );
}

function PriceDecision({ req, onDone }: { req: Row; onDone: () => void }) {
  const { toast } = useToast();
  const [type, setType] = useState(req.proposed?.markupType ?? 'percent');
  const [value, setValue] = useState(String(req.proposed?.markupValue ?? '30'));
  const [final, setFinal] = useState('');
  const [why, setWhy] = useState('');
  const [compare, setCompare] = useState('');
  const [preview, setPreview] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => { api.post<Row>('manage/pricing/requests/preview/', { supplierPrice: req.supplierPrice, markupType: type, markupValue: value || '0' }).then(setPreview, () => setPreview(null)); }, 250);
    return () => clearTimeout(t);
  }, [type, value, req.supplierPrice]);
  const approve = async () => {
    setBusy(true);
    try {
      await api.post(`manage/pricing/requests/${req.id}/approve/`, { markupType: type, markupValue: value, ...(final ? { finalRetail: final, overrideReason: why } : {}), ...(compare ? { compareAtPrice: compare } : {}) });
      toast('Price approved.'); onDone();
    } catch (err) { toast(errorText(err)); } finally { setBusy(false); }
  };
  const pending = req.status === 'pending';
  return (
    <>
      <Facts items={[['Product', `${req.product} (${req.styleCode})`], ['Seller', req.seller], ['Supplier price', usd(req.supplierPrice)], ['Seller’s note', req.supplierNote],
        ['Current customer price', usd(req.currentRetail)], ['Status', req.status], ['Reviewed', req.reviewedBy ? `${req.reviewedBy}, ${when(req.reviewedAt)}` : ''], ['Note', req.reviewNote]]} />
      {pending && <Block title="Decide">
        <div className="grid gap-4 sm:grid-cols-2">
          <Select label="Markup" value={type} onChange={(e) => setType(e.target.value)}><option value="percent">Percentage</option><option value="fixed">Fixed amount</option></Select>
          <Field label={type === 'percent' ? 'Markup %' : 'Markup ($)'} type="number" step="any" value={value} onChange={(e) => setValue(e.target.value)} />
        </div>
        {preview && <p className="mt-3 text-sm">Customer price <strong>{usd(preview.retailPrice)}</strong> · VEYRA keeps {usd(preview.markupAmount)} ({Number(preview.marginPercent).toFixed(1)}% margin)</p>}
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Field label="Set a different final price" optional type="number" step="any" value={final} onChange={(e) => setFinal(e.target.value)} />
          <Field label="Compare-at price" optional type="number" step="any" value={compare} onChange={(e) => setCompare(e.target.value)} />
          {final && <TextArea className="sm:col-span-2" label="Why the price differs from the markup" value={why} onChange={(e) => setWhy(e.target.value)} />}
        </div>
        <div className="mt-4 flex flex-wrap gap-2"><Button className="min-h-11" disabled={busy} onClick={() => void approve()}>{busy ? 'Saving' : 'Approve price'}</Button>
          <Act label="Reject" run={(i) => api.post(`manage/pricing/requests/${req.id}/reject/`, i)} onDone={onDone} done="Rejected. The seller has been told."
            ask={{ title: 'Reject this price', field: 'note', fieldLabel: 'What the seller should know', required: true, confirm: 'Reject' }} /></div>
      </Block>}
    </>
  );
}

function PricesInForce() {
  const list = useList('manage/pricing/products/', { margin: '', q: '' });
  const [open, setOpen] = useState<Row | null>(null);
  const { data: history } = useData<Row>(open ? `manage/pricing/products/${open.productId}/history/` : null);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.margin)} onChange={(v) => list.set({ margin: v })} options={[{ value: '', label: 'All prices' }, { value: 'low', label: 'Unusually low margin' }, { value: 'high', label: 'Unusually high margin' }]} />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Product or style code" />
      </div>
      <Table rowKey="productId" loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No prices here." columns={[
        { key: 'product', label: 'Product', render: (r) => <>{r.product}<span className="block text-xs text-soft">{r.styleCode} · {r.seller || 'VEYRA'}</span></> },
        { key: 'supplierPrice', label: 'Supplier', align: 'right', render: (r) => usd(r.supplierPrice) },
        { key: 'retailPrice', label: 'Customer', align: 'right', render: (r) => usd(r.retailPrice) },
        { key: 'marginPercent', label: 'Margin', align: 'right', render: (r) => (r.marginPercent === null ? '–' : `${Number(r.marginPercent).toFixed(1)}%`) },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'approvedBy', label: 'Approved by' }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open?.product ?? ''}>
        {open && <>
          <div className="flex flex-wrap gap-2">
            {open.status === 'approved' && <Act label="Suspend price" run={(i) => api.post(`manage/pricing/products/${open.productId}/suspend/`, i)} onDone={(r) => { setOpen(r); void list.reload(); }} done="Price suspended: the product can’t be bought."
              ask={{ title: 'Suspend this price', text: 'The product can’t be bought until the price is reinstated.', field: 'note', required: true, confirm: 'Suspend' }} />}
            {open.status === 'suspended' && <Act label="Reinstate price" run={(i) => api.post(`manage/pricing/products/${open.productId}/reinstate/`, i)} onDone={(r) => { setOpen(r); void list.reload(); }} done="Reinstated."
              ask={{ title: 'Reinstate this price', field: 'reason', required: true, confirm: 'Reinstate' }} />}
          </div>
          <Block title="Price history">
            <Table rows={history?.results} loading={!history} empty="No changes yet." columns={[
              { key: 'createdAt', label: 'When', render: (h) => when(h.createdAt) }, { key: 'event', label: 'Change' },
              { key: 'supplierPrice', label: 'Supplier', align: 'right', render: (h) => usd(h.supplierPrice) },
              { key: 'retailPrice', label: 'Customer', align: 'right', render: (h) => usd(h.retailPrice) }, { key: 'user', label: 'By' }, { key: 'reason', label: 'Reason' }]} />
          </Block>
        </>}
      </Panel>
    </>
  );
}
