import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { useAuth } from '@/context/AuthContext';
import { Button } from '@/components/common/Button';
import {
  Act, Block, Chips, errorText, Facts, Head, Notice, num, Pager, Panel, Search, SpecForm, Table, Tag, usd, useData, useList, when, type Row,
} from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

/** Customer management (Part 11): find a customer, see their orders and tickets, restrict or restore the account. */
export default function CustomersPage() {
  const list = useList('manage/customers/', { q: '', status: '' });
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="space-y-6">
      <Head title="Customer management" text="Search by name, email, phone or an order number. Restricting an account signs the customer out and stops new orders; it never deletes anything." />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[{ value: '', label: 'All' }, { value: 'active', label: 'Active' }, { value: 'restricted', label: 'Restricted' }]} />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Name, email, phone or order" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.id)} empty="No customers found." columns={[
        { key: 'name', label: 'Customer', render: (r) => <>{r.name || r.email}<span className="block text-xs text-soft">{r.email}</span></> },
        { key: 'phone', label: 'Phone' }, { key: 'orders', label: 'Orders', align: 'right', render: (r) => num(r.orders) },
        { key: 'spent', label: 'Paid orders', align: 'right', render: (r) => usd(r.spent) }, { key: 'lastOrderAt', label: 'Last order', render: (r) => when(r.lastOrderAt, false) },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'dateJoined', label: 'Joined', render: (r) => when(r.dateJoined, false) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={open !== null} onClose={() => setOpen(null)} title="Customer">{open !== null && <CustomerDetail id={open} onChange={list.reload} />}</Panel>
    </div>
  );
}

function CustomerDetail({ id, onChange }: { id: number; onChange: () => void }) {
  const can = useCan();
  const { data: d, reload } = useData<Row>(`manage/customers/${id}/`);
  if (!d) return <div className="skeleton h-64" />;
  const c = d.customer;
  const done = () => { void reload(); onChange(); };
  return (
    <>
      <div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{c.name || c.email}</h2><Tag status={c.status} /></div>
      {can(CAP.restrict) && <div className="flex flex-wrap gap-2">
        {c.status === 'active' ? <Act label="Restrict account" run={(i) => api.post(`manage/customers/${id}/restrict/`, i)} onDone={done} done="Restricted. The customer has been signed out and told."
          ask={{ title: `Restrict ${c.email}?`, text: 'They can’t sign in or order until restored. Orders already placed carry on.', field: 'reason', required: true, confirm: 'Restrict' }} />
          : <Act label="Restore account" variant="primary" run={() => api.post(`manage/customers/${id}/restore/`)} onDone={done} done="Restored. The customer has been told." />}
      </div>}
      {c.suspensionReason && <Notice tone="alert">Restricted {when(c.suspendedAt)}: {c.suspensionReason}</Notice>}
      <Facts items={[['Email', `${c.email}${c.emailVerifiedAt ? '' : ' (not verified)'}`], ['Phone', c.phone], ['Joined', when(c.dateJoined)], ['Last sign-in', when(c.lastLogin)],
        ['Orders', num(c.orders)], ['Paid orders total', usd(c.spent)], ['Reviews written', num(d.reviews)],
        ['Addresses', d.addresses.map((a: Row) => `${a.label}: ${[a.suburb, a.city].filter(Boolean).join(', ')}${a.isDefault ? ' (default)' : ''}`).join(' · ')]]} />
      <Block title="Orders">
        <Table rowKey="number" rows={d.recentOrders} empty="No orders." columns={[
          { key: 'number', label: 'Order', render: (o) => can(CAP.ordersView) ? <Link className="underline" to={`/admin/orders?q=${o.number}&open=${o.number}`}>{o.number}</Link> : o.number },
          { key: 'status', label: 'Status', render: (o) => <Tag status={o.status} label={o.statusLabel} /> }, { key: 'total', label: 'Total', align: 'right', render: (o) => usd(o.total) },
          { key: 'createdAt', label: 'Placed', render: (o) => when(o.createdAt) }]} />
      </Block>
      <Block title="Support tickets">
        <Table rowKey="number" rows={d.tickets} empty="No tickets." columns={[
          { key: 'number', label: 'Ticket' }, { key: 'subject', label: 'Subject' }, { key: 'status', label: 'Status', render: (t) => <Tag status={t.status} /> },
          { key: 'createdAt', label: 'Opened', render: (t) => when(t.createdAt, false) }]} />
      </Block>
      <Block title="Account security">
        <Table rows={d.security.map((s: Row, i: number) => ({ ...s, id: i }))} empty="Nothing recorded." columns={[
          { key: 'at', label: 'When', render: (s) => when(s.at) }, { key: 'summary', label: 'What happened' }, { key: 'by', label: 'By' }, { key: 'ip', label: 'IP' }]} />
      </Block>
    </>
  );
}

