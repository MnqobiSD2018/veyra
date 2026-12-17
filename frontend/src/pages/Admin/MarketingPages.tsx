import { useState, type FormEvent } from 'react';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import {
  Act, Block, Chips, errorText, Facts, Figures, Head, Notice, num, Pager, Panel, Resource, Search, SettingsForm, SpecForm, Table, Tag, usd, useData, useList, when,
  type FieldSpec, type Row,
} from '@/components/admin/kit';

const WINDOW: FieldSpec[] = [{ name: 'startsAt', label: 'Starts', type: 'datetime', optional: true }, { name: 'endsAt', label: 'Ends', type: 'datetime', optional: true },
  { name: 'isActive', label: 'Active', type: 'bool' }];
const active = (r: Row) => (r.isActive ? (r.endsAt && new Date(r.endsAt) < new Date() ? 'Ended' : 'Yes') : 'No');

/** Promotions and campaigns (Part 11): flash sales, seasonal campaigns and coupon codes. */
export default function PromotionsPage() {
  const [tab, setTab] = useState<'campaigns' | 'coupons'>('campaigns');
  return (
    <div className="space-y-6">
      <Head title="Promotions and campaigns" text="Campaign prices are paid for by VEYRA from its markup; sellers are still paid their supplier price." />
      <Chips value={tab} onChange={(v) => setTab(v as typeof tab)} options={[{ value: 'campaigns', label: 'Campaigns and flash sales' }, { value: 'coupons', label: 'Coupon codes' }]} />
      {tab === 'campaigns' ? <Campaigns /> : <Resource path="manage/coupons/" paged newLabel="New coupon" title={(r) => r.code} canDelete={false}
        describe="Codes customers type at checkout. Turn a code off instead of deleting it, so past orders keep their record."
        columns={[{ key: 'code', label: 'Code' }, { key: 'value', label: 'Discount', render: (r) => (r.kind === 'percent' ? `${r.value}%` : usd(r.value)) },
          { key: 'timesUsed', label: 'Used', align: 'right' }, { key: 'discountGiven', label: 'Given', align: 'right', render: (r) => usd(r.discountGiven) },
          { key: 'endsAt', label: 'Ends', render: (r) => when(r.endsAt, false) }, { key: 'isActive', label: 'Active', render: active }]}
        fields={[{ name: 'code', label: 'Code', hint: 'Capitals and numbers, e.g. WELCOME10' }, { name: 'description', label: 'Description', optional: true },
          { name: 'kind', label: 'Type', type: 'select', options: [{ value: 'percent', label: 'Percentage off' }, { value: 'fixed', label: 'Amount off' }] },
          { name: 'value', label: 'Value', type: 'number' }, { name: 'maxDiscount', label: 'Largest discount ($)', type: 'number', optional: true },
          { name: 'minSubtotal', label: 'Minimum basket ($)', type: 'number', optional: true }, { name: 'usageLimit', label: 'Total uses', type: 'number', optional: true },
          { name: 'perCustomerLimit', label: 'Uses per customer', type: 'number', optional: true }, ...WINDOW, { name: 'firstOrderOnly', label: 'First order only', type: 'bool' }]} />}
    </div>
  );
}

