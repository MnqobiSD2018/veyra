import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '@/services/api';
import { Act, Block, Chips, Facts, Figures, Head, Notice, num, Pager, Panel, Search, Table, Tag, usd, useData, useList, when, type Row } from '@/components/admin/kit';

const STATUSES = [
  { value: 'pending', label: 'Waiting for review' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Not approved' },
  { value: 'suspended', label: 'Suspended' }, { value: 'draft', label: 'Not sent yet' }, { value: '', label: 'All' },
];

/** Seller management (Part 11): applications, decisions, and each store's products, orders, earnings and complaints. */
export default function SellersPage() {
  const [params] = useSearchParams();
  const list = useList('manage/sellers/', { status: params.get('status') ?? 'pending', q: '' });
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="space-y-6">
      <Head title="Seller management" text="Read each application and its documents before deciding. Every decision is emailed to the seller and kept in the audit log." />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status ?? '')} onChange={(v) => list.set({ status: v })} options={STATUSES} />
        <Search value={String(list.query.q ?? '')} onChange={(v) => list.set({ q: v })} placeholder="Store, name or email" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.id)} empty="No sellers here."
        columns={[
          { key: 'storeName', label: 'Store' },
          { key: 'name', label: 'Owner', render: (r) => <>{r.name}<span className="block text-xs text-soft">{r.email}</span></> },
          { key: 'businessType', label: 'Business', render: (r) => (r.businessType === 'registered' ? r.businessName || 'Registered business' : 'Individual') },
          { key: 'city', label: 'City' },
          { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
          { key: 'submittedAt', label: 'Sent', render: (r) => when(r.submittedAt, false) },
        ]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={open !== null} onClose={() => setOpen(null)} title="Seller">{open !== null && <SellerDetail id={open} onChange={list.reload} />}</Panel>
    </div>
  );
}

