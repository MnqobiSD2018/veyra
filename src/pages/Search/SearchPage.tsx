import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search } from 'lucide-react';
import { popularSearches } from '@/data/navigation';
import { bestSellers, searchProducts } from '@/services/catalogue';
import { useUI } from '@/context/UIContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { SectionHead } from '@/components/common/SectionHead';
import { Catalogue } from '@/components/product/Catalogue';
import { ProductGrid } from '@/components/product/ProductGrid';
import { plural } from '@/utils/format';

export default function SearchPage() {
  const [params] = useSearchParams();
  const { open } = useUI();
  const q = params.get('q')?.trim() ?? '';
  const results = useMemo(() => searchProducts(q), [q]);
  useTitle(q ? `Results for ${q}` : 'Search');

  if (!results.length) {
    return (
      <div className="pb-20">
        <EmptyState as="h1" title={q ? `No results for “${q}”` : 'What are you looking for?'} text="Try one of these popular searches, or start a new one.">
          {popularSearches.slice(0, 4).map((s) => <Button key={s} variant="outline" to={`/search?q=${encodeURIComponent(s)}`}>{s}</Button>)}
          <Button onClick={() => open('search')}>New search</Button>
        </EmptyState>
        <section className="shell"><SectionHead title="Best sellers" to="/shop?sort=best-selling" /><ProductGrid products={bestSellers().slice(0, 4)} /></section>
      </div>
    );
  }
  return (
    <>
      <header className="bg-ivory">
        <div className="shell flex flex-wrap items-end justify-between gap-5 py-10 lg:py-16">
          <div><h1 className="display text-[clamp(2rem,6vw,4.5rem)] break-words">“{q}”</h1><p className="mt-2 text-soft">{plural(results.length, 'result')}</p></div>
          <button type="button" onClick={() => open('search')} className="link-drawn flex min-h-11 items-center gap-2 font-medium"><Search size={17} strokeWidth={1.5} />New search</button>
        </div>
      </header>
      <Catalogue key={q} products={results} />
    </>
  );
}