// ------------------------------------------------------------------ staff (Part 12)

export function StaffPage() {
  const list = useList('manage/staff/', { q: '', status: '' });
  const { data: roles } = useData<Row>('manage/roles/');
  const [open, setOpen] = useState<number | null>(null);
  const [inviting, setInviting] = useState(false);
  const [matrix, setMatrix] = useState(false);
  const { toast } = useToast();
  return (
    <div className="space-y-6">
      <Head title="Staff management" text="Staff accounts get their permissions from roles. Invitations send a link to set a password; nobody else ever sees it.">
        <Button variant="outline" className="min-h-10 px-5" onClick={() => setMatrix(true)}>What each role can do</Button>
        <Button className="min-h-10 px-5" onClick={() => setInviting(true)}>Invite staff</Button>
      </Head>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Chips value={String(list.query.status)} onChange={(v) => list.set({ status: v })} options={[{ value: '', label: 'All' }, { value: 'active', label: 'Active' }, { value: 'invited', label: 'Invited' }, { value: 'suspended', label: 'Suspended' }]} />
        <Search value={String(list.query.q)} onChange={(v) => list.set({ q: v })} placeholder="Name or email" />
      </div>
      {list.error && <Notice tone="alert">{list.error}</Notice>}
      <Table loading={list.loading} rows={list.data?.results} onOpen={(r) => setOpen(r.id)} empty="No staff found." columns={[
        { key: 'name', label: 'Name', render: (r) => <>{r.name || r.email}<span className="block text-xs text-soft">{r.email}</span></> },
        { key: 'roleLabels', label: 'Roles', render: (r) => r.roleLabels.join(', ') || (r.isSuperuser ? 'Super Admin (system)' : '–') },
        { key: 'status', label: 'Status', render: (r) => <Tag status={r.status} /> }, { key: 'lastLogin', label: 'Last sign-in', render: (r) => when(r.lastLogin) }]} />
      {list.data && <Pager page={Number(list.query.page)} count={list.data.count} onPage={list.page} />}
      <Panel open={inviting} onClose={() => setInviting(false)} title="Invite staff">
        {roles && <InviteForm roles={roles.roles} onDone={(r) => { toast(`Invitation sent to ${r.email}.`); setInviting(false); void list.reload(); }} />}
      </Panel>
      <Panel open={matrix} onClose={() => setMatrix(false)} title="What each role can do">{roles && <RoleMatrix roles={roles} />}</Panel>
      <Panel open={open !== null} onClose={() => setOpen(null)} title="Staff member">{open !== null && roles && <StaffDetail id={open} roles={roles.roles} labels={roles.capabilities} onChange={list.reload} />}</Panel>
    </div>
  );
}