function Campaigns() {
  const list = useList('manage/campaigns/', { status: '' });
  const [open, setOpen] = useState<Row | null>(null);
  const { toast } = useToast();
  const done = (r: Row) => { setOpen(r); void list.reload(); };
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
          { value: '', label: 'All' }, { value: 'draft', label: 'Drafts' }, { value: 'scheduled', label: 'Scheduled' }, { value: 'ended', label: 'Ended' }, { value: 'cancelled', label: 'Cancelled' }]} />
        <Button className="min-h-10 px-5" onClick={() => setOpen({})}>New campaign</Button>
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No campaigns yet." columns={[
        { key: 'name', label: 'Campaign', render: (r) => <>{r.name}<span className="block text-xs text-soft">{r.kind === 'flash_sale' ? 'Flash sale' : 'Campaign'}</span></> },
        { key: 'status', label: 'Status', render: (r) => <>{r.running ? <Tag status="active" label="Running" /> : <Tag status={r.status} label={r.statusLabel} />}</> },
        { key: 'startsAt', label: 'Starts', render: (r) => when(r.startsAt) }, { key: 'endsAt', label: 'Ends', render: (r) => when(r.endsAt) },
        { key: 'items', label: 'Products', align: 'right', render: (r) => num(r.items.length) }, { key: 'results', label: 'Sold', align: 'right', render: (r) => num(r.results.unitsSold) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open?.id ? open.name : 'New campaign'}>
        {open && <>
          {open.id && <div className="flex flex-wrap gap-2">
            {open.status === 'draft' && <Act label="Schedule" variant="primary" run={() => api.post(`manage/campaigns/${open.id}/schedule/`)} onDone={done} done="Scheduled. It goes live at its start time." />}
            {['draft', 'scheduled'].includes(open.status) && <Act label="Cancel campaign" run={() => api.post(`manage/campaigns/${open.id}/cancel/`)} onDone={done} done="Cancelled. Prices are back to normal." />}
          </div>}
          {open.id && <Figures cols={3} items={[{ label: 'Units sold', value: num(open.results.unitsSold) }, { label: 'Revenue', value: usd(open.results.revenue) },
            { label: 'Discount paid by VEYRA', value: usd(open.results.discountsPaidByVeyra) }]} />}
          <Block title="Details">
            <SpecForm key={open.id ?? 'new'} value={open} submitLabel={open.id ? 'Save' : 'Create draft'}
              fields={[{ name: 'name', label: 'Name' }, { name: 'kind', label: 'Type', type: 'select', options: [{ value: 'campaign', label: 'Campaign' }, { value: 'flash_sale', label: 'Flash sale' }] },
                { name: 'headline', label: 'Headline', optional: true }, { name: 'subheading', label: 'Subheading', optional: true },
                { name: 'startsAt', label: 'Starts', type: 'datetime' }, { name: 'endsAt', label: 'Ends', type: 'datetime' }]}
              onSubmit={async (v) => { done(open.id ? await api.patch<Row>(`manage/campaigns/${open.id}/`, v) : await api.post<Row>('manage/campaigns/', v)); toast('Saved.'); }} />
          </Block>
          {open.id && <CampaignItems c={open} onChange={done} />}
        </>}
      </Panel>
    </>
  );
}

