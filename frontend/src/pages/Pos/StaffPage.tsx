import { useState, type FormEvent } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { ApiError } from '@/services/api';
import { storeApi, type StoreMember } from '@/services/pos';
import { Button } from '@/components/common/Button';
import { Field, Select } from '@/components/common/Field';
import { formatDate } from '@/utils/format';

const ROLES: { value: StoreMember['role']; label: string; detail: string }[] = [
  { value: 'cashier', label: 'Cashier', detail: 'Sells at the till and sees their own receipts.' },
  { value: 'inventory_assistant', label: 'Inventory assistant', detail: 'Sees stock and records deliveries.' },
  { value: 'manager', label: 'Store manager', detail: 'Sells, reverses sales, sees takings and stock, and manages cashiers.' },
];

export default function StaffPage() {
  useTitle('Store staff');
  const { user } = useAuth();
  const { toast } = useToast();
  const owner = user?.store?.role === 'owner';
  const roles = owner ? ROLES : ROLES.filter((r) => r.value !== 'manager');
  const { data, retry } = useApi(storeApi.staff, []);
  const [form, setForm] = useState({ email: '', firstName: '', lastName: '', role: 'cashier' as StoreMember['role'] });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErrors({});
    try {
      const m = await storeApi.invite(form);
      toast(`${m.firstName} has been emailed a link to set their password.`);
      setForm({ email: '', firstName: '', lastName: '', role: form.role });
      retry();
    } catch (err) {
      if (err instanceof ApiError) { setErrors(Object.fromEntries(Object.entries(err.fields).map(([k, v]) => [k, v[0]]))); if (!Object.keys(err.fields).length) toast(err.message); }
      else toast('We couldn’t add them. Please try again.');
    } finally { setBusy(false); }
  };
  const update = async (m: StoreMember, body: { role?: StoreMember['role']; isActive?: boolean }) => {
    try { await storeApi.update(m.id, body); retry(); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'We couldn’t save that.'); }
  };

  return (
    <div className="mx-auto grid w-full max-w-6xl gap-12 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_22rem]">
      <section>
        <h1 className="display text-4xl">Store staff</h1>
        <p className="mt-1 text-soft">People who work in your shop. Each signs in with their own email and only sees what their role allows. Every sale shows who recorded it.</p>
        {!data ? <div className="skeleton mt-8 h-48" /> : !data.length ? <p className="mt-8 text-soft">No one added yet.</p> : (
          <ul className="mt-8 divide-y divide-line border-y border-line">
            {data.map((m) => {
              const mine = roles.some((r) => r.value === m.role);
              return (
                <li key={m.id} className="flex flex-wrap items-center gap-4 py-4">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{m.firstName} {m.lastName}{!m.isActive && <span className="ml-2 text-sm font-normal text-soft">(switched off)</span>}</p>
                    <p className="text-sm text-soft">{m.email} · {m.hasPassword ? (m.lastLogin ? `last signed in ${formatDate(m.lastLogin)}` : 'not signed in yet') : 'hasn’t set a password yet'}</p>
                  </div>
                  {mine ? (
                    <>
                      <select aria-label={`Role for ${m.firstName}`} value={m.role} onChange={(e) => void update(m, { role: e.target.value as StoreMember['role'] })} className="h-10 border border-line bg-paper px-3 text-sm">
                        {roles.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                      </select>
                      <button type="button" onClick={() => { if (!m.isActive || window.confirm(`Switch off ${m.firstName}’s access? They’re signed out at once.`)) void update(m, { isActive: !m.isActive }); }} className="link-drawn text-sm">{m.isActive ? 'Switch off' : 'Switch on'}</button>
                    </>
                  ) : <span className="text-sm text-soft">{m.roleLabel}</span>}
                </li>
              );
            })}
          </ul>
        )}
      </section>
      <form onSubmit={invite} className="space-y-4 self-start bg-ivory p-6" noValidate>
        <h2 className="display text-2xl">Add someone</h2>
        <p className="text-sm text-soft">We email them a link to choose their own password. Use an email that isn’t already on VEYRA.</p>
        <Field label="Email" type="email" value={form.email} error={errors.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="First name" value={form.firstName} error={errors.firstName} onChange={(e) => setForm({ ...form, firstName: e.target.value })} />
          <Field label="Last name" optional value={form.lastName} onChange={(e) => setForm({ ...form, lastName: e.target.value })} />
        </div>
        <Select label="Role" value={form.role} hint={roles.find((r) => r.value === form.role)?.detail} onChange={(e) => setForm({ ...form, role: e.target.value as StoreMember['role'] })}>
          {roles.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </Select>
        <Button type="submit" disabled={busy} className="w-full">{busy ? 'Adding' : 'Add and send invitation'}</Button>
      </form>
    </div>
  );
}
