import { useState, type FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import type { Address } from '@/types';
import { cities } from '@/data/checkout';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Drawer } from '@/components/common/Drawer';
import { Field, Select } from '@/components/common/Field';
import { EASE } from '@/utils/motion';
import { focusFirstError } from '@/utils/scroll';
import { isZimPhone } from '@/utils/validation';
import { PanelHead } from './PanelHead';

const link = 'link-drawn min-h-9 text-sm';

export function Addresses() {
  useTitle('Addresses');
  const { user, addresses, setAddresses } = useAuth();
  const { toast } = useToast();
  const [editing, setEditing] = useState<Address | null>(null);
  const blank = (): Address => ({ id: `address-${Date.now().toString(36)}`, label: 'Home', fullName: `${user!.firstName} ${user!.lastName}`.trim(), phone: user!.phone, line1: '', suburb: '', city: '', isDefault: addresses.length === 0 });

  const save = (a: Address) => {
    setAddresses(addresses.some((x) => x.id === a.id) ? addresses.map((x) => (x.id === a.id ? a : x)) : [...addresses, a]);
    setEditing(null);
    toast('Address saved.');
  };
  const remove = (a: Address) => {
    const before = addresses;
    const rest = addresses.filter((x) => x.id !== a.id);
    setAddresses(a.isDefault && rest.length ? rest.map((x, i) => ({ ...x, isDefault: i === 0 })) : rest);
    toast('Address removed.', { label: 'Undo', onClick: () => setAddresses(before) });
  };
  return (
    <>
      <PanelHead title="Addresses" text="Your default address is filled in for you at checkout." />
      <ul className="grid gap-4 md:grid-cols-2">
        <AnimatePresence initial={false}>
          {addresses.map((a) => (
            <motion.li key={a.id} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE }} className="flex flex-col border border-line p-5 sm:p-6">
              <p className="flex items-center justify-between font-medium">{a.label}{a.isDefault && <span className="bg-beige px-2 py-0.5 text-xs">Default</span>}</p>
              <address className="mt-2 mb-5 not-italic text-soft">{a.fullName}<br />{a.line1}<br />{a.suburb}, {a.city}<br />{a.phone}</address>
              <div className="mt-auto flex gap-5">
                <button type="button" className={link} onClick={() => setEditing(a)}>Edit</button>
                <button type="button" className={link} onClick={() => remove(a)}>Remove</button>
                {!a.isDefault && <button type="button" className={link} onClick={() => setAddresses(addresses.map((x) => ({ ...x, isDefault: x.id === a.id })))}>Make default</button>}
              </div>
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
      <Button className={addresses.length ? 'mt-6' : ''} variant={addresses.length ? 'outline' : 'primary'} onClick={() => setEditing(blank())}>Add an address</Button>
      <Drawer open={!!editing} onClose={() => setEditing(null)} label="Address" header={<h2 className="display text-2xl">{editing?.line1 ? 'Edit address' : 'New address'}</h2>}>
        {editing && <AddressForm key={editing.id} initial={editing} onSave={save} />}
      </Drawer>
    </>
  );
}

function AddressForm({ initial, onSave }: { initial: Address; onSave: (a: Address) => void }) {
  const [f, setF] = useState(initial);
  const [tried, setTried] = useState(false);
  const check = () => ({
    label: f.label.trim() ? undefined : 'Give this address a name, such as Home.',
    fullName: f.fullName.trim() ? undefined : 'Enter the recipient’s name.',
    phone: isZimPhone(f.phone) ? undefined : 'Enter a Zimbabwean mobile number, such as 077 123 4567.',
    line1: f.line1.trim() ? undefined : 'Enter the street address.',
    suburb: f.suburb.trim() ? undefined : 'Enter the suburb or area.',
    city: f.city ? undefined : 'Choose a city or town.',
  });
  const errors: Partial<ReturnType<typeof check>> = tried ? check() : {};
  const bind = (k: 'label' | 'fullName' | 'phone' | 'line1' | 'suburb' | 'city') => ({ value: f[k], error: errors[k], onChange: (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value })) });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (Object.values(check()).some(Boolean)) return focusFirstError(e.currentTarget);
    onSave(f);
  };
  return (
    <form onSubmit={submit} noValidate className="space-y-4 p-5 sm:p-6">
      <Field label="Address name" {...bind('label')} />
      <Field label="Full name" autoComplete="name" {...bind('fullName')} />
      <Field label="Phone number" type="tel" autoComplete="tel" placeholder="077 123 4567" {...bind('phone')} />
      <Field label="Street address" autoComplete="address-line1" {...bind('line1')} />
      <Field label="Suburb or area" {...bind('suburb')} />
      <Select label="City or town" {...bind('city')}><option value="" disabled>Choose a city or town</option>{cities.map((c) => <option key={c}>{c}</option>)}</Select>
      <Button type="submit" className="w-full">Save address</Button>
    </form>
  );
}