function CampaignItems({ c, onChange }: { c: Row; onChange: (r: Row) => void }) {
  const { toast } = useToast();
  const [q, setQ] = useState('');
  const [pick, setPick] = useState<Row | null>(null);
  const [price, setPrice] = useState('');
  const { data: found } = useData<Row>(q.length > 1 ? 'manage/catalogue/products/' : null, { q, status: 'published' });
  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!pick) return;
    try { onChange(await api.post<Row>(`manage/campaigns/${c.id}/items/`, { product: Number(pick.id), salePrice: price })); setPick(null); setPrice(''); setQ(''); toast('Added.'); }
    catch (err) { toast(errorText(err)); }
  };
  return (
    <Block title="Products and sale prices">
      <Table rows={c.items} empty="No products yet." columns={[
        { key: 'product', label: 'Product', render: (i) => <>{i.product.name}<span className="block text-xs text-soft">{i.product.styleCode}</span></> },
        { key: 'regularPrice', label: 'Regular', align: 'right', render: (i) => usd(i.regularPrice) }, { key: 'salePrice', label: 'Sale', align: 'right', render: (i) => usd(i.salePrice) },
        { key: 'supplierPrice', label: 'Seller is paid', align: 'right', render: (i) => <span className={i.supplierPrice > i.salePrice ? 'text-sale' : ''}>{usd(i.supplierPrice)}</span> },
        { key: 'x', label: '', render: (i) => <Act small label="Remove" run={() => api.post(`manage/campaigns/${c.id}/items/${i.id}/remove/`)} onDone={onChange} done="Removed." /> }]} />
      {!['ended', 'cancelled'].includes(c.status) && <form onSubmit={add} className="mt-4 space-y-3">
        {pick ? <div className="flex flex-wrap items-end gap-3"><p className="text-sm">{pick.name} · now {usd(pick.price)}</p>
          <Field label="Sale price" type="number" step="any" value={price} onChange={(e) => setPrice(e.target.value)} className="w-40" />
          <Button type="submit" className="min-h-11">Add</Button><Button variant="outline" className="min-h-11" onClick={() => setPick(null)}>Change</Button></div>
          : <><Field label="Add a live product" placeholder="Name or style code" value={q} onChange={(e) => setQ(e.target.value)} />
            {found?.results?.slice(0, 6).map((p: Row) => <button key={p.id} type="button" onClick={() => setPick(p)} className="block w-full border-b border-line py-2 text-left text-sm hover:bg-ivory">
              {p.name} <span className="text-soft">{p.styleCode} · {usd(p.price)}</span></button>)}</>}
      </form>}
    </Block>
  );
}

// ------------------------------------------------------------------ $2 Edit

