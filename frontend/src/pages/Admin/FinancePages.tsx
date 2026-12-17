import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import {
  Act, Block, Chips, Facts, Figures, Head, Notice, num, Pager, Panel, Search, SpecForm, SubNav, Table, Tag, usd, useData, useList, when, type Row,
} from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

const today = () => new Date().toISOString().slice(0, 10);
const words = (v?: string | null) => (v ? v.charAt(0).toUpperCase() + v.slice(1).replace(/_/g, ' ') : '');

function FinanceNav() {
  return <SubNav items={[
    { to: '/admin/finance', label: 'Summary' }, { to: '/admin/finance/payments', label: 'Customer payments' },
    { to: '/admin/finance/settlements', label: 'Settlements' }, { to: '/admin/finance/payouts', label: 'Payouts' },
    { to: '/admin/finance/accounts', label: 'Payout details' }, { to: '/admin/finance/refunds', label: 'Refunds' }, { to: '/admin/finance/ledger', label: 'Ledger' },
  ]} />;
}

function Page({ text, children }: { text?: string; children: React.ReactNode }) {
  return <div className="space-y-6"><Head title="Payments and finance" text={text} /><FinanceNav />{children}</div>;
}

/** Finance summary (Part 31): customer money in, what is owed to sellers, VEYRA's markup and refunds, from the ledger. */
export default function FinancePage() {
  const { data: f, error } = useData<Row>('manage/finance-summary/');
  const g = (x: Row) => `${num(x.count)} · ${usd(x.amount)}`;
  return (
    <Page text="Customers pay VEYRA; VEYRA pays sellers their supplier price once each settlement is approved. Figures come straight from payments, settlements and the ledger.">
      {error && <Notice tone="alert">{error}</Notice>}
      {!f ? <div className="skeleton h-64" /> : <>
        <Block title="Money in">
          <Figures items={[
            { label: 'Customer payments verified', value: usd(f.customerPayments.amount), note: `${num(f.customerPayments.count)} payments`, to: '/admin/finance/payments' },
            { label: 'Paid but not matched to an order', value: usd(f.unallocated.amount), note: `${num(f.unallocated.count)} payments`, tone: f.unallocated.count ? 'alert' : undefined },
            { label: 'Cash held (ledger)', value: usd(f.ledger.cash) }, { label: 'VEYRA markup earned', value: usd(f.ledger.markupRevenue) },
            { label: 'Delivery fees', value: usd(f.ledger.deliveryFees) }, { label: 'Discounts VEYRA paid for', value: usd(f.ledger.discounts) },
            { label: 'Payment fees', value: usd(f.ledger.paymentFees) },
          ]} />
        </Block>
        <Block title="Owed to sellers">
          <Figures items={[
            { label: 'Owed to sellers (ledger)', value: usd(f.ledger.owedToSellers) },
            { label: 'Waiting on the order', value: g(f.awaitingSettlement), to: '/admin/finance/settlements' },
            { label: 'Ready to approve', value: g(f.readyForApproval), to: '/admin/finance/settlements?status=ready', tone: f.readyForApproval.count ? 'alert' : undefined },
            { label: 'Approved, not paid yet', value: g(f.approvedNotPaid), to: '/admin/finance/settlements?status=pending' },
            { label: 'On hold or disputed', value: g(f.onHold), to: '/admin/finance/settlements?status=on_hold' },
            { label: 'Payouts waiting', value: g(f.payoutsWaiting), to: '/admin/finance/payouts' },
            { label: 'Payouts paid', value: g(f.payoutsPaid) }, { label: 'Payouts failed', value: g(f.payoutsFailed), tone: f.payoutsFailed.count ? 'alert' : undefined },
            { label: 'Recoveries from sellers', value: g(f.recoveries) },
          ]} />
        </Block>
        <Block title="Refunds">
          <Figures cols={3} items={[
            { label: 'Refunds to pay', value: g(f.refundsOwed), to: '/admin/finance/refunds', tone: f.refundsOwed.count ? 'alert' : undefined },
            { label: 'Refunds paid', value: g(f.refundsPaid) }, { label: 'Refunds owed (ledger)', value: usd(f.ledger.refundsOwed) },
          ]} />
        </Block>
      </>}
    </Page>
  );
}

// ------------------------------------------------------------------ customer payments

