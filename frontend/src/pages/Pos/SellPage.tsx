import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { LoaderCircle, Minus, Plus, Search, ShoppingBag, X } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useDialog } from '@/hooks/useDialog';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { posApi, type Sale, type TillProduct, type TillSetup } from '@/services/pos';
import { Button } from '@/components/common/Button';
import { Field } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { money, plural } from '@/utils/format';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';
import { Receipt, ReceiptActions } from './Receipt';

interface Line { variantId: number; productName: string; colour: string; size: string; photoId: string; unitPrice: number; quantity: number; max: number }

const REFRESH_MS = 20000; // keep the till's stock fresh: the online shop sells from the same shelves
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`.replace(/\./g, ''));

export default function SellPage() {
  useTitle('Till');
  const { data: setup } = useApi(posApi.setup, []);
  if (!setup) return <div className="grid flex-1 place-items-center"><LoaderCircle className="animate-spin" strokeWidth={1.4} /></div>;
  return <Till setup={setup} />;
}

function Till({ setup }: { setup: TillSetup }) {
  const { toast } = useToast();
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [products, setProducts] = useState<TillProduct[] | null>(null);
  const [more, setMore] = useState<number | null>(null);
  const [picking, setPicking] = useState<TillProduct | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [method, setMethod] = useState(setup.paymentMethods[0]?.code ?? '');
  const [tendered, setTendered] = useState('');
  const [reference, setReference] = useState('');
  const [customer, setCustomer] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<Sale | null>(null);
  const [sheet, setSheet] = useState(false);
  const location = setup.locations[0]?.id;

  useEffect(() => { const t = setTimeout(() => setQuery(q.trim()), 250); return () => clearTimeout(t); }, [q]);

  // Load the first page, and reload it on a timer and when the till comes back into view.
  const load = useCallback(async (page = 1) => {
    const res = await posApi.products({ q: query || undefined, category: category || undefined, location, page });
    setProducts((prev) => (page === 1 ? res.results : [...(prev ?? []), ...res.results]));
    setMore(res.next ? page + 1 : null);
    return res.results;
  }, [query, category, location]);
  const refresh = useCallback(() => load(1).catch(() => undefined), [load]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => { if (document.visibilityState === 'visible') void refresh(); }, REFRESH_MS);
    const onFocus = () => void refresh();
    window.addEventListener('focus', onFocus);
    return () => { clearInterval(t); window.removeEventListener('focus', onFocus); };
  }, [refresh]);

  // Fresh stock and prices flow into the sale, so the till never sells on stale figures.
  useEffect(() => {
    if (!products) return;
    const seen = new Map(products.flatMap((p) => p.colours.flatMap((c) => c.variants.map((v) => [v.id, { p, v }] as const))));
    setLines((ls) => ls.map((l) => {
      const hit = seen.get(l.variantId);
      return hit ? { ...l, unitPrice: hit.p.price, max: hit.v.available } : l;
    }));
  }, [products]);

  const add = (p: TillProduct, colourName: string, variantId: number) => {
    const colour = p.colours.find((c) => c.name === colourName)!;
    const v = colour.variants.find((x) => x.id === variantId)!;
    setLines((ls) => {
      const at = ls.find((l) => l.variantId === variantId);
      if ((at?.quantity ?? 0) >= v.available) { toast(v.available ? `Only ${v.available} left.` : 'That size is sold out.'); return ls; }
      return at ? ls.map((l) => (l === at ? { ...l, quantity: l.quantity + 1 } : l))
        : [...ls, { variantId, productName: p.name, colour: colour.name, size: v.size, photoId: colour.photoId, unitPrice: p.price, quantity: 1, max: v.available }];
    });
  };
  const onCard = (p: TillProduct) => {
    const variants = p.colours.flatMap((c) => c.variants.map((v) => ({ c, v })));
    if (variants.length === 1) return variants[0].v.available ? add(p, variants[0].c.name, variants[0].v.id) : toast('Sold out.');
    setPicking(p);
  };
  const setQty = (id: number, n: number) => setLines((ls) => ls.flatMap((l) => (l.variantId !== id ? [l] : n <= 0 ? [] : [{ ...l, quantity: Math.min(n, l.max) }])));

  const total = lines.reduce((n, l) => n + l.unitPrice * l.quantity, 0);
  const units = lines.reduce((n, l) => n + l.quantity, 0);
  const pay = setup.paymentMethods.find((m) => m.code === method);
  const cash = Number(tendered || 0);
  const short = !!pay?.isCash && cash < total;
  // One key per version of the sale: a retry of the same sale is recorded once; a changed sale is a new one.
  const signature = `${lines.map((l) => `${l.variantId}x${l.quantity}@${l.unitPrice}`).join(',')}|${method}`;
  const key = useMemo(newKey, [signature]); // eslint-disable-line react-hooks/exhaustive-deps

  const complete = async (e?: FormEvent) => {
    e?.preventDefault();
    if (busy || !lines.length || !pay) return;
    if (short) return toast(`The cash received must be at least ${money(total)}.`);
    setBusy(true);
    try {
      const sale = await posApi.sell({
        idempotencyKey: key, location, paymentMethod: pay.code, paymentReference: pay.asksReference ? reference.trim() : '',
        amountTendered: pay.isCash ? cash : null, customerName: customer.trim(),
        lines: lines.map((l) => ({ variantId: l.variantId, quantity: l.quantity, unitPrice: l.unitPrice })),
      });
      setDone(sale);
      setLines([]); setTendered(''); setReference(''); setCustomer(''); setSheet(false);
      void refresh();
    } catch (err) {
      toast(err instanceof ApiError ? err.message : 'The sale didn’t go through. Check the connection and try again: it won’t be recorded twice.');
      if (err instanceof ApiError && err.status === 409) void refresh();
    } finally { setBusy(false); }
  };

  const saleRef = useRef<HTMLDivElement>(null);
  const salePanel = (
    <form onSubmit={complete} className="flex h-full min-h-0 flex-col" aria-label="Current sale">
      <div className="flex items-center justify-between border-b border-line px-5 py-4">
        <h2 className="display text-2xl">Current sale</h2>
        {!!lines.length && <button type="button" onClick={() => setLines([])} className="link-drawn text-sm">Clear sale</button>}
      </div>
      <div ref={saleRef} className="min-h-0 flex-1 overflow-y-auto px-5">
        {!lines.length ? <p className="py-10 text-center text-soft">Tap a piece to add it.</p> : (
          <ul className="divide-y divide-line">
            {lines.map((l) => (
              <li key={l.variantId} className="flex gap-3 py-4">
                <div className="relative h-16 w-12 shrink-0 overflow-hidden bg-beige">{l.photoId && <Photo shot={l.photoId} alt="" ratio="3:4" sizes="48px" maxWidth={160} />}</div>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium leading-snug">{l.productName}</p>
                  <p className="text-sm text-soft">{l.colour}{l.size !== 'One size' && `, ${l.size}`} · {money(l.unitPrice)}</p>
                  <div className="mt-2 flex items-center gap-1">
                    <button type="button" aria-label={`One fewer ${l.productName}`} onClick={() => setQty(l.variantId, l.quantity - 1)} className="grid size-9 place-items-center border border-line hover:border-ink"><Minus size={14} /></button>
                    <span className="w-8 text-center tabular-nums" aria-live="polite">{l.quantity}</span>
                    <button type="button" aria-label={`One more ${l.productName}`} disabled={l.quantity >= l.max} onClick={() => setQty(l.variantId, l.quantity + 1)} className="grid size-9 place-items-center border border-line hover:border-ink disabled:opacity-35"><Plus size={14} /></button>
                    {l.quantity > l.max && <span className="ml-2 text-sm text-sale">Only {l.max} left</span>}
                  </div>
                </div>
                <div className="flex flex-col items-end justify-between">
                  <button type="button" aria-label={`Remove ${l.productName}`} onClick={() => setQty(l.variantId, 0)} className="grid size-8 place-items-center text-soft hover:text-ink"><X size={16} /></button>
                  <span className="tabular-nums">{money(l.unitPrice * l.quantity)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="space-y-4 border-t border-line bg-ivory px-5 py-5">
        <div className="flex items-baseline justify-between"><span>Total <span className="text-soft">· {plural(units, 'piece')}</span></span><span className="display text-4xl tabular-nums">{money(total)}</span></div>
        <div role="radiogroup" aria-label="Payment method" className="grid grid-cols-2 gap-2">
          {setup.paymentMethods.map((m) => (
            <button key={m.code} type="button" role="radio" aria-checked={method === m.code} onClick={() => setMethod(m.code)}
              className={cn('min-h-11 border px-3 py-2 text-left text-sm leading-tight transition-colors', method === m.code ? 'border-ink bg-ink text-paper' : 'border-line bg-paper hover:border-ink')}>
              {m.name.replace(/ \(.*\)$/, '')}
            </button>
          ))}
        </div>
        {pay?.isCash && (
          <div>
            <Field label="Cash received" inputMode="decimal" value={tendered} onChange={(e) => setTendered(e.target.value.replace(/[^\d.]/g, ''))} placeholder={total ? total.toFixed(2) : '0.00'} />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {[total, ...[5, 10, 20, 50, 100].map((n) => Math.ceil(total / n) * n)].filter((v, i, a) => v > 0 && a.indexOf(v) === i).slice(0, 4).map((v) => (
                <button key={v} type="button" onClick={() => setTendered(v.toFixed(2))} className="border border-line bg-paper px-3 py-1.5 text-sm tabular-nums hover:border-ink">{v === total ? 'Exact' : money(v)}</button>
              ))}
            </div>
            {!!tendered && !short && <p className="mt-2 text-sm">Change to give: <strong className="tabular-nums">{money(cash - total)}</strong></p>}
          </div>
        )}
        {pay?.asksReference && <Field label="Transaction reference" optional value={reference} onChange={(e) => setReference(e.target.value)} placeholder="From the customer’s confirmation" />}
        <Field label="Customer name" optional value={customer} onChange={(e) => setCustomer(e.target.value)} />
        <Button type="submit" disabled={busy || !lines.length || short} className="min-h-14 w-full">
          {busy ? <><LoaderCircle size={17} className="animate-spin" />Recording sale</> : lines.length ? <>Complete sale, {money(total)}</> : 'Complete sale'}
        </Button>
        <p className="text-xs text-soft">This records a payment you took in your shop. It isn’t sent to VEYRA.</p>
      </div>
    </form>
  );

  return (
    <div className="flex min-h-0 flex-1 lg:h-[calc(100dvh-3.5rem)]">
      <section aria-label="Products" className="min-w-0 flex-1 overflow-y-auto px-4 pt-5 pb-28 sm:px-6 lg:pb-8">
        <div className="relative">
          <Search size={18} strokeWidth={1.5} className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-soft" />
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, style code or SKU" aria-label="Search products"
            className="h-12 w-full border border-line bg-paper pr-4 pl-11 focus:border-ink focus:outline-none focus:ring-1 focus:ring-ink" />
        </div>
        {setup.categories.length > 1 && (
          <div className="mt-3 flex gap-2 overflow-x-auto pb-1" role="group" aria-label="Category">
            {[{ slug: '', name: 'All' }, ...setup.categories].map((c) => (
              <button key={c.slug} type="button" aria-pressed={category === c.slug} onClick={() => setCategory(c.slug)}
                className={cn('caps shrink-0 border px-3 py-2 text-[0.68rem]', category === c.slug ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>{c.name}</button>
            ))}
          </div>
        )}
        {!products ? <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">{Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton aspect-[3/4]" />)}</div>
          : !products.length ? <p className="mt-16 text-center text-soft">{query || category ? 'Nothing matches. Try another search.' : 'Your store has no products with an approved price yet.'}</p> : (
            <ul className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
              {products.map((p) => {
                const photo = p.colours.find((c) => c.photoId)?.photoId;
                return (
                  <li key={p.id}>
                    <button type="button" onClick={() => onCard(p)} disabled={!p.available} className="group block w-full text-left disabled:opacity-45">
                      <span className="relative block aspect-[3/4] overflow-hidden bg-beige">
                        {photo && <Photo shot={photo} alt="" ratio="3:4" sizes="(min-width: 1280px) 15vw, 40vw" maxWidth={480} />}
                        <span className={cn('absolute top-2 left-2 px-2 py-1 text-xs', p.available ? 'bg-paper/90' : 'bg-ink text-paper')}>{p.available ? `${p.available} in stock` : 'Sold out'}</span>
                      </span>
                      <span className="mt-2 block truncate font-medium leading-snug group-hover:opacity-70">{p.name}</span>
                      <span className="flex justify-between text-sm text-soft"><span>{p.styleCode}</span><span className="text-ink tabular-nums">{money(p.price)}</span></span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        {more && <div className="mt-6 text-center"><Button variant="outline" onClick={() => void load(more)}>Show more</Button></div>}
      </section>

      <aside className="hidden w-[25rem] shrink-0 border-l border-line lg:block xl:w-[28rem]">{salePanel}</aside>

      {/* Phones and small tablets: the sale lives in a sheet behind a bar at the bottom. */}
      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-paper p-3 lg:hidden print:hidden">
        <Button onClick={() => setSheet(true)} className="min-h-13 w-full"><ShoppingBag size={17} strokeWidth={1.5} />{lines.length ? <>Sale · {plural(units, 'piece')} · {money(total)}</> : 'Current sale'}</Button>
      </div>
      <AnimatePresence>{sheet && <Sheet onClose={() => setSheet(false)}>{salePanel}</Sheet>}</AnimatePresence>
      <AnimatePresence>{picking && <Picker product={picking} onClose={() => setPicking(null)} onPick={(c, id) => { add(picking, c, id); setPicking(null); }} />}</AnimatePresence>
      <AnimatePresence>{done && <Done sale={done} store={setup.store} onClose={() => setDone(null)} />}</AnimatePresence>
    </div>
  );
}

function Overlay({ onClose, label, children, className }: { onClose: () => void; label: string; children: React.ReactNode; className?: string }) {
  const ref = useDialog<HTMLDivElement>(onClose);
  return (
    <div className="fixed inset-0 z-40 print:static">
      <motion.div className="absolute inset-0 bg-ink/40 print:hidden" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
      <motion.div ref={ref} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1} className={className}
        initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 24 }} transition={{ duration: 0.35, ease: EASE }}>{children}</motion.div>
    </div>
  );
}

function Sheet({ onClose, children }: { onClose: () => void; children: React.ReactNode }) {
  return (
    <Overlay onClose={onClose} label="Current sale" className="absolute inset-x-0 bottom-0 flex max-h-[92dvh] flex-col bg-paper">
      <button type="button" onClick={onClose} aria-label="Close" className="absolute top-3 right-3 z-10 grid size-10 place-items-center"><X size={18} /></button>
      {children}
    </Overlay>
  );
}

function Picker({ product: p, onClose, onPick }: { product: TillProduct; onClose: () => void; onPick: (colour: string, variantId: number) => void }) {
  const [colour, setColour] = useState(p.colours.find((c) => c.variants.some((v) => v.available))?.name ?? p.colours[0].name);
  const c = p.colours.find((x) => x.name === colour)!;
  return (
    <Overlay onClose={onClose} label={`Choose ${p.name}`} className="absolute top-1/2 left-1/2 w-[min(32rem,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 bg-paper p-6">
      <div className="flex gap-4">
        <div className="relative h-28 w-21 shrink-0 overflow-hidden bg-beige">{c.photoId && <Photo shot={c.photoId} alt="" ratio="3:4" sizes="84px" maxWidth={240} />}</div>
        <div className="min-w-0 flex-1"><h2 className="display text-2xl leading-tight">{p.name}</h2><p className="text-soft">{p.styleCode} · {money(p.price)}</p></div>
        <button type="button" onClick={onClose} aria-label="Close" className="grid size-10 shrink-0 place-items-center"><X size={18} /></button>
      </div>
      {p.colours.length > 1 && (
        <fieldset className="mt-5"><legend className="mb-2 text-sm font-medium">Colour: {colour}</legend>
          <div className="flex flex-wrap gap-2">{p.colours.map((x) => (
            <button key={x.name} type="button" onClick={() => setColour(x.name)} aria-pressed={colour === x.name} aria-label={x.name}
              className={cn('size-10 rounded-full border-2 p-0.5', colour === x.name ? 'border-ink' : 'border-transparent')}><span className="block size-full rounded-full border border-line" style={{ background: x.hex }} /></button>
          ))}</div>
        </fieldset>
      )}
      <fieldset className="mt-5"><legend className="mb-2 text-sm font-medium">Size</legend>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">{c.variants.map((v, i) => (
          <button key={v.id} type="button" disabled={!v.available} onClick={() => onPick(c.name, v.id)} data-autofocus={i === 0 || undefined}
            className="min-h-14 border border-line px-2 py-2 hover:border-ink disabled:bg-ivory disabled:text-muted disabled:line-through">
            <span className="block font-medium">{v.size}</span><span className="block text-xs text-soft">{v.available ? `${v.available} left` : 'Sold out'}</span>
          </button>
        ))}</div>
      </fieldset>
    </Overlay>
  );
}

function Done({ sale, store, onClose }: { sale: Sale; store: string; onClose: () => void }) {
  return (
    <Overlay onClose={onClose} label="Sale complete" className="absolute top-1/2 left-1/2 max-h-[92dvh] w-[min(26rem,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 overflow-y-auto bg-ivory p-5 print:static print:translate-none print:overflow-visible print:bg-paper print:p-0">
      <p className="text-center font-medium print:hidden">Sale recorded{sale.changeGiven ? `. Change: ${money(sale.changeGiven)}` : ''}</p>
      <div className="mt-4"><Receipt sale={sale} store={store} /></div>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 print:hidden">
        <ReceiptActions number={sale.number} />
        <Button onClick={onClose} data-autofocus className="min-h-11 px-5">New sale</Button>
      </div>
    </Overlay>
  );
}