export function DealsPage() {
  const list = useList('manage/deals/', { status: 'submitted', q: '' });
  const { data: perf } = useData<Row>('manage/deals/performance/');
  const [open, setOpen] = useState<Row | null>(null);
  const [tab, setTab] = useState<'deals' | 'settings'>('deals');
  const done = (r: Row) => { setOpen(r); void list.reload(); };
  return (
    <div className="space-y-6">
      <Head title="$2 Edit" text="Sellers offer a set number of pieces at $2. Approve offers, watch what sells, and stop a deal at any time." />
      {perf && <Figures items={[{ label: 'Live now', value: num(perf.live) }, { label: 'Waiting for approval', value: num(perf.waiting), tone: perf.waiting ? 'alert' : undefined },
        { label: 'Pieces sold', value: num(perf.unitsSold) }, { label: 'Sales', value: usd(perf.revenue) }, { label: 'Paid to sellers', value: usd(perf.sellerEarned) },
        { label: 'Funded by VEYRA', value: usd(perf.veyraFunded) }, { label: 'Funded by sellers', value: usd(perf.sellerFunded) }]} />}
      <Chips value={tab} onChange={(v) => setTab(v as typeof tab)} options={[{ value: 'deals', label: 'Deals' }, { value: 'settings', label: 'Rules' }]} />
      {tab === 'settings' ? <SettingsForm path="manage/deal-settings/" title="$2 Edit rules" text="Who pays the gap between $2 and the seller’s supplier price, and the limits on each deal."
        fields={[{ name: 'funding', label: 'Who pays the difference', type: 'select', options: [{ value: 'veyra', label: 'VEYRA' }, { value: 'seller', label: 'The seller' }, { value: 'shared', label: 'Shared' }] },
          { name: 'sellerSharePercent', label: 'Seller’s share when shared (%)', type: 'number' }, { name: 'perOrderLimit', label: 'Pieces per order', type: 'number' },
          { name: 'maxDays', label: 'Longest deal (days)', type: 'number' }]} /> : <>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
            { value: 'submitted', label: 'To review' }, { value: 'approved', label: 'Approved' }, { value: 'ended', label: 'Ended' }, { value: 'rejected', label: 'Rejected' },
            { value: 'removed', label: 'Removed' }, { value: '', label: 'All' }]} />
          <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Product or store" />
        </div>
        {list.error && <Notice tone="alert">{list.error}</Notice>}
        <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No deals here." columns={[
          { key: 'product', label: 'Product', render: (r) => <>{r.product.name}<span className="block text-xs text-soft">{r.product.styleCode}</span></> },
          { key: 'seller', label: 'Store' }, { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.state || r.statusLabel} /> },
          { key: 'unitsLeft', label: 'Left', align: 'right', render: (r) => `${r.unitsLeft} / ${r.unitsOffered}` },
          { key: 'regularPrice', label: 'Usually', align: 'right', render: (r) => usd(r.regularPrice) }, { key: 'startsAt', label: 'Starts', render: (r) => when(r.startsAt) }]} />
        {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      </>}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open?.product?.name ?? ''}>
        {open && <>
          <div className="flex flex-wrap gap-2">
            {open.status === 'submitted' && <Act label="Approve" variant="primary" run={(i) => api.post(`manage/deals/${open.id}/approve/`, i)} onDone={done} done="Approved."
              ask={{ title: 'Approve this deal', field: 'reason', fieldLabel: 'Note to the seller', confirm: 'Approve' }} />}
            {open.status === 'submitted' && <Act label="Reject" run={(i) => api.post(`manage/deals/${open.id}/reject/`, i)} onDone={done} done="Rejected."
              ask={{ title: 'Reject this deal', field: 'reason', required: true, confirm: 'Reject' }} />}
            {open.status === 'approved' && <Act label="Stop the deal" run={(i) => api.post(`manage/deals/${open.id}/remove/`, i)} onDone={done} done="Stopped. Unsold pieces go back to the normal price."
              ask={{ title: 'Stop this deal', field: 'reason', required: true, confirm: 'Stop' }} />}
          </div>
          {open.decisionNote && <Notice>{open.decisionNote}</Notice>}
          <Facts items={[['Store', open.seller], ['Status', open.state || open.statusLabel], ['Price', usd(open.price)], ['Usually', usd(open.regularPrice)],
            ['Supplier price', usd(open.supplierPrice)], ['Seller is paid per piece', usd(open.sellerUnitPayable)], ['Funded by', open.fundingLabel + (open.funding === 'shared' ? ` (${open.sellerSharePercent}% seller)` : '')],
            ['Pieces', `${open.unitsClaimed} sold of ${open.unitsOffered} · ${open.perOrderLimit} per order`], ['Runs', `${when(open.startsAt)} to ${when(open.endsAt)}`],
            ['Sales', `${num(open.sales.unitsSold)} pieces · ${usd(open.sales.revenue)}`], ['Funded by VEYRA so far', usd(open.sales.veyraFunded)]]} />
          {open.events?.length > 0 && <Block title="History"><ul className="space-y-1.5 text-sm">{open.events.map((e: Row, i: number) => (
            <li key={i}><span className="text-soft">{when(e.createdAt ?? e.at)}</span> · {e.label}{e.by && ` by ${e.by}`}{e.note && `: ${e.note}`}</li>))}</ul></Block>}
        </>}
      </Panel>
    </div>
  );
}

// ------------------------------------------------------------------ website content

const CONTENT_TABS = [
  { value: 'announcements', label: 'Announcement bar' }, { value: 'heroes', label: 'Homepage hero' }, { value: 'banners', label: 'Banners' },
  { value: 'tiles', label: 'Category tiles' }, { value: 'faqs', label: 'FAQs' }, { value: 'pages', label: 'Pages' }, { value: 'images', label: 'Photographs' }, { value: 'contact', label: 'Contact details' },
];
const PHOTO: FieldSpec[] = [{ name: 'photo', label: 'Photograph key', hint: 'From the Photographs tab', optional: true }, { name: 'photoAlt', label: 'Photograph description', optional: true },
  { name: 'focus', label: 'Focus point', hint: 'e.g. 50% 30%', optional: true }];