export function PaymentsPage() {
  const can = useCan();
  const list = useList('manage/payments/', { status: 'pending', reference: '' });
  const [open, setOpen] = useState<Row | null>(null);
  return (
    <Page text="Bank transfers are confirmed by hand once the money shows in VEYRA’s account. Online providers confirm themselves.">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
          { value: 'pending', label: 'Waiting' }, { value: 'verified', label: 'Verified' }, { value: 'failed', label: 'Failed' }, { value: 'cancelled', label: 'Cancelled' }, { value: '', label: 'All' }]} />
        <Search value={String(list.query.reference)} onChange={(v) => list.set({ reference: v })} placeholder="Payment reference" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table rowKey="reference" loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No payments here." columns={[
        { key: 'reference', label: 'Reference' }, { key: 'order', label: 'Order' }, { key: 'email', label: 'Customer' }, { key: 'provider', label: 'Method', render: (r) => words(r.provider) },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'amount', label: 'Due', align: 'right', render: (r) => usd(r.amount) },
        { key: 'amountReceived', label: 'Received', align: 'right', render: (r) => usd(r.amountReceived) }, { key: 'createdAt', label: 'Started', render: (r) => when(r.createdAt) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Payment ${open.reference}` : ''}>
        {open && <>
          <Facts items={[['Order', `${open.order} (${open.orderStatus})`], ['Customer', `${open.customer || ''} ${open.email}`], ['Method', words(open.provider)],
            ['Status', <Tag status={open.status} />], ['Amount due', usd(open.amount)], ['Pay by', when(open.due)], ['Received', open.amountReceived ? `${usd(open.amountReceived)} on ${when(open.receivedOn, false)}` : ''],
            ['Bank or provider reference', open.providerReference], ['Verified', open.verifiedAt ? `${when(open.verifiedAt)} by ${open.verifiedBy}` : ''], ['Note', open.note]]} />
          {open.status === 'pending' && can(CAP.payments) && <>
            <Block title="Confirm the money arrived">
              <SpecForm value={{ amountReceived: open.amount, receivedOn: today() }} submitLabel="Confirm payment"
                fields={[{ name: 'amountReceived', label: 'Amount received', type: 'number' }, { name: 'receivedOn', label: 'Received on', type: 'date' },
                  { name: 'bankReference', label: 'Bank reference' }, { name: 'note', label: 'Note', type: 'textarea', optional: true }]}
                onSubmit={async (v) => { setOpen(await api.post<Row>(`manage/payments/${open.id}/confirm/`, v)); void list.reload(); }} />
            </Block>
            <Act label="Mark as failed" run={(i) => api.post(`manage/payments/${open.id}/fail/`, i)} onDone={(r) => { setOpen(r); void list.reload(); }} done="Marked as failed."
              ask={{ title: 'This payment failed', text: 'The customer is told and can pay again before the order expires.', field: 'reason', required: true, confirm: 'Mark failed' }} />
          </>}
        </>}
      </Panel>
    </Page>
  );
}

// ------------------------------------------------------------------ settlements

const S_STATUSES = [
  { value: 'ready', label: 'Ready to approve' }, { value: 'pending', label: 'Approved, not paid' }, { value: 'on_hold', label: 'On hold' },
  { value: 'disputed', label: 'Disputed' }, { value: 'awaiting_delivery', label: 'Awaiting delivery' }, { value: 'paid', label: 'Paid' }, { value: '', label: 'All' },
];

export function SettlementsPage() {
  const can = useCan();
  const [params] = useSearchParams();
  const list = useList('manage/settlements/', { status: params.get('status') ?? 'ready', q: '' });
  const [open, setOpen] = useState<number | null>(null);
  return (
    <Page text="One settlement per shipment: the supplier price owed to the seller. Approve once the release point is reached and the checks pass.">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={S_STATUSES} />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Order, shipment or seller" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.id)} empty="No settlements here." columns={[
        { key: 'shipment', label: 'Shipment', render: (r) => <>{r.shipment}{r.kind === 'recovery' && <span className="block text-xs text-sale">Recovery</span>}</> },
        { key: 'sellerName', label: 'Seller' }, { key: 'customerPayment', label: 'Customer payment' },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
        { key: 'amount', label: 'Owed', align: 'right', render: (r) => usd(r.amount) }, { key: 'markup', label: 'VEYRA markup', align: 'right', render: (r) => usd(r.markup) },
        { key: 'createdAt', label: 'Created', render: (r) => when(r.createdAt, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={open !== null} onClose={() => setOpen(null)} title="Settlement">{open !== null && <SettlementDetail id={open} manage={can(CAP.payouts)} onChange={list.reload} />}</Panel>
    </Page>
  );
}

function SettlementDetail({ id, manage, onChange }: { id: number; manage: boolean; onChange: () => void }) {
  const { data: s, setData } = useData<Row>(`manage/settlements/${id}/`);
  if (!s) return <div className="skeleton h-64" />;
  const done = (r: Row) => { setData(r); onChange(); };
  const reason = (title: string, confirm: string) => ({ title, field: 'reason', required: true, confirm });
  return (
    <>
      <div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{usd(s.amount)}</h2><Tag status={s.status} label={s.statusLabel} /></div>
      {manage && <div className="flex flex-wrap gap-2">
        {s.status === 'ready' && <Act label="Approve" variant="primary" run={() => api.post(`manage/settlements/${id}/approve/`)} onDone={done} done="Approved. It can go into the next payout." />}
        {['ready', 'pending', 'awaiting_delivery', 'awaiting_dispatch', 'awaiting_acceptance'].includes(s.status) && <Act label="Hold" run={(i) => api.post(`manage/settlements/${id}/hold/`, i)} onDone={done} done="On hold." ask={reason('Hold this settlement', 'Hold')} />}
        {['on_hold', 'disputed'].includes(s.status) && <Act label="Release hold" run={() => api.post(`manage/settlements/${id}/release/`)} onDone={done} done="Released." />}
        {['ready', 'on_hold', 'disputed'].includes(s.status) && <Act label="Reject" run={(i) => api.post(`manage/settlements/${id}/reject/`, i)} onDone={done} done="Rejected." ask={reason('Reject this settlement', 'Reject')} />}
      </div>}
      {s.statusNote && <Notice>{s.statusNote}</Notice>}
      <Block title="Checks">
        <ul className="space-y-1.5 text-sm">{s.checks.map((c: Row) => <li key={c.key} className={c.ok ? '' : 'text-sale'}>{c.ok ? '✓' : '✗'} {c.label}</li>)}</ul>
      </Block>
      <Facts items={[['Seller', `${s.sellerName} · ${s.seller}`], ['Order', s.order], ['Shipment', s.shipment], ['Customer payment', s.customerPayment],
        ['Supplier total', `${usd(s.supplierTotal)} for ${s.quantity} items`], ['VEYRA markup', usd(s.markup)], ['Payment fees', usd(s.paymentFees)], ['Owed to seller', usd(s.amount)],
        ['Approved', s.approvedAt ? `${when(s.approvedAt)} by ${s.approvedBy}` : ''], ['Payout', s.payoutNumber ? `${s.payoutNumber} · ${s.payoutMethod} · ${s.payoutReference} · ${when(s.paidOn, false)}` : '']]} />
    </>
  );
}

// ------------------------------------------------------------------ payouts

export function PayoutsPage() {
  const can = useCan();
  const list = useList('manage/payouts/', { status: 'requested' });
  const [open, setOpen] = useState<Row | null>(null);
  const [creating, setCreating] = useState(false);
  const { toast } = useToast();
  const done = (r: Row) => { setOpen(r); void list.reload(); };
  return (
    <Page text="A payout groups a seller’s approved settlements into one transfer. Record the bank or mobile money reference once it is sent.">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
          { value: 'requested', label: 'Requested' }, { value: 'approved', label: 'Approved, to pay' }, { value: 'paid', label: 'Paid' },
          { value: 'failed', label: 'Failed' }, { value: 'rejected', label: 'Rejected' }, { value: '', label: 'All' }]} />
        {can(CAP.payouts) && <button type="button" className="border border-ink bg-ink px-4 py-2 text-sm text-paper" onClick={() => setCreating(true)}>New payout</button>}
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No payouts here." columns={[
        { key: 'number', label: 'Payout' }, { key: 'seller', label: 'Seller' }, { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
        { key: 'amount', label: 'Amount', align: 'right', render: (r) => usd(r.amount) }, { key: 'settlements', label: 'Shipments', align: 'right', render: (r) => num(r.settlements.length) },
        { key: 'createdAt', label: 'Created', render: (r) => when(r.createdAt, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={creating} onClose={() => setCreating(false)} title="New payout">
        <p className="text-sm text-soft">Includes every approved settlement of this seller that isn’t in a payout yet. The seller needs verified payout details.</p>
        <SpecForm value={{}} submitLabel="Create payout" fields={[{ name: 'seller', label: 'Seller’s account email' }]}
          onSubmit={async (v) => { const r = await api.post<Row>('manage/payouts/', v); toast(`Payout ${r.number} created.`); setCreating(false); done(r); }} />
      </Panel>
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Payout ${open.number}` : ''}>
        {open && <>
          <div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{usd(open.amount)}</h2><Tag status={open.status} label={open.statusLabel} /></div>
          {can(CAP.payouts) && <div className="flex flex-wrap gap-2">
            {open.status === 'requested' && <Act label="Approve" variant="primary" run={() => api.post(`manage/payouts/${open.id}/approve/`)} onDone={done} done="Approved. Send the money, then record it." />}
            {open.status === 'requested' && <Act label="Reject" run={(i) => api.post(`manage/payouts/${open.id}/reject/`, i)} onDone={done} done="Rejected. The settlements are free again."
              ask={{ title: 'Reject this payout request', field: 'reason', required: true, confirm: 'Reject' }} />}
            {open.status === 'approved' && <Act label="Mark as failed" run={(i) => api.post(`manage/payouts/${open.id}/fail/`, i)} onDone={done} done="Marked as failed."
              ask={{ title: 'The transfer failed', field: 'reason', required: true, confirm: 'Mark failed' }} />}
          </div>}
          {open.reason && <Notice>{open.reason}</Notice>}
          <Facts items={[['Seller', open.seller], ['Pay to', open.account], ['Shipments', open.settlements.join(', ')], ['Approved', open.approvedAt ? `${when(open.approvedAt)} by ${open.approvedBy}` : ''],
            ['Paid', open.paidOn ? `${usd(open.amountPaid)} on ${when(open.paidOn, false)} · ${words(open.method)} · ${open.reference} (by ${open.paidBy})` : ''], ['Notes', open.notes]]} />
          {open.status === 'approved' && can(CAP.payouts) && <Block title="Record the transfer">
            <SpecForm value={{ amount: open.amount, paidOn: today(), method: 'bank_transfer' }} submitLabel="Mark paid"
              fields={[{ name: 'amount', label: 'Amount sent', type: 'number' }, { name: 'method', label: 'Method', type: 'select', options: [{ value: 'bank_transfer', label: 'Bank transfer' }, { value: 'mobile_money', label: 'Mobile money' }] },
                { name: 'reference', label: 'Transfer reference' }, { name: 'paidOn', label: 'Sent on', type: 'date' }, { name: 'notes', label: 'Notes', type: 'textarea', optional: true }]}
              onSubmit={async (v) => { done(await api.post<Row>(`manage/payouts/${open.id}/pay/`, v)); toast('Payout recorded. The seller has been told.'); }} />
          </Block>}
        </>}
      </Panel>
    </Page>
  );
}

