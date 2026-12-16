import { fetchTwoDollarPicks } from '@/services/promotions';
import { useApi } from '@/hooks/useApi';
import { Button } from '@/components/common/Button';
import { Reveal } from '@/components/common/Reveal';
import { ProductCard } from '@/components/product/ProductCard';
import { EditRibbon } from '@/pages/TwoDollarEdit/TwoDollarEditPage';

/** The homepage's way into the $2 Edit. Hidden when nothing is in it, so it never shows an empty shelf. */
export function TwoDollarBand() {
  const { data } = useApi(() => fetchTwoDollarPicks(4), []);
  if (!data?.length) return null;
  return (
    <section aria-labelledby="two-dollar-title" className="mt-20 bg-beige lg:mt-32">
      <EditRibbon className="border-b border-ink/10 py-2.5 text-ink/60" />
      <div className="shell grid gap-10 py-14 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)] lg:gap-14 lg:py-20">
        <Reveal className="flex flex-col justify-between gap-8">
          <div>
            <p aria-hidden className="display text-[clamp(5rem,12vw,9rem)] leading-[0.8]">$2</p>
            <h2 id="two-dollar-title" className="display mt-4 text-[clamp(2rem,4vw,3rem)]">The $2 Edit</h2>
            <p className="mt-2 text-lg italic">Little prices. Big finds.</p>
            <p className="mt-4 max-w-xs text-sm text-soft">Pieces at exactly two dollars, a few of each, while they last.</p>
          </div>
          <Button to="/the-2-edit" className="self-start">Shop the $2 Edit</Button>
        </Reveal>
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4 lg:gap-5">
          {data.map((p) => <ProductCard key={p.id} product={p} sizes="(min-width:1024px) 17vw, 47vw" />)}
        </div>
      </div>
    </section>
  );
}
