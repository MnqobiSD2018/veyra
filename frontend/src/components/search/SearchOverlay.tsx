import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Link, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Search, X } from 'lucide-react';
import { popularSearches } from '@/data/navigation';
import type { Product } from '@/types';
import { fetchBestSellers, suggest } from '@/services/catalogue';
import { useUI } from '@/context/UIContext';
import { useDialog } from '@/hooks/useDialog';
import { useLocalStorage } from '@/hooks/useLocalStorage';
import { Photo } from '@/components/common/Photo';
import { EASE, riseItem, stagger } from '@/utils/motion';
import { money, plural } from '@/utils/format';

export function SearchOverlay() {
  const { panel, close } = useUI();
  return createPortal(<AnimatePresence>{panel === 'search' && <Overlay key="search" onClose={close} />}</AnimatePresence>, document.body);
}

function Overlay({ onClose }: { onClose: () => void }) {
  const ref = useDialog<HTMLDivElement>(onClose);
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [recent, setRecent] = useLocalStorage<string[]>('veyra.searches', []);
  const [popular, setPopular] = useState<Product[]>([]);
  const [found, setFound] = useState<{ q: string; terms: string[]; products: Product[]; count: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const deferred = query.trim();

  useEffect(() => { fetchBestSellers(4).then(setPopular, () => setPopular([])); }, []);
  useEffect(() => {
    if (!deferred) { setFound(null); return; }
    // Wait for a pause in typing, and drop answers to words already replaced.
    const controller = new AbortController();
    const t = setTimeout(() => {
      suggest(deferred, { signal: controller.signal })
        .then((r) => { setFound({ q: deferred, ...r }); setFailed(false); })
        .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    }, 180);
    return () => { clearTimeout(t); controller.abort(); };
  }, [deferred]);

  const typed = deferred.length > 0;
  const current = found && typed ? found : null;
  const suggestions = current?.terms ?? [];
  const count = current?.count ?? 0;
  const shown = typed ? current?.products ?? [] : popular;

  const go = (term: string) => {
    const t = term.trim();
    if (!t) return;
    setRecent((cur) => [t, ...cur.filter((x) => x.toLowerCase() !== t.toLowerCase())].slice(0, 5));
    onClose();
    navigate(`/search?q=${encodeURIComponent(t)}`);
  };
  const submit = (e: FormEvent) => { e.preventDefault(); go(query); };

  return (
    <div className="fixed inset-0 z-[70]">
      <motion.div className="absolute inset-0 bg-ink/45" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3 }} />
      <motion.div ref={ref} role="dialog" aria-modal="true" aria-label="Search" tabIndex={-1} className="absolute inset-x-0 top-0 max-h-dvh overflow-y-auto overscroll-contain bg-paper outline-none max-md:min-h-dvh"
        initial={{ y: '-100%' }} animate={{ y: 0 }} exit={{ y: '-100%' }} transition={{ duration: 0.55, ease: EASE }}>
        <div className="shell pt-5 pb-10 md:pt-9 md:pb-14">
          <form onSubmit={submit} role="search" className="flex items-center gap-3 border-b border-ink md:gap-5">
            <Search size={22} strokeWidth={1.3} className="shrink-0" />
            <input data-autofocus type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search products" placeholder="Search VEYRA" autoComplete="off" enterKeyHint="search"
              className="display h-16 min-w-0 flex-1 bg-transparent text-2xl outline-none placeholder:text-muted md:h-20 md:text-4xl" />
            {query && <button type="button" onClick={() => setQuery('')} className="min-h-11 px-2 text-sm text-soft hover:text-ink">Clear</button>}
            <button type="button" onClick={onClose} aria-label="Close search" className="-mr-2.5 grid size-11 shrink-0 place-items-center"><X size={22} strokeWidth={1.4} /></button>
          </form>

          <div className="mt-8 grid gap-10 md:mt-10 md:grid-cols-[15rem_1fr] lg:gap-20">
            <div className="space-y-7 max-md:order-last">
              {typed && suggestions.length > 0 && <TermList title="Suggestions">{suggestions.map((s) => <Term key={s} onClick={() => go(s)}>{s}</Term>)}</TermList>}
              {!typed && recent.length > 0 && (
                <TermList title="Recent searches" action={<button type="button" className="min-h-11 text-sm text-soft underline-offset-4 hover:underline" onClick={() => setRecent([])}>Clear</button>}>
                  {recent.map((s) => <Term key={s} onClick={() => go(s)}>{s}</Term>)}
                </TermList>
              )}
              <TermList title="Popular searches">{popularSearches.map((s) => <Term key={s} onClick={() => go(s)}>{s}</Term>)}</TermList>
            </div>

            <div aria-live="polite">
              <div className="mb-4 flex items-baseline justify-between gap-4">
                <h2 className="text-sm text-soft">{typed ? (failed ? 'Search is unavailable right now' : !current ? 'Searching' : count ? plural(count, 'match', 'matches') : `No matches for “${current.q}”`) : 'Best sellers'}</h2>
                {typed && count > 4 && <button type="button" onClick={() => go(query)} className="link-drawn text-sm font-medium">View all results</button>}
              </div>
              {typed && current && !count
                ? <p className="max-w-md">Try a simpler word, such as “dress” or “boots”, or pick one of the popular searches.</p>
                : (
                  <motion.ul key={shown.map((p) => p.id).join()} variants={stagger} initial="hidden" animate="show" className="grid grid-cols-2 gap-x-3 gap-y-6 lg:grid-cols-4 lg:gap-x-5">
                    {shown.map((p) => (
                      <motion.li key={p.id} variants={riseItem}>
                        <Link to={`/product/${p.slug}`} onClick={() => { if (typed) setRecent((cur) => [query.trim(), ...cur.filter((x) => x !== query.trim())].slice(0, 5)); onClose(); }} className="group block">
                          <div className="relative aspect-[3/4] overflow-hidden bg-ivory"><Photo shot={p.colours[0].images[0]} alt="" ratio="3:4" maxWidth={640} sizes="(min-width:1024px) 18vw, 45vw" className="mix-blend-multiply group-hover:scale-[1.04]" /></div>
                          <p className="mt-2.5 text-sm leading-snug font-medium">{p.name}</p>
                          <p className="text-sm text-soft">{money(p.price)}</p>
                        </Link>
                      </motion.li>
                    ))}
                  </motion.ul>
                )}
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  );
}

function TermList({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <section><div className="flex min-h-9 items-center justify-between"><h2 className="text-sm text-soft">{title}</h2>{action}</div><ul>{children}</ul></section>;
}
function Term({ children, onClick }: { children: string; onClick: () => void }) {
  return <li><button type="button" onClick={onClick} className="flex min-h-11 w-full items-center text-left md:min-h-9"><span className="link-draw">{children}</span></button></li>;
}