// ------------------------------------------------------------------ payout details

export function PayoutAccountsPage() {
  const can = useCan();
  const { toast } = useToast();
  const list = useList('manage/payout-accounts/', { status: 'pending' });
  const [shown, setShown] = useState<Record<number, string>>({});
  return (
    <Page text="Sellers’ bank and mobile money details. Check the name matches the seller before verifying; payouts only go to verified details. Showing a full number is logged.">
      <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[
        { value: 'pending', label: 'To check' }, { value: 'verified', label: 'Verified' }, { value: 'rejected', label: 'Rejected' }, { value: 'replaced', label: 'Replaced' }, { value: '', label: 'All' }]} />
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} empty="Nothing here." columns={[
        { key: 'seller', label: 'Seller' }, { key: 'methodLabel', label: 'Method' }, { key: 'accountName', label: 'Name on account' },
        { key: 'bankName', label: 'Bank or provider', render: (r) => [r.bankName, r.branch, r.mobileProvider].filter(Boolean).join(' · ') || '–' },
        { key: 'number', label: 'Number', render: (r) => shown[r.id] ?? r.number },
        { key: 'status', label: 'Status', render: (r) => <><Tag status={r.status} label={r.statusLabel} />{r.reviewNote && <span className="block text-xs text-soft">{r.reviewNote}</span>}</> },
        { key: 'actions', label: '', render: (r) => can(CAP.payouts) ? <div className="flex flex-wrap gap-2">
          {!shown[r.id] && <Act small label="Show number" run={() => api.post<Row>(`manage/payout-accounts/${r.id}/reveal/`)} onDone={(x) => setShown((s) => ({ ...s, [r.id]: x.number }))} done="Shown. This look is logged." />}
          {r.status === 'pending' && <Act small variant="primary" label="Verify" run={(i) => api.post(`manage/payout-accounts/${r.id}/verify/`, i)} onDone={list.reload} done="Verified."
            ask={{ title: 'Verify these payout details', text: 'Payouts will go to this account.', field: 'note', fieldLabel: 'Note', confirm: 'Verify' }} />}
          {r.status === 'pending' && <Act small label="Reject" run={(i) => api.post(`manage/payout-accounts/${r.id}/reject/`, i)} onDone={list.reload} done="Rejected. The seller has been asked to fix them."
            ask={{ title: 'Reject these payout details', field: 'note', fieldLabel: 'What the seller should fix', required: true, confirm: 'Reject' }} />}
        </div> : null }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      {Object.keys(shown).length > 0 && <button type="button" className="text-sm underline" onClick={() => { setShown({}); toast('Numbers hidden.'); }}>Hide full numbers</button>}
    </Page>
  );
}

