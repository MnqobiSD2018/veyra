import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import type { Product } from '@/types';
import { scrollBehaviour } from '@/utils/scroll';
import { SectionHead } from '@/components/common/SectionHead';
import { ProductCard } from './ProductCard';

/** Native scroll-snap, so touch and trackpads feel right; arrows and a progress line on desktop. */
export function ProductCarousel({ title, products, to }: { title: string; products: Product[]; to?: string }) {
  const track = useRef<HTMLUListElement>(null);
  const bar = useRef<HTMLSpanElement>(null);
  const [edge, setEdge] = useState({ start: true, end: false });

  const measure = useCallback(() => {
    const el = track.current;
    if (!el) return;
    const max = el.scrollWidth - el.clientWidth;
    const start = el.scrollLeft < 8;
    const end = el.scrollLeft > max - 8;
    setEdge((e) => (e.start === start && e.end === end ? e : { start, end }));
    if (bar.current) {
      const share = el.clientWidth / el.scrollWidth;
      bar.current.style.transform = `translateX(${max > 0 ? (el.scrollLeft / max) * (1 / share - 1) * 100 : 0}%)`;
      bar.current.style.width = `${share * 100}%`;
    }
  }, []);

  useEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (track.current) ro.observe(track.current);
    return () => ro.disconnect();
  }, [measure, products]);

  const step = (dir: 1 | -1) => track.current?.scrollBy({ left: dir * track.current.clientWidth * 0.75, behavior: scrollBehaviour() });
  const arrow = 'grid size-11 place-items-center border border-ink transition-colors duration-300 hover:bg-ink hover:text-paper disabled:border-line disabled:text-muted disabled:hover:bg-transparent';

  return (
    <section>
      <div className="shell">
        <SectionHead title={title} to={to}>
          <div className="hidden gap-2 md:flex">
            <button type="button" className={arrow} aria-label="Previous products" disabled={edge.start} onClick={() => step(-1)}><ArrowLeft size={18} strokeWidth={1.4} /></button>
            <button type="button" className={arrow} aria-label="More products" disabled={edge.end} onClick={() => step(1)}><ArrowRight size={18} strokeWidth={1.4} /></button>
          </div>
        </SectionHead>
      </div>
      <ul ref={track} onScroll={measure} className="no-scrollbar flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-px-[clamp(1rem,4vw,3.5rem)] px-[clamp(1rem,4vw,3.5rem)] sm:gap-4 lg:gap-5 3xl:px-[calc((100vw-100rem)/2+3.5rem)]">
        {products.map((p) => (
          <li key={p.id} className="w-[44vw] shrink-0 snap-start sm:w-[34vw] md:w-[29vw] lg:w-[22vw] 3xl:w-[21rem]">
            <ProductCard product={p} sizes="(min-width:1024px) 22vw, (min-width:768px) 29vw, 44vw" />
          </li>
        ))}
      </ul>
      <div className="shell mt-8"><div className="h-px overflow-hidden bg-line"><span ref={bar} className="block h-px bg-ink" /></div></div>
    </section>
  );
}