export function ContentPage() {
  const [tab, setTab] = useState('announcements');
  return (
    <div className="space-y-6">
      <Head title="Website content" text="Changes show on the site straight away (or at their start time). Every change is kept in the audit log." />
      <Chips value={tab} onChange={setTab} options={CONTENT_TABS} />
      {tab === 'announcements' && <Resource key={tab} path="manage/content/announcements/" paged newLabel="New announcement" title={(r) => r.text}
        columns={[{ key: 'text', label: 'Text' }, { key: 'link', label: 'Link' }, { key: 'position', label: 'Order', align: 'right' }, { key: 'isActive', label: 'Showing', render: active }]}
        fields={[{ name: 'text', label: 'Text', wide: true }, { name: 'link', label: 'Link', optional: true }, { name: 'position', label: 'Order', type: 'number' }, ...WINDOW]} />}
      {tab === 'heroes' && <Resource key={tab} path="manage/content/heroes/" paged newLabel="New hero" title={(r) => r.name}
        describe="The newest active hero within its dates is shown at the top of the homepage."
        columns={[{ key: 'name', label: 'Name' }, { key: 'headline', label: 'Headline' }, { key: 'startsAt', label: 'From', render: (r) => when(r.startsAt, false) }, { key: 'isActive', label: 'Active', render: active }]}
        fields={[{ name: 'name', label: 'Name (staff only)' }, { name: 'headline', label: 'Headline' }, { name: 'subheading', label: 'Subheading', type: 'textarea', optional: true }, ...PHOTO,
          { name: 'primaryLabel', label: 'Main button', optional: true }, { name: 'primaryLink', label: 'Main button link', optional: true },
          { name: 'secondaryLabel', label: 'Second button', optional: true }, { name: 'secondaryLink', label: 'Second button link', optional: true }, ...WINDOW]} />}
      {tab === 'banners' && <Resource key={tab} path="manage/content/banners/" paged newLabel="New banner" title={(r) => r.headline}
        columns={[{ key: 'headline', label: 'Headline' }, { key: 'placement', label: 'Where', render: (r) => (r.placement === 'home_promo' ? 'Homepage promotion' : 'Homepage editorial') },
          { key: 'position', label: 'Order', align: 'right' }, { key: 'isActive', label: 'Active', render: active }]}
        fields={[{ name: 'placement', label: 'Where', type: 'select', options: [{ value: 'home_editorial', label: 'Homepage editorial' }, { value: 'home_promo', label: 'Homepage promotion' }] },
          { name: 'headline', label: 'Headline' }, { name: 'text', label: 'Text', type: 'textarea', optional: true }, ...PHOTO, { name: 'linkLabel', label: 'Link text', optional: true },
          { name: 'link', label: 'Link', optional: true }, { name: 'tone', label: 'Colour', type: 'select', options: [{ value: 'ink', label: 'Black' }, { value: 'champagne', label: 'Champagne' }, { value: 'ivory', label: 'Ivory' }] },
          { name: 'position', label: 'Order', type: 'number' }, ...WINDOW]} />}
      {tab === 'tiles' && <Resource key={tab} path="manage/content/tiles/" paged newLabel="New tile" title={(r) => r.title}
        columns={[{ key: 'title', label: 'Title' }, { key: 'link', label: 'Link' }, { key: 'position', label: 'Order', align: 'right' }]}
        fields={[{ name: 'title', label: 'Title' }, { name: 'link', label: 'Link' }, { name: 'photo', label: 'Photograph key', optional: true }, { name: 'focus', label: 'Focus point', optional: true },
          { name: 'position', label: 'Order', type: 'number' }]} />}
      {tab === 'faqs' && <Resource key={tab} path="manage/content/faqs/" paged newLabel="New question" title={(r) => r.question}
        columns={[{ key: 'question', label: 'Question' }, { key: 'topic', label: 'Topic' }, { key: 'isPublished', label: 'Published', render: (r) => (r.isPublished ? 'Yes' : 'No') }]}
        fields={[{ name: 'topic', label: 'Topic', type: 'select', options: ['orders', 'delivery', 'payments', 'returns', 'sizing', 'account', 'selling'].map((t) => ({ value: t, label: t[0].toUpperCase() + t.slice(1) })) },
          { name: 'question', label: 'Question', wide: true }, { name: 'answer', label: 'Answer', type: 'textarea' }, { name: 'position', label: 'Order', type: 'number' },
          { name: 'isPublished', label: 'Published', type: 'bool' }, { name: 'onSupportPage', label: 'Show on the support page', type: 'bool' }]} />}
      {tab === 'pages' && <Resource key={tab} path="manage/content/pages/" paged lookup="slug" newLabel="New page" title={(r) => r.title} canDelete={false}
        describe="Information pages such as About, Delivery and Returns. Every save keeps the previous version."
        columns={[{ key: 'title', label: 'Page' }, { key: 'slug', label: 'Address', render: (r) => `/${r.slug}` }, { key: 'version', label: 'Version', align: 'right' },
          { key: 'isPublished', label: 'Published', render: (r) => (r.isPublished ? 'Yes' : 'No') }, { key: 'updatedAt', label: 'Saved', render: (r) => when(r.updatedAt) }]}
        fields={[{ name: 'title', label: 'Title' }, { name: 'slug', label: 'Address (slug)' }, { name: 'intro', label: 'Introduction', type: 'textarea', optional: true },
          { name: 'layout', label: 'Layout', type: 'select', options: [{ value: 'sections', label: 'Sections of text' }, { value: 'faqs', label: 'Questions and answers' }] }, ...PHOTO.slice(0, 2),
          { name: 'contactForm', label: 'Show the contact form', type: 'bool' }, { name: 'isPublished', label: 'Published', type: 'bool' }, { name: 'position', label: 'Order', type: 'number' }]} />}
      {tab === 'images' && <ContentImages />}
      {tab === 'contact' && <SettingsForm path="manage/content/contact/" title="Contact details" text="Shown in the footer, on the contact page and in emails."
        fields={[{ name: 'email', label: 'Email' }, { name: 'phone', label: 'Phone' }, { name: 'whatsapp', label: 'WhatsApp', optional: true },
          { name: 'address', label: 'Address', type: 'textarea' }, { name: 'hours', label: 'Opening hours', type: 'textarea' }]} />}
    </div>
  );
}