function SellerDetail({ id, onChange }: { id: number; onChange: () => void }) {
  const { data: s, reload } = useData<Row>(`manage/sellers/${id}/`);
  const { data: sum } = useData<Row>(s?.status === 'approved' || s?.status === 'suspended' ? `manage/seller-summary/${id}/` : null);
  if (!s) return <div className="skeleton h-64" />;
  const done = () => { void reload(); onChange(); };
  const act = (verb: string) => (input: Record<string, string>) => api.post(`manage/sellers/${id}/${verb}/`, input);
  return (
    <>
      <div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{s.storeName}</h2><Tag status={s.status} label={s.statusLabel} /></div>
      <div className="flex flex-wrap gap-2">
        {s.status === 'pending' && <>
          <Act label="Approve" variant="primary" run={act('approve')} onDone={done} done="Approved. The store is open and the seller has been emailed."
            ask={{ title: `Approve ${s.storeName}?`, text: 'The account becomes a seller account and the store opens.', field: 'reason', fieldLabel: 'Note to the seller', confirm: 'Approve' }} />
          <Act label="Reject" run={act('reject')} onDone={done} done="Rejected. The seller has been told what to fix."
            ask={{ title: 'Not approved', text: 'Say what needs to change. The applicant sees this and can resend.', field: 'reason', required: true, confirm: 'Reject' }} />
        </>}
        {s.status === 'approved' && <Act label="Suspend store" run={act('suspend')} onDone={done} done="Suspended. Products are off the shop and payouts are paused."
          ask={{ title: `Suspend ${s.storeName}?`, text: 'Products leave the shop; the till, orders and payouts close until reinstated.', field: 'reason', required: true, confirm: 'Suspend' }} />}
        {s.status === 'suspended' && <Act label="Reinstate" variant="primary" run={act('reinstate')} onDone={done} done="Reinstated."
          ask={{ title: `Reinstate ${s.storeName}?`, field: 'reason', fieldLabel: 'Note to the seller', confirm: 'Reinstate' }} />}
      </div>
      {s.decisionNote && <Notice>{s.decisionNote}</Notice>}
      {s.missing?.length > 0 && s.status !== 'approved' && <Notice tone="alert">Still missing: {s.missing.join(' ')}</Notice>}
      <Block title="Application">
        <Facts items={[
          ['Owner', `${s.name} · ${s.email}${s.emailVerified ? '' : ' (email not verified)'}`], ['Phone', s.phone],
          ['Business', s.businessType === 'registered' ? `${s.businessName} (registered)` : 'Individual or sole trader'],
          ['Registration number', s.registrationNumber], ['Tax number', s.taxNumber], ['City', s.city], ['Address', s.address],
          ['Sent', when(s.submittedAt)], ['Approved', s.approvedAt ? when(s.approvedAt) : ''], ['Reviewed by', s.reviewedBy],
          ['About the store', s.description],
        ]} />
      </Block>
      <Block title="Documents" aside={<span className="text-xs text-soft">Opening a document is recorded</span>}>
        {s.documents?.length ? <ul className="divide-y divide-line border-y border-line text-sm">
          {s.documents.map((d: Row) => (
            <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <span>{d.kindLabel}<span className="block text-xs text-soft">{d.originalName} · {Math.round(d.size / 1024)} KB · {when(d.uploadedAt, false)}</span></span>
              <a className="underline" href={`/api/v1/manage/sellers/${id}/documents/${d.id}/`} target="_blank" rel="noreferrer">Open</a>
            </li>))}
        </ul> : <p className="text-soft">No documents.</p>}
      </Block>
      {sum && <>
        <Block title="Performance">
          <Figures cols={3} items={[
            { label: 'Products live', value: num(sum.products.active), note: `${num(sum.products.pending)} waiting · ${num(sum.products.draft)} drafts` },
            { label: 'Online orders', value: num(sum.online.orders), note: `${num(sum.online.awaitingAction)} to act on · ${num(sum.online.completed)} delivered` },
            { label: 'Supplier earnings', value: usd(sum.online.supplierEarnings), note: 'At supplier prices' },
            { label: 'Awaiting settlement', value: usd(Number(sum.money.pending) + Math.max(0, Number(sum.money.available))) },
            { label: 'Paid out', value: usd(sum.money.paid) },
            { label: 'Rating', value: sum.rating.average ? `${Number(sum.rating.average).toFixed(1)} / 5` : '–', note: `${num(sum.rating.count)} reviews` },
            { label: 'Late dispatches (90 days)', value: num(sum.performance?.late ?? 0), tone: sum.performance?.alert ? 'alert' : undefined },
            { label: 'Not fulfilled (90 days)', value: num(sum.performance?.notFulfilled ?? 0), tone: sum.performance?.alert ? 'alert' : undefined },
            { label: 'Complaints', value: num(sum.complaints.total), note: `${num(sum.complaints.open)} open` },
            { label: 'Till sales', value: num(sum.inStore.sales), note: `${usd(sum.inStore.turnover)} collected by the seller` },
          ]} />
        </Block>
        <Block title="Latest orders">
          <Table rowKey="number" rows={sum.recentOrders} empty="No paid orders yet." columns={[
            { key: 'number', label: 'Shipment' }, { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} label={r.statusLabel} /> },
            { key: 'paidAt', label: 'Paid', render: (r) => when(r.paidAt) }, { key: 'sellerPayable', label: 'Owed to seller', align: 'right', render: (r) => usd(r.sellerPayable) }]} />
        </Block>
        <Block title="Complaints and support">
          <Table rowKey="number" rows={sum.recentTickets} empty="No tickets." columns={[
            { key: 'number', label: 'Ticket' }, { key: 'subject', label: 'Subject' }, { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> },
            { key: 'createdAt', label: 'Opened', render: (r) => when(r.createdAt, false) }]} />
        </Block>
      </>}
      {s.events?.length > 0 && <Block title="History">
        <ul className="space-y-2 text-sm">{s.events.map((e: Row, i: number) => <li key={i}><span className="text-soft">{when(e.at)}</span> · {e.label ?? e.kind}{e.by && ` by ${e.by}`}{e.note && `: ${e.note}`}</li>)}</ul>
      </Block>}
    </>
  );
}
