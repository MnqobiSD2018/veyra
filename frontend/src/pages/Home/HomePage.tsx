import { Link } from 'react-router-dom';
import { useSiteContent, type BannerContent } from '@/services/content';
import { fetchHome } from '@/services/catalogue';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { ProductGridSkeleton } from '@/components/common/LoadingSkeleton';
import { SectionHead } from '@/components/common/SectionHead';
import { CategoryCard } from '@/components/product/CategoryCard';
import { ProductCarousel } from '@/components/product/ProductCarousel';
import { ProductGrid } from '@/components/product/ProductGrid';
import { Collections } from './Collections';
import { EditorialBanner } from './EditorialBanner';
import { Hero } from './Hero';
import { Newsletter } from './Newsletter';
import { TwoDollarBand } from './TwoDollarBand';

export function HomePage() {
  useTitle();
  // The rows come in one request; the server makes sure no piece appears in two of them.
  const { data } = useApi(fetchHome, []);
  const site = useSiteContent();
  const [first, second, ...rest] = site?.tiles ?? [];
  const promos = site?.banners.filter((b) => b.placement === 'home_promo') ?? [];
  return (
    <>
      <Hero />

      <section className="shell pt-16 lg:pt-28" aria-label="Shop by category">
        <SectionHead title="Shop by category" to="/shop" linkLabel="Shop all" />
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:gap-5">
          {first && <CategoryCard large tile={first} sizes="50vw" className="aspect-[3/4] lg:aspect-[5/6]" />}
          {second && <CategoryCard large tile={second} sizes="50vw" className="aspect-[3/4] lg:aspect-[5/6]" delay={0.1} />}
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3 sm:mt-4 sm:gap-4 lg:mt-5 lg:grid-cols-5 lg:gap-5">
          {rest.map((c, i) => (
            <CategoryCard key={c.link + c.title} tile={c} delay={i * 0.06} sizes="(min-width:1024px) 20vw, 50vw"
              className={i === rest.length - 1 ? 'aspect-[16/10] max-lg:col-span-2 lg:aspect-[3/4]' : 'aspect-square lg:aspect-[3/4]'} />
          ))}
        </div>
      </section>

      {promos.map((b) => <PromoStrip key={b.headline.join() + b.link} banner={b} />)}

      <section className="shell pt-20 lg:pt-32">
        <SectionHead title="TRENDING NOW" to="/shop" linkLabel="View all" />
        {data ? <ProductGrid products={data.trending} /> : <ProductGridSkeleton />}
      </section>

      <TwoDollarBand />

      {data && data.newArrivals.length > 0 && <div className="pt-20 lg:pt-32"><ProductCarousel title="New arrivals" products={data.newArrivals} to="/new" /></div>}

      <EditorialBanner />
      <Collections />

      <section className="shell pt-20 lg:pt-32">
        <SectionHead title="Best sellers" to="/shop?sort=best-selling" />
        {data ? <ProductGrid products={data.bestSellers} /> : <ProductGridSkeleton />}
      </section>

      <Newsletter />
    </>
  );
}

const TONES: Record<BannerContent['tone'], string> = { ink: 'bg-ink text-paper', champagne: 'bg-champagne text-ink', ivory: 'bg-ivory text-ink' };

/** A short promotion VEYRA's team adds in the admin: one line, an optional sentence and a link. */
function PromoStrip({ banner: b }: { banner: BannerContent }) {
  const body = (
    <span className="shell flex flex-col gap-2 py-8 sm:flex-row sm:items-baseline sm:justify-between sm:gap-8 lg:py-10">
      <span className="display text-[clamp(1.6rem,3.4vw,2.8rem)]">{b.headline.join(' ')}</span>
      {(b.text || b.linkLabel) && <span className="flex flex-wrap items-baseline gap-x-6 gap-y-1">{b.text && <span className="opacity-80">{b.text}</span>}{b.link && <span className="caps link-drawn">{b.linkLabel || 'Shop now'}</span>}</span>}
    </span>
  );
  return (
    <section aria-label={b.headline.join(' ')} className={`mt-16 lg:mt-24 ${TONES[b.tone]}`}>
      {b.link ? <Link to={b.link} className="block">{body}</Link> : body}
    </section>
  );
}