function ContentImages() {
  const { toast } = useToast();
  const list = useList('manage/content/images/', {});
  const [file, setFile] = useState<File | null>(null);
  const [alt, setAlt] = useState('');
  const [busy, setBusy] = useState(false);
  const upload = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    const form = new FormData(); form.append('image', file); form.append('alt', alt);
    try { const r = await api.post<Row>('manage/content/images/', form); toast(`Uploaded. Its key is ${r.key}.`); setFile(null); setAlt(''); void list.reload(); }
    catch (err) { toast(errorText(err)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-4">
      <form onSubmit={upload} className="flex flex-wrap items-end gap-3 border border-line p-4">
        <label className="text-sm">Photograph<input type="file" accept="image/jpeg,image/png,image/webp" className="mt-1 block text-sm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
        <Field label="Description" value={alt} onChange={(e) => setAlt(e.target.value)} className="min-w-60 flex-1" />
        <Button type="submit" disabled={!file || busy} className="min-h-11">{busy ? 'Uploading' : 'Upload'}</Button>
      </form>
      <Table rowKey="key" loading={list.loading} rows={list.data?.results} empty="No photographs yet." columns={[
        { key: 'key', label: 'Key', render: (r) => <code className="text-xs">{r.key}</code> }, { key: 'alt', label: 'Description' },
        { key: 'width', label: 'Size', render: (r) => `${r.width}×${r.height}` }, { key: 'createdAt', label: 'Uploaded', render: (r) => when(r.createdAt, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
    </div>
  );
}
