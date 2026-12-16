import { homeCategories } from '@/data/categories';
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
  const [women, men, ...rest] = homeCategories;
  return (
    <>
      <Hero />

      <section className="shell pt-16 lg:pt-28" aria-label="Shop by category">
        <SectionHead title="Shop by category" to="/shop" linkLabel="Shop all" />
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:gap-5">
          <CategoryCard large category={women} sizes="50vw" className="aspect-[3/4] lg:aspect-[5/6]" />
          <CategoryCard large category={men} sizes="50vw" className="aspect-[3/4] lg:aspect-[5/6]" delay={0.1} />
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3 sm:mt-4 sm:gap-4 lg:mt-5 lg:grid-cols-5 lg:gap-5">
          {rest.map((c, i) => (
            <CategoryCard key={c.slug} category={c} delay={i * 0.06} sizes="(min-width:1024px) 20vw, 50vw"
              className={i === rest.length - 1 ? 'aspect-[16/10] max-lg:col-span-2 lg:aspect-[3/4]' : 'aspect-square lg:aspect-[3/4]'} />
          ))}
        </div>
      </section>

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
