import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { fetchCollections } from '@/services/catalogue';
import { useApi } from '@/hooks/useApi';
import { SectionHead } from '@/components/common/SectionHead';
import { Photo } from '@/components/common/Photo';
import { Reveal } from '@/components/common/Reveal';
import { cn } from '@/utils/cn';

/** Desktop: five panels, one open at a time. Smaller screens: a swipeable row. */
export function Collections() {
  const [open, setOpen] = useState(0);
  const { data: collections } = useApi(fetchCollections, []);
  if (!collections?.length) return null;
  return (
    <section className="pt-20 lg:pt-32">
      <div className="shell"><SectionHead title="Featured collections" /></div>
      <Reveal className="shell hidden h-[min(44vw,40rem)] gap-2 lg:flex">
        {collections.map((c, i) => {
          const on = open === i;
          return (
            <Link key={c.slug} to={`/collections/${c.slug}`} onMouseEnter={() => setOpen(i)} onFocus={() => setOpen(i)} aria-label={`${c.title}. ${c.intro}`}
              className="on-dark relative min-w-0 basis-0 overflow-hidden bg-beige text-paper transition-[flex-grow] duration-[900ms] ease-veyra" style={{ flexGrow: on ? 4.2 : 1 }}>
              <div className="absolute inset-y-0 left-1/2 w-[46vw] max-w-[46rem] -translate-x-1/2"><Photo shot={c.image} alt="" sizes="46vw" focus={c.focus} /></div>
              <span className="absolute inset-x-0 bottom-0 h-3/5 bg-linear-to-t from-ink/70 to-transparent" />
              <span className={cn('absolute bottom-6 left-7 w-[24rem] transition-[opacity,transform] duration-500 ease-veyra', on ? 'translate-y-0 opacity-100 delay-250' : 'translate-y-3 opacity-0')}>
                <span className="display block text-[clamp(1.8rem,2.7vw,2.6rem)]">{c.title}</span>
                <span className="mt-2 block">{c.intro}</span>
                <span className="mt-4 flex items-center gap-2 font-medium">Shop the collection<ArrowRight size={16} strokeWidth={1.5} /></span>
              </span>
              <span className={cn('display absolute bottom-7 left-1/2 -translate-x-1/2 rotate-180 text-xl whitespace-nowrap [writing-mode:vertical-rl] transition-opacity duration-300', on ? 'opacity-0' : 'opacity-100 delay-300')}>{c.title}</span>
            </Link>
          );
        })}
      </Reveal>
      <ul className="no-scrollbar flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-px-[clamp(1rem,4vw,3.5rem)] px-[clamp(1rem,4vw,3.5rem)] lg:hidden">
        {collections.map((c) => (
          <li key={c.slug} className="w-[76vw] max-w-sm shrink-0 snap-start">
            <Link to={`/collections/${c.slug}`} className="on-dark relative block aspect-[4/5] overflow-hidden bg-beige text-paper">
              <Photo shot={c.image} alt="" sizes="76vw" focus={c.focus} />
              <span className="absolute inset-x-0 bottom-0 h-1/2 bg-linear-to-t from-ink/75 to-transparent" />
              <span className="absolute inset-x-5 bottom-5"><span className="display block text-3xl">{c.title}</span><span className="mt-1.5 block text-[15px]">{c.intro}</span></span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
