import { useMemo } from 'react';
import { useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { categoryPages } from '@/data/categories';
import { fetchCollection } from '@/services/catalogue';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { Breadcrumbs } from '@/components/common/Breadcrumbs';
import { Photo } from '@/components/common/Photo';
import { MaskedLines } from '@/components/common/Reveal';
import { Catalogue } from '@/components/product/Catalogue';
import { NotFoundPage } from '@/pages/Info/NotFoundPage';
import { EASE } from '@/utils/motion';

function ShopHeader({ title, intro, image, focus }: { title: string; intro: string; image: string; focus?: string }) {
  return (
    <header className="bg-ivory">
      <div className="grid grid-cols-[1fr_36vw] lg:grid-cols-[1fr_44vw]">
        <div className="flex flex-col justify-between gap-8 py-5 pr-4 pl-[clamp(1rem,4vw,3.5rem)] lg:py-8 3xl:pl-[calc((100vw-100rem)/2+3.5rem)]">
          <Breadcrumbs items={[{ label: 'Home', to: '/' }, { label: title }]} />
          <div>
            <h1 className="display text-[clamp(2.1rem,7.4vw,6.5rem)] [overflow-wrap:anywhere]"><MaskedLines key={title} lines={[title]} /></h1>
            <p className="mt-2 max-w-md text-sm text-soft sm:text-base lg:mt-4">{intro}</p>
          </div>
        </div>
        <motion.div key={image} className="relative min-h-48 overflow-hidden sm:min-h-64 lg:min-h-96" initial={{ clipPath: 'inset(0 0 0 100%)' }} animate={{ clipPath: 'inset(0 0 0 0%)' }} transition={{ duration: 1, ease: EASE }}>
          <Photo shot={image} alt="" sizes="44vw" focus={focus} priority />
        </motion.div>
      </div>
    </header>
  );
}

export function CategoryRoute({ slug }: { slug: string }) {
  const page = categoryPages[slug];
  useTitle(page.title);
  return <><ShopHeader {...page} focus={page.banner ?? page.focus} /><Catalogue key={slug} scope={page.scope} defaultSort={slug === 'new' ? 'newest' : 'recommended'} /></>;
}

export function CollectionRoute() {
  const { slug = '' } = useParams();
  const { data: collection, error, notFound, retry } = useApi(() => fetchCollection(slug), [slug]);
  const scope = useMemo(() => ({ collection: slug }), [slug]);
  useTitle(collection?.title);
  if (notFound) return <NotFoundPage />;
  if (error) return <EmptyState as="h1" title="We couldn’t load this collection" text={error.message}><Button onClick={retry}>Try again</Button></EmptyState>;
  if (!collection) return <LoadingSkeleton />;
  return <><ShopHeader {...collection} focus={collection.focus || undefined} /><Catalogue key={slug} scope={scope} /></>;
}