// ------------------------------------------------------------------ refunds

export function RefundsPage() {
  const can = useCan();
  const list = useList('manage/refunds/', { status: 'approved' });
  const [open, setOpen] = useState<Row | null>(null);
  return (
    <Page text="Approved refunds wait here until the money is sent back to the customer.">
      <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[{ value: 'approved', label: 'To pay' }, { value: 'paid', label: 'Paid' }, { value: '', label: 'All' }]} />
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={setOpen} empty="No refunds here." columns={[
        { key: 'number', label: 'Refund' }, { key: 'order', label: 'Order' }, { key: 'shipment', label: 'Shipment', render: (r) => r.shipment ?? 'Whole order' },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'amount', label: 'Amount', align: 'right', render: (r) => usd(r.amount) },
        { key: 'createdAt', label: 'Approved', render: (r) => when(r.createdAt, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={!!open} onClose={() => setOpen(null)} title={open ? `Refund ${open.number}` : ''}>
        {open && <>
          <Facts items={[['Order', open.order], ['Shipment', open.shipment ?? 'Whole order'], ['Amount', usd(open.amount)], ['Reason', open.reason], ['Approved by', open.approvedBy],
            ['Paid', open.paidOn ? `${usd(open.amountPaid)} on ${when(open.paidOn, false)} · ${open.method} · ${open.reference} (by ${open.paidBy})` : '']]} />
          {open.status === 'approved' && can(CAP.refunds) && <Block title="Record the refund payment">
            <SpecForm value={{ amount: open.amount, paidOn: today() }} submitLabel="Mark refund paid"
              fields={[{ name: 'amount', label: 'Amount sent', type: 'number' }, { name: 'method', label: 'How it was returned', hint: 'e.g. Bank transfer, EcoCash' },
                { name: 'reference', label: 'Reference' }, { name: 'paidOn', label: 'Sent on', type: 'date' }]}
              onSubmit={async (v) => { setOpen(await api.post<Row>(`manage/refunds/${open.id}/pay/`, v)); void list.reload(); }} />
          </Block>}
        </>}
      </Panel>
    </Page>
  );
}

// ------------------------------------------------------------------ ledger

export function LedgerPage() {
  const { data: b } = useData<Row>('manage/ledger/balances/');
  const list = useList('manage/ledger/', { order: '' });
  return (
    <Page text="Double-entry records of every movement of money. Entries are never edited; mistakes are corrected with a reversal.">
      {b && <Figures items={Object.entries(b.balances as Record<string, Row>).map(([k, v]) => ({ label: v.label, value: usd(v.amount), note: k }))} />}
      <Search value={String(list.query.order)} onChange={(v) => list.set({ order: v })} placeholder="Order number" />
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      {list.loading && !list.data ? <div className="skeleton h-40" /> : (
        <ul className="divide-y divide-line border-y border-line">
          {list.data?.results.map((t: Row) => (
            <li key={t.id} className="py-3 text-sm">
              <p><span className="font-medium">{t.memo}</span> <span className="text-soft">· {t.kind.replace(/_/g, ' ')} · {t.order ?? ''} · {when(t.createdAt)}{t.createdBy && ` · ${t.createdBy}`}</span></p>
              <table className="mt-2 w-full max-w-xl text-xs"><tbody>{t.entries.map((e: Row, i: number) => (
                <tr key={i} className="border-t border-line"><td className="py-1">{e.accountLabel}{e.seller && ` · ${e.seller}`}</td>
                  <td className="text-right tabular-nums">{e.debit ? usd(e.debit) : ''}</td><td className="text-right tabular-nums">{e.credit ? usd(e.credit) : ''}</td></tr>))}</tbody></table>
            </li>))}
          {list.data && !list.data.results.length && <li className="py-10 text-center text-soft">No ledger records.</li>}
        </ul>)}
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
    </Page>
  );
}
