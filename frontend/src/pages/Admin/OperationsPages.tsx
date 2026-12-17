import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/context/AuthContext';
import { Button } from '@/components/common/Button';
import { Field, Select, TextArea } from '@/components/common/Field';
import {
  Act, Block, Chips, errorText, Facts, Figures, Head, Notice, num, Pager, Panel, Resource, Search, SettingsForm, SubNav, Table, Tag, usd, useData, useList, when, type Row,
} from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

// ------------------------------------------------------------------ categories and attributes

export default function CategoriesPage() {
  const [tab, setTab] = useState<'categories' | 'charts'>('categories');
  const can = useCan();
  return (
    <div className="space-y-6">
      <Head title="Categories and attributes" text="The category tree, the attributes each category asks sellers for, and VEYRA’s standard size charts." />
      <Chips value={tab} onChange={(v) => setTab(v as typeof tab)} options={[{ value: 'categories', label: 'Categories' }, { value: 'charts', label: 'Size charts' }]} />
      {can(CAP.pricing) && <p className="text-sm text-soft">Default markups per category are set in <Link to="/admin/pricing" className="underline">Pricing approvals</Link>.</p>}
      {tab === 'categories' ? <Resource path="manage/catalogue/categories/" newLabel="New category" title={(r) => r.name} canDelete={false}
        describe="Turn a category off instead of deleting it: products keep their category and history."
        columns={[{ key: 'name', label: 'Category', render: (r) => <>{r.name}<span className="block text-xs text-soft">/{r.slug}</span></> },
          { key: 'group', label: 'Group' }, { key: 'parent', label: 'Parent id', align: 'right', render: (r) => r.parent ?? '–' },
          { key: 'sizeChart', label: 'Size chart', render: (r) => r.sizeChart ?? '–' }, { key: 'position', label: 'Order', align: 'right' },
          { key: 'isActive', label: 'Active', render: (r) => (r.isActive ? 'Yes' : 'No') }]}
        fields={[{ name: 'name', label: 'Name' }, { name: 'slug', label: 'Address (slug)' }, { name: 'parent', label: 'Parent category id', type: 'number', optional: true },
          { name: 'group', label: 'Group', type: 'select', options: ['clothing', 'shoes', 'bags', 'watches', 'jewellery', 'accessories'].map((g) => ({ value: g, label: g[0].toUpperCase() + g.slice(1) })) },
          { name: 'sizeChart', label: 'Size chart (slug)', optional: true }, { name: 'position', label: 'Order', type: 'number' },
          { name: 'description', label: 'Description', type: 'textarea', optional: true },
          { name: 'attributes', label: 'Attributes sellers fill in (JSON)', type: 'json', optional: true }, { name: 'isActive', label: 'Active', type: 'bool' }]} />
        : <Resource path="manage/catalogue/size-charts/" newLabel="New size chart" title={(r) => r.name}
          columns={[{ key: 'name', label: 'Chart' }, { key: 'slug', label: 'Slug' }, { key: 'columns', label: 'Columns', render: (r) => (r.columns ?? []).join(', ') },
            { key: 'rows', label: 'Sizes', align: 'right', render: (r) => num(r.rows?.length ?? 0) }]}
          fields={[{ name: 'name', label: 'Name' }, { name: 'slug', label: 'Slug' }, { name: 'standard', label: 'Standard', optional: true },
            { name: 'columns', label: 'Columns', type: 'list', hint: 'Comma separated, e.g. Size, Bust, Waist, Hips' },
            { name: 'rows', label: 'Rows (JSON)', type: 'json' }, { name: 'note', label: 'Note', type: 'textarea', optional: true }]} />}
    </div>
  );
}

// ------------------------------------------------------------------ inventory

