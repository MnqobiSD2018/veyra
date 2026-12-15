import { useState, type FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import type { Address, AddressDraft } from '@/types';
import { cities } from '@/data/checkout';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Drawer } from '@/components/common/Drawer';
import { Field, Select } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { apiErrors } from '@/utils/forms';
import { EASE } from '@/utils/motion';
import { focusFirstError } from '@/utils/scroll';
import { isZimPhone } from '@/utils/validation';
import { PanelHead } from './PanelHead';

const link = 'link-drawn min-h-9 text-sm';

export function Addresses() {
  useTitle('Addresses');
  const { user, addresses, saveAddress, removeAddress, makeDefaultAddress } = useAuth();
  const { toast } = useToast();
  const [editing, setEditing] = useState<AddressDraft | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [formKey, setFormKey] = useState(0); // a fresh form every time the drawer opens
  const open = (draft: AddressDraft) => { setFormKey((k) => k + 1); setEditing(draft); };
  const blank = (): AddressDraft => ({ label: 'Home', fullName: `${user!.firstName} ${user!.lastName}`.trim(), phone: user!.phone, line1: '', suburb: '', city: '', isDefault: addresses.length === 0 });

  const save = async (a: AddressDraft) => {
    await saveAddress(a); // errors are shown inside the form
    setEditing(null);
    toast('Address saved.');
  };
  const run = async (id: number, job: () => Promise<unknown>, done?: string) => {
    setBusyId(id);
    try { await job(); if (done) toast(done); } catch (e) { toast((e as Error).message); } finally { setBusyId(null); }
  };
  const remove = (a: Address) => run(a.id, async () => {
    await removeAddress(a.id);
    const { id: _gone, ...copy } = a;
    toast('Address removed.', { label: 'Undo', onClick: () => { saveAddress(copy).catch((e: Error) => toast(e.message)); } });
  });
  return (
    <>
      <PanelHead title="Addresses" text="Your default address is filled in for you at checkout." />
      <ul className="grid gap-4 md:grid-cols-2">
        <AnimatePresence initial={false}>
          {addresses.map((a) => (
            <motion.li key={a.id} layout aria-busy={busyId === a.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE }} className="flex flex-col border border-line p-5 sm:p-6">
              <p className="flex items-center justify-between font-medium">{a.label}{a.isDefault && <span className="bg-beige px-2 py-0.5 text-xs">Default</span>}</p>
              <address className="mt-2 mb-5 not-italic text-soft">{a.fullName}<br />{a.line1}<br />{a.suburb}, {a.city}<br />{a.phone}</address>
              <div className="mt-auto flex gap-5">
                <button type="button" className={link} onClick={() => open(a)}>Edit</button>
                <button type="button" className={link} disabled={busyId === a.id} onClick={() => remove(a)}>Remove</button>
                {!a.isDefault && <button type="button" className={link} disabled={busyId === a.id} onClick={() => run(a.id, () => makeDefaultAddress(a.id), 'Default address updated.')}>Make default</button>}
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
      <Button className={addresses.length ? 'mt-6' : ''} variant={addresses.length ? 'outline' : 'primary'} onClick={() => open(blank())}>Add an address</Button>
      <Drawer open={!!editing} onClose={() => setEditing(null)} label="Address" header={<h2 className="display text-2xl">{editing?.id ? 'Edit address' : 'New address'}</h2>}>
        {editing && <AddressForm key={formKey} initial={editing} onSave={save} />}
      </Drawer>
    </>
  );
}

const FIELDS = ['label', 'fullName', 'phone', 'line1', 'suburb', 'city'] as const;

function AddressForm({ initial, onSave }: { initial: AddressDraft; onSave: (a: AddressDraft) => Promise<void> }) {
  const [f, setF] = useState(initial);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState<ReturnType<typeof apiErrors<(typeof FIELDS)[number]>>>({ fields: {} });
  const check = () => ({
    label: f.label.trim() ? undefined : 'Give this address a name, such as Home.',
    fullName: f.fullName.trim() ? undefined : 'Enter the recipient’s name.',
    phone: isZimPhone(f.phone) ? undefined : 'Enter a Zimbabwean mobile number, such as 077 123 4567.',
    line1: f.line1.trim() ? undefined : 'Enter the street address.',
    suburb: f.suburb.trim() ? undefined : 'Enter the suburb or area.',
    city: f.city ? undefined : 'Choose a city or town.',
  });
  const errors: Partial<ReturnType<typeof check>> = tried ? check() : {};
  const bind = (k: (typeof FIELDS)[number]) => ({ value: f[k], error: errors[k] ?? server.fields[k], onChange: (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value })) });
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    setTried(true);
    setServer({ fields: {} });
    if (Object.values(check()).some(Boolean)) return focusFirstError(form);
    setBusy(true);
    try {
      await onSave(f);
    } catch (err) {
      setServer(apiErrors(err, FIELDS));
      setBusy(false);
      focusFirstError(form);
    }
  };
  return (
    <form onSubmit={submit} noValidate className="space-y-4 p-5 sm:p-6">
      {server.form && <FormAlert>{server.form}</FormAlert>}
      <Field label="Address name" {...bind('label')} />
      <Field label="Full name" autoComplete="name" {...bind('fullName')} />
      <Field label="Phone number" type="tel" autoComplete="tel" placeholder="077 123 4567" {...bind('phone')} />
      <Field label="Street address" autoComplete="address-line1" {...bind('line1')} />
      <Field label="Suburb or area" {...bind('suburb')} />
      <Select label="City or town" {...bind('city')}><option value="" disabled>Choose a city or town</option>{cities.map((c) => <option key={c}>{c}</option>)}</Select>
      <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Saving' : 'Save address'}</Button>
    </form>
  );
}
