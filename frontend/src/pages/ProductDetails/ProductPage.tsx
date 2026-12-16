import { centreInView } from '@/utils/scroll';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import type { Product, ProductDetail } from '@/types';
import { categoryPages } from '@/data/categories';
import { FREE_DELIVERY_FROM } from '@/data/checkout';
import { fetchProduct, fetchRecommendations } from '@/services/catalogue';
import { useApi } from '@/hooks/useApi';
import { useAddToBag } from '@/hooks/useAddToBag';
import { useRecentlyViewed } from '@/hooks/useRecentlyViewed';
import { useTitle } from '@/hooks/useTitle';
import { AddToBagButton } from '@/components/cart/AddToBagButton';
import { QuantitySelector } from '@/components/cart/QuantitySelector';
import { Accordion } from '@/components/common/Accordion';
import { Breadcrumbs } from '@/components/common/Breadcrumbs';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { ProductGridSkeleton } from '@/components/common/LoadingSkeleton';
import { Photo } from '@/components/common/Photo';
import { SectionHead } from '@/components/common/SectionHead';
import { ColourSwatches } from '@/components/product/ColourSwatches';
import { Price } from '@/components/product/Price';
import { RatingLink, Reviews, useReviews } from '@/components/product/Reviews';
import { endsIn } from '@/services/promotions';
import { money } from '@/utils/format';
import { ProductGallery } from '@/components/product/ProductGallery';
import { ProductGrid } from '@/components/product/ProductGrid';
import { SizeGuide } from '@/components/product/SizeGuide';
import { SizeSelector } from '@/components/product/SizeSelector';
import { WishlistButton } from '@/components/wishlist/WishlistButton';
import { NotFoundPage } from '@/pages/Info/NotFoundPage';
import { discount } from '@/utils/format';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

export default function ProductPage() {
  const { slug = '' } = useParams();
  const { data: product, error, notFound, retry } = useApi(() => fetchProduct(slug), [slug]);
  if (notFound) return <NotFoundPage />;
  if (error) return <EmptyState as="h1" title="We couldn’t load this piece" text={error.message}><Button onClick={retry}>Try again</Button></EmptyState>;
  if (!product || product.slug !== slug) return <ProductSkeleton />;
  return <ProductView key={product.id} product={product} />;
}

function ProductSkeleton() {
  return (
    <div className="shell grid gap-x-12 gap-y-7 pt-12 lg:grid-cols-[minmax(0,1.32fr)_minmax(0,1fr)] xl:gap-x-20" role="status" aria-label="Loading">
      <div className="skeleton aspect-[4/5]" />
      <div><div className="skeleton h-4 w-24" /><div className="skeleton mt-3 h-11 w-3/4" /><div className="skeleton mt-4 h-6 w-20" /><div className="skeleton mt-8 h-24" /><div className="skeleton mt-8 h-12" /></div>
    </div>
  );
}

const homeFor = (p: Product) => (p.group === 'clothing' ? categoryPages[p.department === 'men' ? 'men' : 'women'] : categoryPages[p.group]);

const fitNotes: Record<Product['group'], string> = {
  clothing: 'True to size with room to layer. Our models are 178 cm (women, size S) and 187 cm (men, size M).',
  shoes: 'EU sizing. If you are between sizes, take the larger one.',
  bags: 'One size. Straps adjust where fitted.',
  watches: 'Strap fits wrists from 14 to 20 cm.',
  jewellery: 'Necklaces and earrings are one size. Rings use EU sizing; see the size guide.',
  accessories: 'See the size guide for measurements where sizes are offered.',
};

