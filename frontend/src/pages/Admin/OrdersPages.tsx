import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { Button } from '@/components/common/Button';
import { Select, TextArea } from '@/components/common/Field';
import {
  Act, Block, Chips, errorText, Facts, Figures, Head, Notice, num, Pager, Panel, Search, SpecForm, SubNav, Table, Tag, usd, useData, useList, when,
  type FieldSpec, type Row,
} from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

function OrderNav() {
  return <SubNav items={[{ to: '/admin/orders', label: 'Orders' }, { to: '/admin/fulfilment', label: 'Fulfilment monitor' }]} />;
}

const STATUSES = [
  { value: '', label: 'All' }, { value: 'awaiting_payment', label: 'Awaiting payment' }, { value: 'paid', label: 'Paid' },
  { value: 'needs_attention', label: 'Needs attention' }, { value: 'refunded', label: 'Refunded' }, { value: 'cancelled', label: 'Cancelled' }, { value: 'expired', label: 'Expired' },
];

/** Order management (Part 11): every online order, its shipments by seller, payment and refunds. */
export default function OrdersPage() {
  const [params] = useSearchParams();
  const list = useList('manage/orders/', { status: params.get('status') ?? '', q: params.get('q') ?? '' });
  const [open, setOpen] = useState<string | null>(params.get('open'));
  return (
    <div className="space-y-6">
      <Head title="Order management" text="One order can hold shipments from several sellers. Each shipment moves on its own; the order is complete when every shipment is." />
      <OrderNav />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={STATUSES} />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Order, shipment, name, email or phone" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table rowKey="number" loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.number)} empty="No orders here."
        columns={[
          { key: 'number', label: 'Order' },
          { key: 'fullName', label: 'Customer', render: (r) => <>{r.fullName}<span className="block text-xs text-soft">{r.email}</span></> },
          { key: 'status', label: 'Payment', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
          { key: 'stage', label: 'Progress', render: (r) => (r.stage ? r.stage.charAt(0).toUpperCase() + r.stage.slice(1).replace(/_/g, ' ') : '–') },
          { key: 'shipments', label: 'Sellers', render: (r) => r.shipments.map((s: Row) => s.sellerName).join(', ') },
          { key: 'total', label: 'Total', align: 'right', render: (r) => usd(r.total) },
          { key: 'placedAt', label: 'Placed', render: (r) => when(r.placedAt) },
        ]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Order ${open}` : ''}>{open && <OrderDetail number={open} onChange={list.reload} />}</Panel>
    </div>
  );
}

const STEP_LABEL: Record<string, string> = {
  confirm_stock: 'Confirm stock', accept: 'Accept', ready: 'Mark ready', dispatch: 'Mark dispatched', deliver: 'Mark delivered',
  delivery_failed: 'Delivery failed', return: 'Mark returned', refund: 'Refund this shipment',
};
const STEP_FIELDS: Record<string, FieldSpec[]> = {
  dispatch: [{ name: 'courier', label: 'Courier', optional: true }, { name: 'trackingReference', label: 'Tracking reference', optional: true }],
  deliver: [{ name: 'receivedBy', label: 'Signed for or collected by', optional: true }],
  delivery_failed: [{ name: 'note', label: 'What happened', type: 'textarea' }],
  return: [{ name: 'note', label: 'Note', type: 'textarea', optional: true }],
};
const RETURNS = [
  { value: 'not_returned', label: 'Not sent back' }, { value: 'sellable', label: 'Back, can be sold again' }, { value: 'damaged', label: 'Back, damaged' },
  { value: 'awaiting_inspection', label: 'Back, to inspect' }, { value: 'unsuitable', label: 'Back, can’t be resold' },
];

export function OrderDetail({ number, onChange }: { number: string; onChange?: () => void }) {
  const can = useCan();
  const { data: o, reload, setData, error } = useData<Row>(`manage/orders/${number}/`);
  if (error) return <Notice tone="alert">{error}</Notice>;
  if (!o) return <div className="skeleton h-64" />;
  const manage = can(CAP.ordersManage);
  const done = (r?: Row) => { if (r?.number) setData(r); else void reload(); onChange?.(); };
  return (
    <>
      <div className="flex flex-wrap items-center gap-3"><Tag status={o.status} label={o.statusLabel} />{o.stage && <span className="text-sm text-soft">{o.stage.charAt(0).toUpperCase() + o.stage.slice(1).replace(/_/g, ' ')}</span>}</div>
      {((manage && o.canCancel) || (can(CAP.refunds) && o.status === 'needs_attention')) && <div className="flex flex-wrap gap-2">
        {manage && o.canCancel && <Act label="Cancel order" run={(i) => api.post(`manage/orders/${number}/cancel/`, i)} onDone={done} done="Order cancelled. Reserved stock has been released."
          ask={{ title: `Cancel ${number}?`, text: 'Only unpaid orders can be cancelled. The customer is emailed.', field: 'reason', required: true, confirm: 'Cancel order' }} />}
        {can(CAP.refunds) && o.status === 'needs_attention' && <Act label="Refund the payment" run={(i) => api.post(`manage/orders/${number}/refund-payment/`, i)} onDone={done}
          done="Refund recorded. Pay it from Payments and finance → Refunds." ask={{ title: 'Refund the whole payment', text: 'For a payment that arrived after the order expired or was cancelled.', field: 'reason', confirm: 'Record refund' }} />}
      </div>}
      {o.cancelReason && <Notice>Cancelled: {o.cancelReason}</Notice>}
      <Block title="Customer and delivery">
        <Facts items={[['Customer', `${o.fullName} · ${o.email}`], ['Phone', o.phone], ['Account', o.customer || 'Guest checkout'],
          ['Delivery', o.isCollection ? `${o.deliveryMethodName} (collection)` : o.deliveryMethodName],
          ['Address', o.isCollection ? '' : [o.addressLine1, o.suburb, o.city].filter(Boolean).join(', ')], ['Instructions', o.instructions],
          ['Placed', when(o.placedAt)], ['Paid', when(o.paidAt)], ['Pay by', o.status === 'awaiting_payment' ? when(o.paymentDueAt) : '']]} />
      </Block>
      <Block title="Money">
        <Facts items={[['Items', usd(o.subtotal)], ['Delivery', usd(o.deliveryTotal)], ['Discount', o.discountTotal ? `− ${usd(o.discountTotal)}${o.couponCode ? ` (${o.couponCode})` : ''}` : ''],
          ['Total', usd(o.total)],
          ['Owed to sellers', usd(o.shipments.reduce((a: number, s: Row) => a + Number(s.sellerPayable), 0))]]} />
        {o.payments?.length > 0 && <div className="mt-4"><Table rowKey="reference" rows={o.payments} columns={[
          { key: 'reference', label: 'Payment' }, { key: 'provider', label: 'Method', render: (p) => p.provider.replace(/_/g, ' ') }, { key: 'status', label: 'Status', render: (p) => <Tag status={p.status} /> },
          { key: 'amount', label: 'Amount', align: 'right', render: (p) => usd(p.amount) }, { key: 'verifiedAt', label: 'Verified', render: (p) => when(p.verifiedAt) }]} /></div>}
        {o.refunds?.length > 0 && <div className="mt-4"><Table rowKey="number" rows={o.refunds} columns={[
          { key: 'number', label: 'Refund' }, { key: 'shipment', label: 'Shipment', render: (r) => r.shipment ?? 'Whole order' },
          { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'amount', label: 'Amount', align: 'right', render: (r) => usd(r.amount) },
          { key: 'paidOn', label: 'Paid', render: (r) => when(r.paidOn, false) }]} /></div>}
      </Block>
      {o.shipments.map((s: Row) => <ShipmentBlock key={s.number} order={number} s={s} manage={manage} refunds={can(CAP.refunds)} onDone={done} />)}
      <Block title="Timeline">
        <ul className="space-y-2 text-sm">{o.timeline.map((e: Row, i: number) => (
          <li key={i}><span className="text-soft">{when(e.createdAt)}</span> · {e.label}{e.shipment && ` (${e.shipment})`}{e.message && `: ${e.message}`}</li>))}</ul>
      </Block>
    </>
  );
}

function ShipmentBlock({ order, s, manage, refunds, onDone }: { order: string; s: Row; manage: boolean; refunds: boolean; onDone: (r?: Row) => void }) {
  const { toast } = useToast();
  const [step, setStep] = useState<string | null>(null);
  const steps = (s.actions as string[]).filter((a) => (a === 'refund' ? refunds : manage));
  const run = async (name: string, body: Row) => {
    const r = await api.post<Row>(`manage/orders/${order}/shipments/${s.number}/${name}/`, body);
    toast(`${STEP_LABEL[name] ?? name}: done.`); setStep(null); onDone(r);
  };
  return (
    <Block title={`Shipment ${s.number}`} aside={<Tag status={s.status} label={s.statusLabel} />}>
      <Facts items={[['Seller', `${s.sellerName}${s.seller ? ` · ${s.seller}` : ''}`], ['Estimated delivery', when(s.estimated, false)], ['Courier', [s.courier, s.trackingReference].filter(Boolean).join(' · ')],
        ['Accepted', s.acceptedAt ? when(s.acceptedAt) : ''], ['Dispatched', s.dispatchedAt ? when(s.dispatchedAt) : ''],
        ['Delivered', s.deliveredAt ? `${when(s.deliveredAt)}${s.receivedBy ? `, to ${s.receivedBy}` : ''}` : ''], ['Delivery note', s.deliveryNote],
        ['Owed to the seller', usd(s.sellerPayable)], ['VEYRA markup before discounts', usd(s.markupTotal)], ['Refunded', s.refundedAt ? when(s.refundedAt) : '']]} />
      <div className="mt-4"><Table rows={s.lines} columns={[
        { key: 'productName', label: 'Item', render: (l) => <>{l.productName}<span className="block text-xs text-soft">{l.sku} · {l.colour} {l.size}</span></> },
        { key: 'quantity', label: 'Qty', align: 'right' }, { key: 'unitSupplierPrice', label: 'Supplier', align: 'right', render: (l) => usd(l.unitSupplierPrice) },
        { key: 'unitMarkup', label: 'Markup', align: 'right', render: (l) => usd(l.unitMarkup) }, { key: 'lineTotal', label: 'Customer paid', align: 'right', render: (l) => usd(l.lineTotal) }]} /></div>
      {s.issues?.length > 0 && <div className="mt-4 space-y-2">{s.issues.map((i: Row) => (
        <Notice key={i.id} tone={i.resolvedAt ? 'info' : 'alert'}>{i.kindLabel} ({i.raisedByLabel ?? i.raisedBy}): {i.message}{i.resolution && ` · Resolved: ${i.resolution}`}</Notice>))}</div>}
      {steps.length > 0 && <div className="mt-4 flex flex-wrap gap-2">
        {steps.map((a) => <button key={a} type="button" onClick={() => setStep(step === a ? null : a)}
          className={`border px-3 py-1.5 text-sm ${step === a ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink'}`}>{STEP_LABEL[a] ?? a}</button>)}
      </div>}
      {step && step !== 'refund' && (
        <div className="mt-4 border border-line p-4">
          {STEP_FIELDS[step] ? <SpecForm key={step} fields={STEP_FIELDS[step]} value={{}} submitLabel={STEP_LABEL[step]} onSubmit={(v) => run(step, v)} onCancel={() => setStep(null)} />
            : <div className="flex gap-3"><Button className="min-h-11" onClick={() => run(step, {}).catch((e) => toast(errorText(e)))}>{STEP_LABEL[step]}</Button>
              <Button variant="outline" className="min-h-11" onClick={() => setStep(null)}>Cancel</Button></div>}
          <p className="mt-3 text-xs text-soft">This is done on the seller’s behalf and recorded in the audit log.</p>
        </div>)}
      {step === 'refund' && <RefundForm lines={s.lines} onCancel={() => setStep(null)} onSubmit={(v) => run('refund', v)} />}
    </Block>
  );
}

function RefundForm({ lines, onSubmit, onCancel }: { lines: Row[]; onSubmit: (v: Row) => Promise<void>; onCancel: () => void }) {
  const { toast } = useToast();
  const [reason, setReason] = useState('');
  const [returns, setReturns] = useState<Record<string, string>>(() => Object.fromEntries(lines.map((l) => [String(l.id), 'not_returned'])));
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!reason.trim()) return toast('Say why the shipment is refunded.');
    setBusy(true);
    try { await onSubmit({ reason, returns }); } catch (err) { toast(errorText(err)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-4 space-y-4 border border-line p-4">
      <p className="text-sm">Refunds what the customer paid for this shipment. The seller’s settlement is reversed; stock comes back only for items returned in sellable condition.</p>
      <TextArea label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} />
      {lines.map((l) => (
        <Select key={l.id} label={`${l.productName} (${l.colour} ${l.size}) × ${l.quantity}`} value={returns[String(l.id)]} onChange={(e) => setReturns((r) => ({ ...r, [String(l.id)]: e.target.value }))}>
          {RETURNS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </Select>))}
      <div className="flex gap-3"><Button className="min-h-11" disabled={busy} onClick={() => void submit()}>{busy ? 'Working' : 'Record refund'}</Button><Button variant="outline" className="min-h-11" onClick={onCancel}>Cancel</Button></div>
    </div>
  );
}

// ------------------------------------------------------------------ fulfilment monitor

export function FulfilmentPage() {
  const { data: f, error, reload } = useData<Row>('manage/fulfilment/');
  const can = useCan();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-6">
      <Head title="Order management" text="Shipments past their dispatch date, open problems, and sellers who keep failing to fulfil." />
      <OrderNav />
      {error && <Notice tone="alert">{error}</Notice>}
      {!f ? <div className="skeleton h-64" /> : <>
        <Figures items={[
          { label: 'New, stock to confirm', value: num(f.counts.new) }, { label: 'Awaiting acceptance', value: num(f.counts.awaitingAcceptance) },
          { label: 'Accepted, not dispatched', value: num(f.counts.awaitingDispatch) }, { label: 'In transit', value: num(f.counts.inTransit) },
          { label: 'Delivered', value: num(f.counts.delivered) }, { label: 'Delivery failed', value: num(f.counts.deliveryFailed), tone: f.counts.deliveryFailed ? 'alert' : undefined },
          { label: 'Late', value: num(f.counts.late), tone: f.counts.late ? 'alert' : undefined }, { label: 'Open problems', value: num(f.counts.disputed), tone: f.counts.disputed ? 'alert' : undefined },
        ]} />
        {f.alerts.length > 0 && <Notice tone="alert">Sellers to follow up: {f.alerts.map((a: Row) => `${a.store} (${a.notFulfilled} not fulfilled, ${a.late} late)`).join('; ')}.</Notice>}
        <Block title="Late shipments">
          <Table rowKey="number" rows={f.late} onOpen={(r) => setOpen(r.order)} empty="Nothing is late." columns={[
            { key: 'number', label: 'Shipment' }, { key: 'order', label: 'Order' }, { key: 'seller', label: 'Seller' },
            { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
            { key: 'dispatchBy', label: 'Due to dispatch', render: (r) => when(r.dispatchBy, false) }, { key: 'paidAt', label: 'Paid', render: (r) => when(r.paidAt) }]} />
        </Block>
        <Block title="Open problems" aside={can(CAP.support) ? <Link to="/admin/support/disputes" className="text-sm underline">Resolve in Support</Link> : undefined}>
          <Table rows={f.disputes} empty="No open problems." columns={[
            { key: 'shipment', label: 'Shipment' }, { key: 'kind', label: 'Problem' }, { key: 'raisedBy', label: 'Raised by' },
            { key: 'message', label: 'Message', className: 'max-w-sm' }, { key: 'createdAt', label: 'Raised', render: (r) => when(r.createdAt) }]} />
        </Block>
        <Block title="Seller fulfilment, last 90 days">
          <Table rowKey="sellerId" rows={f.sellers} empty="No shipments in the last 90 days." columns={[
            { key: 'store', label: 'Store', render: (r) => <>{r.store}{r.alert && <> <Tag status="needs_attention" label="Follow up" /></>}</> },
            { key: 'shipments', label: 'Shipments', align: 'right' }, { key: 'delivered', label: 'Delivered', align: 'right' },
            { key: 'late', label: 'Late', align: 'right' }, { key: 'notFulfilled', label: 'Not fulfilled', align: 'right' },
            { key: 'averageHoursToAccept', label: 'Hours to accept', align: 'right', render: (r) => r.averageHoursToAccept ?? '–' }]} />
        </Block>
        <button type="button" onClick={() => void reload()} className="text-sm underline">Refresh</button>
      </>}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Order ${open}` : ''}>{open && <OrderDetail number={open} onChange={reload} />}</Panel>
    </div>
  );
}
