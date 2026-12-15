import { useState } from 'react';
import { motion } from 'framer-motion';
import { useAuth } from '@/context/AuthContext';
import { useCart } from '@/context/CartContext';
import { useLocalStorage } from '@/hooks/useLocalStorage';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { Drawer } from '@/components/common/Drawer';
import { cn } from '@/utils/cn';
import { PanelHead } from './PanelHead';

const options = [
  { id: 'orders', title: 'Order updates', text: 'Dispatch and delivery messages.' },
  { id: 'arrivals', title: 'New arrivals', text: 'A short note when something good lands.' },
  { id: 'wishlist', title: 'Wishlist price drops', text: 'When a saved piece goes on sale.' },
];

export function Settings() {
  useTitle('Settings');
  const [prefs, setPrefs] = useLocalStorage<Record<string, boolean>>('veyra.prefs', { orders: true, arrivals: false, wishlist: true });
  const [confirm, setConfirm] = useState(false);
  const { logout, setAddresses } = useAuth();
  const { clear } = useCart();

  const erase = () => {
    logout(); setAddresses([]); clear();
    Object.keys(localStorage).filter((k) => k.startsWith('veyra.')).forEach((k) => localStorage.removeItem(k));
    location.assign('/');
  };
  return (
    <>
      <PanelHead title="Settings" text="Choices are saved in this browser. No messages are sent in this prototype." />
      <ul className="max-w-2xl border-t border-line">
        {options.map((o) => {
          const on = !!prefs[o.id];
          return (
            <li key={o.id} className="border-b border-line">
              <button type="button" role="switch" aria-checked={on} onClick={() => setPrefs((p) => ({ ...p, [o.id]: !on }))} className="flex w-full items-center justify-between gap-6 py-5 text-left">
                <span><span className="block font-medium">{o.title}</span><span className="text-sm text-soft">{o.text}</span></span>
                <span className={cn('flex h-7 w-12 shrink-0 items-center rounded-full p-1 transition-colors duration-300', on ? 'justify-end bg-ink' : 'justify-start bg-champagne')}><motion.span layout transition={{ type: 'spring', stiffness: 500, damping: 34 }} className="size-5 rounded-full bg-paper" /></span>
              </button>
            </li>
          );
        })}
      </ul>
      <section className="mt-12 max-w-2xl">
        <h3 className="display text-2xl">Clear this prototype’s data</h3>
        <p className="mt-2 mb-5 text-soft">Removes your simulated account, bag, wishlist, addresses and orders from this browser.</p>
        <Button variant="outline" onClick={() => setConfirm(true)}>Clear data</Button>
      </section>
      <Drawer open={confirm} onClose={() => setConfirm(false)} side="centre" label="Clear data" header={<h2 className="display text-2xl">Clear everything?</h2>}>
        <div className="p-5 sm:p-6"><p className="text-soft">Your bag, wishlist, addresses and orders will be removed from this browser. This can’t be undone.</p><div className="mt-6 grid gap-3 sm:grid-cols-2"><Button variant="outline" onClick={() => setConfirm(false)}>Keep my data</Button><Button onClick={erase}>Clear data</Button></div></div>
      </Drawer>
    </>
  );
}
