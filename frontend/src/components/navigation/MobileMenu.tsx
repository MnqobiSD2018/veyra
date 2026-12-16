import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { navItems, type NavItem } from '@/data/navigation';
import { useUI } from '@/context/UIContext';
import { Drawer } from '@/components/common/Drawer';
import { Logo } from '@/components/common/Logo';
import { Photo } from '@/components/common/Photo';
import { EASE, riseItem, stagger } from '@/utils/motion';
import { cn } from '@/utils/cn';

const secondary = [
  { label: 'My account', to: '/account' }, { label: 'Wishlist', to: '/wishlist' }, { label: 'Track an order', to: '/track' }, { label: 'Help', to: '/info/support' },
];

export function MobileMenu() {
  const { panel, close } = useUI();
  const [sub, setSub] = useState<NavItem | null>(null);
  const dismiss = () => { close(); setSub(null); };
  const items = navItems.flatMap((n) => (n.label === 'Bags' ? [n, { label: 'Watches', to: '/watches' }, { label: 'Jewellery', to: '/jewellery' }] : [n]));

  return (
    <Drawer open={panel === 'menu'} onClose={dismiss} side="left" label="Menu" header={<Logo className="h-4" />}>
      <AnimatePresence mode="wait" initial={false}>
        {sub?.mega ? (
          <motion.div key="sub" initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 40, opacity: 0 }} transition={{ duration: 0.25, ease: EASE }} className="px-5 pb-10">
            <button type="button" onClick={() => setSub(null)} className="-ml-1.5 flex min-h-13 items-center gap-1.5 text-soft"><ChevronLeft size={18} strokeWidth={1.5} />All categories</button>
            <Link to={sub.to} onClick={dismiss} className="display flex min-h-12 items-center text-3xl">{sub.label}</Link>
            {sub.mega.columns.map((c) => (
              <div key={c.heading} className="mt-6">
                <h3 className="text-sm text-soft">{c.heading}</h3>
                <ul>{c.links.map((l) => <li key={l.label}><Link to={l.to} onClick={dismiss} className="flex min-h-11 items-center">{l.label}</Link></li>)}</ul>
              </div>
            ))}
            <div className="mt-8 grid grid-cols-2 gap-3">
              {sub.mega.features.map((f) => (
                <Link key={f.title} to={f.to} onClick={dismiss}>
                  <div className="relative aspect-[4/5] overflow-hidden bg-ivory"><Photo shot={f.image} alt="" sizes="180px" ratio="4:5" maxWidth={480} focus={f.focus} /></div>
                  <span className="mt-2 block text-sm font-medium">{f.title}</span>
                </Link>
              ))}
            </div>
          </motion.div>
        ) : (
          <motion.div key="root" initial={{ x: -40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: -40, opacity: 0 }} transition={{ duration: 0.25, ease: EASE }} className="flex min-h-full flex-col px-5 pb-8">
            <motion.ul variants={stagger} initial="hidden" animate="show" className="py-4">
              {items.map((n) => {
                const row = cn('display flex min-h-13 w-full items-center justify-between text-left text-[1.7rem]', 'accent' in n && n.accent && 'text-sale', 'edit' in n && n.edit && 'italic');
                return (
                  <motion.li key={n.label} variants={riseItem}>
                    {'mega' in n && n.mega
                      ? <button type="button" className={row} onClick={() => setSub(n)}>{n.label}<ChevronRight size={18} strokeWidth={1.4} /></button>
                      : <Link to={n.to} onClick={dismiss} className={row}>{n.label}</Link>}
                  </motion.li>
                );
              })}
            </motion.ul>
            <ul className="mt-auto border-t border-line pt-4">{secondary.map((l) => <li key={l.to}><Link to={l.to} onClick={dismiss} className="flex min-h-11 items-center text-soft">{l.label}</Link></li>)}</ul>
          </motion.div>
        )}
      </AnimatePresence>
    </Drawer>
  );
}