function ProductView({ product: p }: { product: ProductDetail }) {
  useTitle(p.name);
  const [params, setParams] = useSearchParams();
  const colour = p.colours.find((c) => c.name === params.get('colour')) ?? p.colours[0];
  const oneSize = p.sizes.length === 1;
  const [size, setSize] = useState<string | null>(oneSize ? p.sizes[0] : null);
  const left = (s: string) => p.variants.find((v) => v.colour === colour.name && v.size === s)?.stock ?? 0;
  // A size chosen in one colour may be gone in the next.
  useEffect(() => { if (size && !oneSize && left(size) === 0) setSize(null); }, [colour.name]); // eslint-disable-line react-hooks/exhaustive-deps
  const recs = useApi(() => fetchRecommendations(p.slug), [p.slug]);
  const hasGuide = !oneSize && !!(p.sizeChart || p.measurements);
  const [quantity, setQuantity] = useState(1);
  const [guide, setGuide] = useState(false);
  const [needsSize, setNeedsSize] = useState(false);
  const gallery = useRef<HTMLDivElement>(null);
  const sizes = useRef<HTMLDivElement>(null);
  const mainButton = useRef<HTMLDivElement>(null);
  const stickyThumb = useRef<HTMLDivElement>(null);
  const [sticky, setSticky] = useState(false);
  const addToBag = useAddToBag();
  const recent = useRecentlyViewed(p.id);
  const soldOut = p.stock === 0;
  const off = discount(p.price, p.originalPrice);
  const parent = homeFor(p);
  const reviews = useReviews(p.slug);
  const deal = p.offer?.kind === 'deal' ? p.offer : null;
  // A $2 piece is limited per order; the server enforces it too.
  const most = Math.max(1, Math.min(size ? left(size) : p.stock, 10, deal?.perOrderLimit ?? 10, deal?.unitsLeft ?? 10));

  useEffect(() => {
    const el = mainButton.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setSticky(!e.isIntersecting), { rootMargin: '-64px 0px 0px 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const add = () => {
    if (!size) {
      setNeedsSize(true);
      centreInView(() => sizes.current);
      return false;
    }
    // Fly from the gallery when it is on screen, otherwise from the sticky bar's thumbnail.
    const g = gallery.current?.getBoundingClientRect();
    const from = g && g.bottom > 180 ? gallery.current : stickyThumb.current;
    return addToBag({ product: p, colour: colour.name, size, quantity: Math.min(quantity, most), from });
  };

  return (
    <>
      <div className="shell pt-4 pb-3 lg:pt-6 lg:pb-5"><Breadcrumbs items={[{ label: 'Home', to: '/' }, { label: parent.title, to: `/${parent.slug}` }, { label: p.name }]} /></div>

      <div className="shell grid gap-x-12 gap-y-7 lg:grid-cols-[minmax(0,1.32fr)_minmax(0,1fr)] xl:gap-x-20">
        <div><ProductGallery key={colour.name} images={colour.images} name={`${p.name} in ${colour.name}`} frameRef={gallery} /></div>

        <div className="lg:sticky lg:top-26 lg:self-start lg:pb-10">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-soft">{p.brand}</p>
              <h1 className="display mt-1 text-[clamp(2rem,3.4vw,3.1rem)]">{p.name}</h1>
            </div>
            <WishlistButton product={p} size={22} className="-mr-2.5 shrink-0" />
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Price product={p} className="text-xl" />
            {deal
              ? <Link to="/the-2-edit" className="bg-ink px-2 py-1 text-xs leading-none font-medium tracking-wide text-champagne">The $2 Edit</Link>
              : off > 0 && <span className="bg-sale px-2 py-1 text-xs leading-none font-medium text-paper">{p.offer?.kind === 'flash' ? 'Flash sale · ' : ''}{off}% off</span>}
          </div>
          {p.offer && (
            <p className="mt-2 text-sm text-soft">
              {deal
                ? <>Exactly {money(p.price)} while it lasts{deal.perOrderLimit ? `, up to ${deal.perOrderLimit} per order` : ''}.{deal.unitsLeft !== null && deal.unitsLeft <= 5 && ` Only ${deal.unitsLeft} left at ${money(p.price)}.`} {endsIn(p.offer.endsAt)}.</>
                : <>{p.offer.label} price. {endsIn(p.offer.endsAt)}.</>}
            </p>
          )}
          <div className="mt-2"><RatingLink summary={reviews.data?.summary ?? null} /></div>
          <p className="mt-5 max-w-prose text-soft">{p.description}</p>

          <div className="mt-7">
            <p className="text-sm"><span className="text-soft">Colour:</span> <span className="font-medium">{colour.name}</span></p>
            <div className="mt-1"><ColourSwatches size="lg" colours={p.colours} selected={colour.name} onSelect={(c) => setParams({ colour: c }, { replace: true, preventScrollReset: true })} /></div>
          </div>

          {!oneSize && (
            <div ref={sizes} className="mt-5">
              <div className="mb-1 flex items-center justify-between text-sm">
                <p><span className="text-soft">Size:</span> <span className="font-medium">{size ?? 'Select'}</span></p>
                {hasGuide && <button type="button" onClick={() => setGuide(true)} className="link-drawn relative my-2 before:absolute before:-inset-x-2 before:-inset-y-2.5">Size guide</button>}
              </div>
              <SizeSelector product={p} colour={colour.name} selected={size} onSelect={(s) => { setSize(s); setNeedsSize(false); }} />
              <AnimatePresence>{needsSize && <motion.p role="alert" className="overflow-hidden text-sm text-sale" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.25 }}><span className="block pt-2">Select a size to add this to your bag.</span></motion.p>}</AnimatePresence>
            </div>
          )}

          <div className="mt-6 flex gap-3">
            {!soldOut && <QuantitySelector value={Math.min(quantity, most)} max={most} onChange={setQuantity} label={p.name} />}
            <div ref={mainButton} className="flex-1"><AddToBagButton label={soldOut ? 'Sold out' : 'Add to bag'} disabled={soldOut} onAdd={add} className="min-h-[3.125rem]" /></div>
          </div>
          <p className={cn('mt-3.5 flex items-center gap-2.5 text-sm', p.stockStatus === 'low-stock' ? 'text-sale' : 'text-soft')}>
            <span className={cn('size-1.5 rounded-full', soldOut ? 'bg-muted' : p.stockStatus === 'low-stock' ? 'bg-sale' : 'bg-[#5c7a5a]')} />
            {soldOut ? 'Sold out. Save it to your wishlist to keep track of it.' : p.stockStatus === 'low-stock' ? `Low stock: ${p.stock} left` : 'In stock, ready to dispatch'}
          </p>

          <div className="mt-8 border-t border-line">
            <Accordion title="Product details" defaultOpen>
              <p>{p.material}</p>
              {Object.keys(p.attributes).length > 0 && <dl className="mt-2">{Object.entries(p.attributes).map(([k, v]) => <div key={k}><dt className="inline">{k}: </dt><dd className="inline">{v}</dd></div>)}</dl>}
              <p className="mt-2">Style {p.styleCode}, {p.type}, {colour.name}.</p>
            </Accordion>
            <Accordion title="Size and fit"><p>{fitNotes[p.group]}</p>{hasGuide && <button type="button" onClick={() => setGuide(true)} className="link-drawn mt-3 text-ink">Open the size guide</button>}</Accordion>
            <Accordion title="Delivery information"><p>Nationwide courier takes 2 to 4 working days and costs $8, or nothing on orders over ${FREE_DELIVERY_FROM}. Harare next-day delivery is $5. Collection is free.</p></Accordion>
            <Accordion title="Returns policy"><p>Return unworn pieces within 14 days for a refund or exchange. Earrings can only be returned if faulty. <Link to="/info/returns" className="link-drawn text-ink">Read the full policy</Link></p></Accordion>
          </div>
        </div>
      </div>

      <Reviews slug={p.slug} data={reviews.data} />

      {recs.data ? <>
        {recs.data.completeTheLook.length > 0 && <Rail title="Complete the look" products={recs.data.completeTheLook} />}
        {recs.data.related.length > 0 && <Rail title="You may also like" products={recs.data.related} />}
      </> : recs.loading && <section className="shell pt-20 lg:pt-28" aria-hidden><ProductGridSkeleton count={4} /></section>}
      {recent.length > 0 && <Rail title="Recently viewed" products={recent} />}
      <div className="h-20 lg:h-28" />

      {hasGuide && <SizeGuide product={p} open={guide} onClose={() => setGuide(false)} />}

      <AnimatePresence>
        {sticky && !soldOut && (
          <motion.div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] lg:hidden" initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }} transition={{ duration: 0.4, ease: EASE }}>
            <div className="flex items-center gap-3 px-4 py-2.5">
              <div ref={stickyThumb} className="relative h-13 w-10 shrink-0 overflow-hidden bg-ivory"><Photo key={colour.name} shot={colour.images[0]} alt="" ratio="3:4" sizes="40px" maxWidth={240} /></div>
              <div className="min-w-0 flex-1 text-sm"><p className="truncate font-medium">{p.name}</p><Price product={p} /></div>
              <div className="w-38 shrink-0 max-xs:w-34"><AddToBagButton label={size ? 'Add to bag' : 'Select size'} onAdd={add} className="px-2 whitespace-nowrap" /></div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

function Rail({ title, products }: { title: string; products: Product[] }): ReactNode {
  return <section className="shell pt-20 lg:pt-28"><SectionHead title={title} /><ProductGrid products={products} className="md:grid-cols-4" /></section>;
}