export function InventoryPage() {
  const { data: inv, error } = useData<Row>('manage/inventory-overview/');
  const [tab, setTab] = useState<'overview' | 'movements'>('overview');
  const moves = useList('manage/inventory/movements/', { type: '', reference: '' });
  const row = (title: string, rows: Row[] | undefined) => (
    <Block title={title}><Table rows={rows} empty="None yet." columns={[
      { key: 'at', label: 'When', render: (m) => when(m.at) }, { key: 'product', label: 'Product', render: (m) => <>{m.product}<span className="block text-xs text-soft">{m.sku}</span></> },
      { key: 'typeLabel', label: 'Change' }, { key: 'change', label: 'Units', align: 'right', render: (m) => (m.change > 0 ? `+${m.change}` : m.change) },
      { key: 'reason', label: 'Reason' }, { key: 'by', label: 'By' }]} /></Block>);
  return (
    <div className="space-y-6">
      <Head title="Inventory" text="Stock across every seller and VEYRA’s own. Sellers manage their own stock; here you watch for shortages and unusual changes." />
      <Chips value={tab} onChange={(v) => setTab(v as typeof tab)} options={[{ value: 'overview', label: 'Overview' }, { value: 'movements', label: 'Every stock movement' }]} />
      {error && <Notice tone="alert">{error}</Notice>}
      {tab === 'overview' && (!inv ? <div className="skeleton h-64" /> : <>
        <Figures items={[{ label: 'Units on hand', value: num(inv.totals.onHand) }, { label: 'Reserved for orders', value: num(inv.totals.reserved) },
          { label: 'Damaged', value: num(inv.totals.damaged) }, { label: 'Incoming', value: num(inv.totals.incoming) }, { label: 'Stock records', value: num(inv.totals.records) },
          { label: 'Low stock', value: num(inv.totals.low), tone: inv.totals.low ? 'alert' : undefined }, { label: 'Out of stock', value: num(inv.totals.out), tone: inv.totals.out ? 'alert' : undefined }]} />
        {inv.suspicious.length > 0 && <Block title="Unusual changes">
          <Notice tone="alert">Large reductions (10 or more units at once) and items changed by hand five or more times in a week. Check them with the seller.</Notice>
          <div className="mt-3"><Table rows={inv.suspicious.map((s: Row, i: number) => ({ ...s, id: i }))} columns={[
            { key: 'product', label: 'Product', render: (s) => <>{s.product}<span className="block text-xs text-soft">{s.sku}</span></> },
            { key: 'kind', label: 'Why', render: (s) => (s.kind === 'large_reduction' ? 'Large reduction' : 'Many changes') }, { key: 'change', label: 'Units', align: 'right', render: (s) => s.change ?? '–' },
            { key: 'reason', label: 'Reason' }, { key: 'by', label: 'By' }, { key: 'at', label: 'When', render: (s) => when(s.at) }]} /></div>
        </Block>}
        <Block title="By store">
          <Table rowKey="store" rows={inv.bySeller} empty="No stock yet." columns={[
            { key: 'store', label: 'Store' }, { key: 'onHand', label: 'On hand', align: 'right', render: (r) => num(r.onHand) }, { key: 'reserved', label: 'Reserved', align: 'right', render: (r) => num(r.reserved) },
            { key: 'damaged', label: 'Damaged', align: 'right', render: (r) => num(r.damaged) }, { key: 'records', label: 'Records', align: 'right' },
            { key: 'low', label: 'Low', align: 'right', render: (r) => <span className={r.low ? 'text-sale' : ''}>{r.low}</span> }, { key: 'out', label: 'Out', align: 'right', render: (r) => <span className={r.out ? 'text-sale' : ''}>{r.out}</span> }]} />
        </Block>
        {row('Recent restocks', inv.restocks)}
        {row('Recent manual adjustments', inv.adjustments)}
      </>)}
      {tab === 'movements' && <>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <select aria-label="Type" value={String(moves.query.type)} onChange={(e) => moves.set({ type: e.target.value })} className="h-10 border border-line bg-paper px-2 text-sm">
            <option value="">Every type</option>{['restock', 'adjustment', 'correction', 'damaged', 'returned', 'inspected', 'reservation', 'reservation_released', 'order_completed', 'pos_sale', 'pos_refund', 'initial']
              .map((t) => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
          </select>
          <Search value={String(moves.query.reference)} onChange={(v) => moves.set({ reference: v })} placeholder="Order, sale or reference" />
        </div>
        <Table loading={moves.loading} rows={moves.data?.results} empty="No movements." columns={[
          { key: 'createdAt', label: 'When', render: (m) => when(m.createdAt) }, { key: 'product', label: 'Product', render: (m) => <>{m.product}<span className="block text-xs text-soft">{m.sku}</span></> },
          { key: 'typeLabel', label: 'Change' }, { key: 'bucket', label: 'Stock', render: (m) => m.bucket.replace(/_/g, ' ') },
          { key: 'quantityChange', label: 'Units', align: 'right', render: (m) => `${m.previousQuantity} → ${m.newQuantity}` }, { key: 'reference', label: 'Reference' }, { key: 'user', label: 'By' }]} />
        {moves.data && <Pager page={Number(moves.query.page)} count={moves.data.count} onPage={moves.page} />}
      </>}
    </div>
  );
}

// ------------------------------------------------------------------ support and disputes

function SupportNav() {
  return <SubNav items={[{ to: '/admin/support', label: 'Tickets' }, { to: '/admin/support/disputes', label: 'Order problems' }]} />;
}

export function SupportPage() {
  const list = useList('manage/support/tickets/', { status: 'open', audience: '', kind: '', mine: '', q: '' });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-6">
      <Head title="Support and disputes" text="Customer and seller tickets. Internal notes are seen by staff only." />
      <SupportNav />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
          { value: 'open', label: 'Open' }, { value: 'pending', label: 'Waiting on them' }, { value: 'resolved', label: 'Resolved' }, { value: 'closed', label: 'Closed' }, { value: '', label: 'All' }]} />
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <select aria-label="From" value={String(list.query.audience)} onChange={(e) => list.set({ audience: e.target.value })} className="h-10 border border-line bg-paper px-2 text-sm">
            <option value="">Customers and sellers</option><option value="customer">Customers</option><option value="seller">Sellers</option></select>
          <select aria-label="Assigned" value={String(list.query.mine)} onChange={(e) => list.set({ mine: e.target.value })} className="h-10 border border-line bg-paper px-2 text-sm">
            <option value="">Everyone’s</option><option value="true">Mine</option></select>
          <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Ticket, order, email or subject" />
        </div>
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table rowKey="number" loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.number)} empty="No tickets here." columns={[
        { key: 'number', label: 'Ticket' }, { key: 'subject', label: 'Subject', render: (r) => <>{r.subject}<span className="block text-xs text-soft">{r.kindLabel}{r.orderNumber && ` · ${r.orderNumber}`}</span></> },
        { key: 'requesterName', label: 'From', render: (r) => <>{r.requesterName}<span className="block text-xs text-soft">{r.audience === 'seller' ? 'Seller' : r.hasAccount ? 'Customer' : 'Guest'}</span></> },
        { key: 'status', label: 'Status', render: (r) => <>{r.priority === 'high' && <Tag status="needs_attention" label="High" />} <Tag status={r.status} label={r.statusLabel} /></> },
        { key: 'assignedTo', label: 'Assigned', render: (r) => r.assignedTo || '–' }, { key: 'lastMessageAt', label: 'Last message', render: (r) => when(r.lastMessageAt) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Ticket ${open}` : ''}>{open && <TicketDetail number={open} onChange={list.reload} />}</Panel>
    </div>
  );
}

function TicketDetail({ number, onChange }: { number: string; onChange: () => void }) {
  const { toast } = useToast();
  const { user } = useAuth();
  const can = useCan();
  const { data: t, setData } = useData<Row>(`manage/support/tickets/${number}/`);
  const [body, setBody] = useState('');
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!t) return <div className="skeleton h-64" />;
  const done = (r: Row) => { setData(r); onChange(); };
  const reply = async (e: FormEvent) => {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    try { done(await api.post<Row>(`manage/support/tickets/${number}/reply/`, { body, internal })); setBody(''); toast(internal ? 'Note added.' : 'Reply sent.'); }
    catch (err) { toast(errorText(err)); } finally { setBusy(false); }
  };
  const post = (verb: string, input: Row = {}) => api.post<Row>(`manage/support/tickets/${number}/${verb}/`, input);
  return (
    <>
      <div><h2 className="display text-3xl">{t.subject}</h2>
        <div className="mt-2 flex flex-wrap gap-2"><Tag status={t.status} label={t.statusLabel} />{t.priority === 'high' && <Tag status="needs_attention" label="High priority" />}{t.disputeOpen && <Tag status="disputed" label="Open dispute" />}</div></div>
      <div className="flex flex-wrap gap-2">
        {t.assignedTo !== user?.email && <Act small label="Assign to me" run={() => post('assign', { assignedTo: user?.email })} onDone={done} done="Assigned to you." />}
        {t.assignedTo && <Act small label="Unassign" run={() => post('assign', { assignedTo: null })} onDone={done} done="Unassigned." />}
        <Act small label={t.priority === 'high' ? 'Normal priority' : 'High priority'} run={() => post('priority', { priority: t.priority === 'high' ? 'normal' : 'high' })} onDone={done} done="Priority changed." />
        {!['resolved', 'closed'].includes(t.status) && <Act small variant="primary" label="Resolve" run={(i) => post('resolve', i)} onDone={done} done="Resolved. The requester has been told."
          ask={{ title: 'Resolve this ticket', field: 'resolution', fieldLabel: 'How it was resolved (sent to them)', required: true, confirm: 'Resolve' }} />}
        {t.status !== 'closed' && <Act small label="Close" run={() => post('close')} onDone={done} done="Closed." />}
      </div>
      <Facts items={[['From', `${t.requesterName} · ${t.requesterEmail}`], ['Type', t.kindLabel], ['Seller', t.sellerEmail],
        ['Order', t.orderNumber ? (can(CAP.ordersView) ? <Link className="underline" to={`/admin/orders?q=${t.orderNumber}&open=${t.orderNumber}`}>{t.orderNumber}</Link> : t.orderNumber) : ''],
        ['Shipment', t.shipmentNumber], ['Assigned to', t.assignedTo], ['Opened', when(t.createdAt)], ['First response', when(t.firstResponseAt)], ['Resolution', t.resolution]]} />
      <Block title="Conversation">
        <ul className="space-y-4">{t.messages.map((m: Row) => (
          <li key={m.id} className={`border-l-2 py-1 pl-4 text-sm ${m.internal ? 'border-champagne bg-ivory' : m.role === 'staff' ? 'border-ink' : 'border-line'}`}>
            <p className="text-xs text-soft">{m.author} · {m.internal ? 'internal note' : m.role} · {when(m.createdAt)}</p><p className="mt-1 whitespace-pre-line">{m.body}</p>
          </li>))}</ul>
        {t.status !== 'closed' && <form onSubmit={reply} className="mt-5 space-y-3">
          <TextArea label={internal ? 'Internal note (staff only)' : 'Reply'} rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="size-4 accent-ink" checked={internal} onChange={(e) => setInternal(e.target.checked)} />Internal note: the requester won’t see it</label>
          <Button type="submit" disabled={busy || !body.trim()} className="min-h-11">{busy ? 'Sending' : internal ? 'Add note' : 'Send reply'}</Button>
        </form>}
      </Block>
    </>
  );
}

export function DisputesPage() {
  const list = useList('manage/issues/', { open: 'true' });
  return (
    <div className="space-y-6">
      <Head title="Support and disputes" text="Problems raised on shipments by sellers, customers or staff: out of stock, missing, late or damaged." />
      <SupportNav />
      <Chips value={String(list.query.open)} onChange={(v) => list.set({ open: v })} options={[{ value: 'true', label: 'Open' }, { value: 'false', label: 'Resolved' }, { value: '', label: 'All' }]} />
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} empty="No problems here." columns={[
        { key: 'shipment', label: 'Shipment', render: (i) => <Link className="underline" to={`/admin/orders?q=${i.order}&open=${i.order}`}>{i.shipment}</Link> },
        { key: 'seller', label: 'Seller' }, { key: 'kindLabel', label: 'Problem' }, { key: 'raisedByLabel', label: 'Raised by' },
        { key: 'message', label: 'Message', className: 'max-w-xs' }, { key: 'createdAt', label: 'Raised', render: (i) => when(i.createdAt) },
        { key: 'x', label: '', render: (i) => (i.resolvedAt ? <span className="text-xs text-soft">{i.resolution}</span>
          : <Act small label="Resolve" run={(input) => api.post(`manage/issues/${i.id}/resolve/`, input)} onDone={list.reload} done="Resolved."
            ask={{ title: 'Resolve this problem', field: 'resolution', fieldLabel: 'What was done', required: true, confirm: 'Resolve' }} />) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
    </div>
  );
}

// ------------------------------------------------------------------ reports (fuller analytics and exports arrive in Step 15)

export function ReportsPage() {
  const can = useCan();
  const [period, setPeriod] = useState('30d');
  const { data: o } = useData<Row>(can(CAP.reports) ? 'manage/overview/' : null);
  const { data: pos, error } = useData<Row>(can(CAP.pos) ? 'manage/pos-overview/' : null, { period });
  return (
    <div className="space-y-8">
      <Head title="Reports and analytics" text="Online marketplace figures and in-store till sales are kept apart: till money is collected by the seller, not VEYRA." />
      {o && <Block title="Online marketplace">
        <Figures items={[{ label: 'Orders', value: num(o.orders.total) }, { label: 'In progress', value: num(o.orders.inProgress) },
          { label: 'Completed', value: num(o.orders.completed) }, { label: 'Cancelled', value: num(o.orders.cancelled) },
          ...(o.money ? [{ label: 'Merchandise sales', value: usd(o.money.merchandiseSales), note: `${num(o.money.paidOrders)} paid orders` },
            { label: 'VEYRA markup revenue', value: usd(o.money.veyraMarkupRevenue) }, { label: 'Owed to sellers', value: usd(o.money.owedToSellers) },
            { label: 'Discounts paid by VEYRA', value: usd(o.money.discountsPaidByVeyra) }] : [])]} />
      </Block>}
      {can(CAP.pos) && <Block title="In-store (POS)">
        <div className="mb-4"><Chips value={period} onChange={setPeriod} label="Period" options={[{ value: '7d', label: '7 days' }, { value: '30d', label: '30 days' }, { value: '90d', label: '90 days' }, { value: '365d', label: '12 months' }]} /></div>
        {error && <Notice tone="alert">{error}</Notice>}
        {!pos ? <div className="skeleton h-40" /> : <div className="space-y-6">
          <Figures items={[{ label: 'Till sales', value: num(pos.transactions) }, { label: 'Pieces sold', value: num(pos.units) },
            { label: 'Collected by sellers', value: usd(pos.turnover) }, { label: 'Reversed sales', value: num(pos.reversals), tone: pos.alerts.length ? 'alert' : undefined },
            { label: 'Stores using the till (30 days)', value: num(pos.activeTills) }]} />
          {pos.alerts.map((a: Row, i: number) => <Notice key={i} tone="alert">{a.store}: {a.message}</Notice>)}
          <div className="grid gap-6 lg:grid-cols-2">
            <Table rowKey="storeId" rows={pos.byStore} caption="By store" empty="No till sales in this period." columns={[
              { key: 'store', label: 'Store' }, { key: 'sales', label: 'Sales', align: 'right' }, { key: 'units', label: 'Pieces', align: 'right' },
              { key: 'turnover', label: 'Taken', align: 'right', render: (r) => usd(r.turnover) }, { key: 'reversals', label: 'Reversed', align: 'right' }]} />
            <Table rowKey="paymentMethodName" rows={pos.byMethod} caption="By payment method" empty="No till sales in this period." columns={[
              { key: 'paymentMethodName', label: 'Paid by' }, { key: 'sales', label: 'Sales', align: 'right' }, { key: 'turnover', label: 'Taken', align: 'right', render: (r) => usd(r.turnover) }]} />
          </div>
          <Table rowKey="productId" rows={pos.bestSellers} caption="Best sellers in store" empty="No till sales in this period." columns={[
            { key: 'productName', label: 'Best sellers', render: (r) => <>{r.productName}<span className="block text-xs text-soft">{r.styleCode}</span></> },
            { key: 'units', label: 'Pieces', align: 'right' }, { key: 'turnover', label: 'Taken', align: 'right', render: (r) => usd(r.turnover) }]} />
          {pos.recentReversals.length > 0 && <Table rowKey="number" rows={pos.recentReversals} caption="Recent reversals" columns={[
            { key: 'number', label: 'Reversed sale' }, { key: 'store', label: 'Store' }, { key: 'total', label: 'Total', align: 'right', render: (r) => usd(r.total) },
            { key: 'reason', label: 'Reason' }, { key: 'reversedAt', label: 'When', render: (r) => when(r.reversedAt) }]} />}
        </div>}
      </Block>}
      <p className="text-sm text-soft">Charts and CSV, Excel and PDF exports are added in the next step.</p>
    </div>
  );
}

// ------------------------------------------------------------------ system settings

export function SettingsPage() {
  const can = useCan();
  const tabs = [
    ...(can(CAP.settings) ? [{ value: 'payments', label: 'Payouts and settlement' }, { value: 'listing', label: 'Listing review' }, { value: 'providers', label: 'Payment providers' }] : []),
    ...(can(CAP.delivery) ? [{ value: 'zones', label: 'Delivery zones' }, { value: 'methods', label: 'Delivery methods' }, { value: 'rates', label: 'Delivery rates' }] : []),
  ];
  const [tab, setTab] = useState(tabs[0]?.value ?? 'zones');
  return (
    <div className="space-y-6">
      <Head title="System settings" text="Rules that apply across the marketplace. Every change is recorded in the audit log." />
      <Chips value={tab} onChange={setTab} options={tabs} />
      {tab === 'payments' && <SettingsForm path="manage/settlement-policy/" title="Settlement and payouts" text="When a seller’s money for a shipment becomes ready for approval, and the rules for paying it out."
        fields={[{ name: 'releaseAfter', label: 'Ready for approval', type: 'select', options: [
          { value: 'stock_confirmed', label: 'After verified payment and stock confirmation' }, { value: 'accepted', label: 'After the seller accepts (default)' },
          { value: 'dispatched', label: 'After dispatch' }, { value: 'delivered', label: 'After delivery' }] },
          { name: 'minimumPayout', label: 'Smallest payout ($)', type: 'number' }, { name: 'requireVerifiedPayoutDetails', label: 'Only pay to verified payout details', type: 'bool' },
          { name: 'sellersCanRequestPayouts', label: 'Sellers can request payouts', type: 'bool' }]} />}
      {tab === 'listing' && <ListingRules />}
      {tab === 'providers' && <Providers />}
      {tab === 'zones' && <Resource path="manage/delivery/zones/" newLabel="New zone" title={(r) => r.name}
        columns={[{ key: 'name', label: 'Zone' }, { key: 'cities', label: 'Cities', render: (r) => r.cities.join(', ') }, { key: 'position', label: 'Order', align: 'right' }]}
        fields={[{ name: 'name', label: 'Name' }, { name: 'cities', label: 'Cities', type: 'list', hint: 'Comma separated' }, { name: 'position', label: 'Order', type: 'number' }]} />}
      {tab === 'methods' && <Resource path="manage/delivery/methods/" newLabel="New method" title={(r) => r.name} canDelete={false}
        columns={[{ key: 'name', label: 'Method' }, { key: 'kind', label: 'Type' }, { key: 'fee', label: 'Fee', align: 'right', render: (r) => usd(r.fee) },
          { key: 'freeFrom', label: 'Free from', align: 'right', render: (r) => usd(r.freeFrom) }, { key: 'days', label: 'Days', render: (r) => `${r.minDays}–${r.maxDays}` },
          { key: 'isActive', label: 'Active', render: (r) => (r.isActive ? 'Yes' : 'No') }]}
        fields={[{ name: 'code', label: 'Code' }, { name: 'name', label: 'Name' }, { name: 'detail', label: 'Description', optional: true },
          { name: 'kind', label: 'Type', type: 'select', options: [{ value: 'courier', label: 'Courier' }, { value: 'collection', label: 'Collection' }] },
          { name: 'zone', label: 'Zone id', type: 'number', optional: true }, { name: 'fee', label: 'Fee ($)', type: 'number' }, { name: 'freeFrom', label: 'Free from ($)', type: 'number', optional: true },
          { name: 'minDays', label: 'Fewest days', type: 'number' }, { name: 'maxDays', label: 'Most days', type: 'number' }, { name: 'position', label: 'Order', type: 'number' },
          { name: 'isActive', label: 'Active', type: 'bool' }]} />}
      {tab === 'rates' && <Resource path="manage/delivery/rates/" newLabel="New rate" title={(r) => `Rate ${r.id}`}
        describe="Overrides the method’s fee for a zone, or for one seller in a zone."
        columns={[{ key: 'method', label: 'Method id' }, { key: 'zone', label: 'Zone id' }, { key: 'seller', label: 'Seller', render: (r) => r.seller ?? 'All sellers' }, { key: 'fee', label: 'Fee', align: 'right', render: (r) => usd(r.fee) }]}
        fields={[{ name: 'method', label: 'Method id', type: 'number' }, { name: 'zone', label: 'Zone id', type: 'number' }, { name: 'seller', label: 'Seller id', type: 'number', optional: true },
          { name: 'fee', label: 'Fee ($)', type: 'number' }]} />}
    </div>
  );
}

function ListingRules() {
  const { toast } = useToast();
  const { data, setData } = useData<Row>('manage/listing-rules/');
  if (!data) return <div className="skeleton h-40" />;
  const toggle = async (v: string, on: boolean) => {
    const next = on ? [...data.reviewLowRisk, v] : data.reviewLowRisk.filter((x: string) => x !== v);
    try { setData(await api.put<Row>('manage/listing-rules/', { reviewLowRisk: next })); toast('Saved.'); } catch (err) { toast(errorText(err)); }
  };
  return (
    <Block title="Listing review">
      <p className="mb-4 max-w-2xl text-sm text-soft">Changing a live product’s name, brand, category or colours always sends it back for review. Tick the smaller changes that should too.</p>
      <div className="space-y-2">{data.choices.map((c: Row) => (
        <label key={c.value} className="flex items-center gap-3 text-sm"><input type="checkbox" className="size-4 accent-ink" checked={data.reviewLowRisk.includes(c.value)} onChange={(e) => void toggle(c.value, e.target.checked)} />{c.label}</label>))}</div>
    </Block>
  );
}

function Providers() {
  const { data } = useData<Row>('manage/payments/providers/');
  return (
    <Block title="Payment providers">
      <p className="mb-4 max-w-2xl text-sm text-soft">Provider keys are kept in the server’s environment, never in the dashboard. A provider works once its keys are set.</p>
      <Table rowKey="code" rows={data?.providers} loading={!data} columns={[
        { key: 'name', label: 'Provider' }, { key: 'manual', label: 'Confirmed', render: (p) => (p.manual ? 'By hand' : 'Automatically') },
        { key: 'configured', label: 'Status', render: (p) => <Tag status={p.configured ? 'active' : 'draft'} label={p.configured ? 'Working' : 'Not set up'} /> }, { key: 'note', label: 'Note' }]} />
    </Block>
  );
}

// ------------------------------------------------------------------ security and audit logs

export function AuditPage() {
  const list = useList('manage/audit/', { q: '', category: '', area: '', from: '', to: '' });
  const { data: areas } = useData<Row>('manage/audit/areas/');
  const [open, setOpen] = useState<Row | null>(null);
  return (
    <div className="space-y-6">
      <Head title="Security and audit logs" text="Every staff change, sensitive look and refused attempt. Entries can’t be edited or deleted by anyone." />
      <div className="flex flex-wrap items-end gap-3">
        <Chips value={String(list.query.category)} onChange={(v) => list.set({ category: v })} options={[
          { value: '', label: 'Everything' }, { value: 'change', label: 'Changes' }, { value: 'access', label: 'Sensitive access' }, { value: 'security', label: 'Security' }]} />
        <Select label="Area" value={String(list.query.area)} onChange={(e) => list.set({ area: e.target.value })} className="w-44">
          <option value="">All areas</option>{areas?.areas.map((a: string) => <option key={a} value={a}>{a}</option>)}</Select>
        <Field label="From" type="date" value={String(list.query.from)} onChange={(e) => list.set({ from: e.target.value })} className="w-40" />
        <Field label="To" type="date" value={String(list.query.to)} onChange={(e) => list.set({ to: e.target.value })} className="w-40" />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Person, action, record or summary" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="Nothing recorded for these filters." columns={[
        { key: 'createdAt', label: 'When', render: (e) => when(e.createdAt) },
        { key: 'actorEmail', label: 'Who', render: (e) => <>{e.actorEmail || 'Unknown'}<span className="block text-xs text-soft">{(e.actorRoles ?? []).join(', ')}</span></> },
        { key: 'category', label: 'Type', render: (e) => <Tag status={e.category === 'security' ? 'failed' : e.category === 'access' ? 'pending' : 'draft'} label={e.categoryLabel} /> },
        { key: 'summary', label: 'What happened', className: 'max-w-md' }, { key: 'target', label: 'Record', render: (e) => (e.targetType ? `${e.targetType} ${e.targetId}` : '–') }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title="Audit entry">
        {open && <>
          <p className="text-lg">{open.summary}</p>
          <Facts items={[['When', when(open.createdAt)], ['Who', open.actorEmail], ['Roles', (open.actorRoles ?? []).join(', ')], ['Type', open.categoryLabel],
            ['Action', <code className="text-xs">{open.action}</code>], ['Record', open.targetType ? `${open.targetType} ${open.targetId}` : ''],
            ['Request', `${open.method} ${open.path} → ${open.statusCode ?? ''}`], ['IP address', open.ip], ['Browser', open.userAgent]]} />
          {open.data && Object.keys(open.data).length > 0 && <Block title="Details"><pre className="overflow-x-auto bg-ivory p-4 text-xs">{JSON.stringify(open.data, null, 2)}</pre></Block>}
        </>}
      </Panel>
    </div>
  );
}
