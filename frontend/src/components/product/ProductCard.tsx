import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, Plus, X } from 'lucide-react';
import type { Product } from '@/types';
import { variantStock } from '@/utils/stock';
import { useAddToBag } from '@/hooks/useAddToBag';
import { Photo } from '@/components/common/Photo';
import { WishlistButton } from '@/components/wishlist/WishlistButton';
import { discount } from '@/utils/format';
import { EASE } from '@/utils/motion';
import { shotKey } from '@/utils/image';
import { cn } from '@/utils/cn';
import { ColourSwatches } from './ColourSwatches';
import { DealStock, Price } from './Price';

interface Props { product: Product; sizes?: string; priority?: boolean }

export function ProductCard({ product: p, sizes = '(min-width:1280px) 23vw, (min-width:768px) 31vw, 47vw', priority }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const addToBag = useAddToBag();
  const [colourName, setColourName] = useState(p.colours[0].name);
  const [hovered, setHovered] = useState(false);
  const [picking, setPicking] = useState(false);
  const [justAdded, setJustAdded] = useState(false);

  const colour = p.colours.find((c) => c.name === colourName) ?? p.colours[0];
  const [front, back] = colour.images;
  const off = discount(p.price, p.originalPrice);
  const soldOut = p.stock === 0;
  const href = `/product/${p.slug}${p.colours.length > 1 ? `?colour=${encodeURIComponent(colourName)}` : ''}`;

  const add = (size: string) => {
    if (!addToBag({ product: p, colour: colourName, size, from: frame.current })) return;
    setPicking(false);
    setJustAdded(true);
    setTimeout(() => setJustAdded(false), 1900);
  };
  const quickAdd = () => (p.sizes.length === 1 ? add(p.sizes[0]) : setPicking(true));

  return (
    <article className="group relative flex h-full flex-col" onPointerEnter={(e) => e.pointerType === 'mouse' && setHovered(true)} onMouseLeave={() => setPicking(false)}>
      <div ref={frame} className="relative aspect-[3/4] overflow-hidden bg-ivory">
        <Link to={href} tabIndex={-1} aria-hidden className="absolute inset-0">
          <Photo key={shotKey(front)} shot={front} alt={p.name} ratio="3:4" sizes={sizes} maxWidth={1080} priority={priority} className={cn('mix-blend-multiply group-hover:scale-[1.035]', soldOut && 'opacity-60')} />
          {/* The second photograph loads only once a mouse shows interest. */}
          {hovered && back && (
            <span className="absolute inset-0 bg-ivory opacity-0 transition-opacity duration-600 ease-veyra group-hover:opacity-100">
              <Photo key={shotKey(back)} shot={back} alt="" ratio="3:4" sizes={sizes} maxWidth={1080} priority className="mix-blend-multiply group-hover:scale-[1.035]" />
            </span>
          )}
        </Link>

        <div className="pointer-events-none absolute top-2.5 left-2.5 flex flex-col items-start gap-1.5 text-xs font-medium sm:top-3 sm:left-3">
          {p.offer?.kind === 'deal'
            ? <span className="bg-ink px-2 py-1 leading-none tracking-wide text-champagne">The $2 Edit</span>
            : off > 0 && <span className="bg-sale px-2 py-1 leading-none text-paper">{p.offer?.kind === 'flash' ? 'Flash · ' : ''}{off}% off</span>}
          {soldOut ? <span className="bg-paper px-2 py-1 leading-none">Sold out</span> : p.isNew && <span className="bg-paper px-2 py-1 leading-none">New</span>}
        </div>
        <WishlistButton product={p} onPhoto size={17} className="absolute top-0 right-0 sm:top-1 sm:right-1" />

        {!soldOut && (
          <>
            {/* Pointer devices: a bar rises on hover or keyboard focus. */}
            <div className="absolute inset-x-3 bottom-3 hidden translate-y-3 opacity-0 transition-[opacity,transform] duration-400 ease-veyra group-focus-within:translate-y-0 group-focus-within:opacity-100 group-hover:translate-y-0 group-hover:opacity-100 pointer:md:block">
              <button type="button" onClick={quickAdd} aria-label={`Quick add ${p.name}`} className="caps flex min-h-11 w-full items-center justify-center gap-2 bg-paper/95 transition-colors duration-300 hover:bg-ink hover:text-paper">
                {justAdded ? <><Check size={15} strokeWidth={1.8} />Added</> : 'Quick add'}
              </button>
            </div>
            {/* Touch devices: always visible, within thumb reach. */}
            <button type="button" onClick={quickAdd} aria-label={`Quick add ${p.name}`} className="absolute right-0 bottom-0 grid size-11 place-items-center bg-paper pointer:md:hidden">
              {justAdded ? <Check size={18} strokeWidth={1.6} /> : <Plus size={18} strokeWidth={1.5} />}
            </button>
          </>
        )}

        <AnimatePresence>
          {picking && (
            <motion.div className="absolute inset-x-0 bottom-0 bg-paper p-2.5 sm:p-3" initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }} transition={{ duration: 0.4, ease: EASE }}>
              <div className="flex items-center justify-between pl-1 text-sm">
                <span>Select a size</span>
                <button type="button" aria-label="Close sizes" onClick={() => setPicking(false)} className="-mr-1.5 grid size-9 place-items-center"><X size={16} strokeWidth={1.5} /></button>
              </div>
              <div className="grid grid-cols-3 gap-1">
                {p.sizes.map((s) => {
                  const out = variantStock(p, colourName, s) <= 0;
                  return <button key={s} type="button" disabled={out} onClick={() => add(s)} aria-label={`Size ${s}${out ? ', sold out' : ''}`} className="min-h-10 border border-line text-[13px] whitespace-nowrap transition-colors hover:border-ink hover:bg-ink hover:text-paper disabled:border-transparent disabled:bg-transparent disabled:text-muted/70 disabled:line-through">{s}</button>;
                })}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <div className="flex flex-1 flex-col pt-3">
        <p className="truncate text-[13px] text-soft">{p.brand}</p>
        <h3 className="leading-snug font-medium"><Link to={href} className="transition-opacity hover:opacity-65">{p.name}</Link></h3>
        <Price product={p} className="mt-0.5" />
        <DealStock product={p} />
        <div className="mt-1.5"><ColourSwatches colours={p.colours} selected={colourName} onSelect={setColourName} /></div>
      </div>
    </article>
  );
}