function RoleBoxes({ roles, value, onChange }: { roles: Row[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <fieldset className="space-y-2"><legend className="mb-2 text-sm">Roles</legend>
      {roles.map((r) => (
        <label key={r.value} className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 size-4 accent-ink" checked={value.includes(r.value)}
            onChange={(e) => onChange(e.target.checked ? [...value, r.value] : value.filter((x) => x !== r.value))} />
          <span>{r.label}<span className="block text-xs text-soft">{r.capabilities.length} permissions</span></span>
        </label>))}
    </fieldset>
  );
}

function InviteForm({ roles, onDone }: { roles: Row[]; onDone: (r: Row) => void }) {
  const [chosen, setChosen] = useState<string[]>([]);
  return (
    <SpecForm value={{}} submitLabel="Send invitation" fields={[{ name: 'email', label: 'Email' }, { name: 'firstName', label: 'First name' }, { name: 'lastName', label: 'Last name' }]}
      extra={<RoleBoxes roles={roles} value={chosen} onChange={setChosen} />}
      onSubmit={async (v) => onDone(await api.post<Row>('manage/staff/', { ...v, roles: chosen }))} />
  );
}

function RoleMatrix({ roles }: { roles: Row }) {
  return (
    <div className="-mx-5 overflow-x-auto px-5 sm:mx-0 sm:px-0">
      <table className="w-full min-w-[44rem] text-xs">
        <thead><tr className="border-b border-ink"><th className="py-2 pr-3 text-left font-medium">Permission</th>
          {roles.roles.map((r: Row) => <th key={r.value} className="px-1 py-2 text-center font-medium">{r.label}</th>)}</tr></thead>
        <tbody>{roles.capabilities.map((c: Row) => (
          <tr key={c.value} className="border-b border-line"><td className="py-1.5 pr-3">{c.label}</td>
            {roles.roles.map((r: Row) => <td key={r.value} className="text-center">{r.capabilities.includes(c.value) ? '✓' : <span className="text-line">–</span>}</td>)}</tr>))}</tbody>
      </table>
    </div>
  );
}

function StaffDetail({ id, roles, labels, onChange }: { id: number; roles: Row[]; labels: Row[]; onChange: () => void }) {
  const { user } = useAuth();
  const { toast } = useToast();
  const { data: d, reload } = useData<Row>(`manage/staff/${id}/`);
  const [chosen, setChosen] = useState<string[] | null>(null);
  if (!d) return <div className="skeleton h-64" />;
  const m = d.member;
  const self = user?.email === m.email;
  const value = chosen ?? m.staffRoles;
  const done = () => { void reload(); onChange(); };
  const saveRoles = async () => {
    try { await api.post(`manage/staff/${id}/roles/`, { roles: value }); toast('Roles saved.'); setChosen(null); done(); } catch (err) { toast(errorText(err)); }
  };
  return (
    <>
      <div className="flex flex-wrap items-center gap-3"><h2 className="display text-3xl">{m.name || m.email}</h2><Tag status={m.status} /></div>
      {!self && <div className="flex flex-wrap gap-2">
        {m.status !== 'suspended' && <Act label="Suspend" run={(i) => api.post(`manage/staff/${id}/suspend/`, i)} onDone={done} done="Suspended and signed out."
          ask={{ title: `Suspend ${m.email}?`, text: 'They are signed out at once and can’t sign in until reactivated.', field: 'reason', required: true, confirm: 'Suspend' }} />}
        {m.status === 'suspended' && <Act label="Reactivate" variant="primary" run={() => api.post(`manage/staff/${id}/reactivate/`)} onDone={done} done="Reactivated." />}
        {m.status === 'invited' && <Act label="Resend invitation" run={() => api.post(`manage/staff/${id}/resend/`)} onDone={done} done="A new invitation link has been sent." />}
      </div>}
      {self && <Notice>This is your account. Another Super Admin has to change your roles or suspend you.</Notice>}
      {m.suspensionReason && <Notice tone="alert">Suspended {when(m.suspendedAt)}: {m.suspensionReason}</Notice>}
      <Facts items={[['Email', m.email], ['Joined', when(m.dateJoined)], ['Last sign-in', when(m.lastLogin)], ['System superuser', m.isSuperuser ? 'Yes (full access)' : '']]} />
      <Block title="Roles">
        {self ? <p className="text-sm">{m.roleLabels.join(', ')}</p> : <>
          <RoleBoxes roles={roles} value={value} onChange={setChosen} />
          {chosen && <div className="mt-4 flex gap-3"><Button className="min-h-11" onClick={() => void saveRoles()}>Save roles</Button><Button variant="outline" className="min-h-11" onClick={() => setChosen(null)}>Cancel</Button></div>}
        </>}
        <p className="mt-4 text-xs text-soft">Can now: {d.capabilities.length ? d.capabilities.map((c: string) => labels.find((l) => l.value === c)?.label ?? c).join(', ') : 'nothing (not active)'}</p>
      </Block>
      <Block title="Recent activity">
        <Table rows={d.activity.map((a: Row, i: number) => ({ ...a, id: i }))} empty="No recorded activity." columns={[
          { key: 'at', label: 'When', render: (a) => when(a.at) }, { key: 'category', label: 'Type', render: (a) => <Tag status={a.category === 'security' ? 'failed' : 'draft'} label={a.category} /> },
          { key: 'summary', label: 'What' }, { key: 'ip', label: 'IP' }]} />
      </Block>
    </>
  );
}
