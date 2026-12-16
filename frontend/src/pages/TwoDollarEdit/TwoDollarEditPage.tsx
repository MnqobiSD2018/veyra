import { useEffect, useMemo, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Search } from 'lucide-react';
import { TWO_DOLLAR_EDIT } from '@/services/promotions';
import { useTitle } from '@/hooks/useTitle';
import { Breadcrumbs } from '@/components/common/Breadcrumbs';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { Catalogue } from '@/components/product/Catalogue';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

const GROUPS: { label: string; value: string }[] = [
  { label: 'Everything', value: '' }, { label: 'Clothing', value: 'clothing' }, { label: 'Shoes', value: 'shoes' },
  { label: 'Bags', value: 'bags' }, { label: 'Jewellery', value: 'jewellery' }, { label: 'Watches', value: 'watches' },
  { label: 'Accessories', value: 'accessories' },
];

/** A slow ribbon of the tagline. Still for anyone who prefers less motion. */
export function EditRibbon({ className }: { className?: string }) {
  const still = useReducedMotion();
  const words = Array.from({ length: 8 }, () => 'Little prices · Big finds · The $2 Edit ·').join(' ');
  return (
    <div aria-hidden className={cn('overflow-hidden whitespace-nowrap', className)}>
      <motion.p className="caps inline-block w-max text-[11px] tracking-[0.3em] whitespace-nowrap" animate={still ? undefined : { x: ['0%', '-50%'] }}
        transition={{ duration: 40, ease: 'linear', repeat: Infinity }}>{words} {words}</motion.p>
    </div>
  );
}

function Hero() {
  return (
    <header className="relative overflow-hidden bg-ink text-paper">
      <div className="shell grid items-end gap-8 pt-5 pb-10 lg:grid-cols-[1fr_auto] lg:pb-14">
        <div>
          <Breadcrumbs items={[{ label: 'Home', to: '/' }, { label: 'The $2 Edit' }]} tone="text-paper/70" current="text-paper" />
          <motion.h1 className="display mt-10 text-[clamp(2.6rem,7vw,6rem)] leading-[0.95] lg:mt-16" initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.9, ease: EASE }}>The $2 Edit</motion.h1>
          <p className="mt-3 text-lg text-champagne italic sm:text-xl">Little prices. Big finds.</p>
          <p className="mt-5 max-w-md text-sm text-paper/75 sm:text-base">
            Pieces from VEYRA and our sellers at exactly two dollars, while they last. A few of each, so a couple per order.
          </p>
        </div>
        <motion.p aria-hidden className="display text-[clamp(7rem,22vw,17rem)] leading-[0.8] text-champagne select-none"
          initial={{ opacity: 0, scale: 0.92 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 1.2, ease: EASE, delay: 0.15 }}>$2</motion.p>
      </div>
      <EditRibbon className="border-t border-paper/15 py-3 text-champagne/80" />
    </header>
  );
}

export function TwoDollarEditPage() {
  useTitle('The $2 Edit');
  const [group, setGroup] = useState('');
  const [typed, setTyped] = useState('');
  const [q, setQ] = useState('');
  useEffect(() => { const t = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(t); }, [typed]);
  const scope = useMemo(() => ({ collection: TWO_DOLLAR_EDIT, group: group || undefined, q: q || undefined }), [group, q]);

  const empty = (
    <EmptyState as="h2" title={q || group ? 'No $2 finds match' : 'The next $2 finds are on their way'}
      text={q || group ? 'Try another search or category.' : 'Every piece here sells for exactly $2 until it’s gone. Check back soon.'}>
      {q || group ? <Button onClick={() => { setTyped(''); setGroup(''); }}>Show everything</Button> : <Button to="/new">See new arrivals</Button>}
    </EmptyState>
  );

  return (
    <>
      <Hero />
      <div className="shell flex flex-col gap-4 pt-8 pb-2 lg:flex-row lg:items-center lg:justify-between">
        <div role="group" aria-label="Category" className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1">
          {GROUPS.map((g) => (
            <button key={g.value} type="button" aria-pressed={group === g.value} onClick={() => setGroup(g.value)}
              className={cn('min-h-10 shrink-0 border px-4 text-sm transition-colors', group === g.value ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>
              {g.label}
            </button>
          ))}
        </div>
        <label className="relative flex min-h-11 w-full items-center border-b border-ink lg:max-w-xs">
          <Search size={16} strokeWidth={1.6} className="pointer-events-none absolute left-0" />
          <span className="sr-only">Search the $2 Edit</span>
          <input type="search" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Search the $2 Edit"
            className="h-11 w-full bg-transparent pl-7 text-[15px] placeholder:text-muted focus:outline-none" />
        </label>
      </div>
      <Catalogue key={`${group}|${q}`} scope={scope} empty={empty} />
    </>
  );
}
