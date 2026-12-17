import { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { useSiteContent } from '@/services/content';
import { Button } from '@/components/common/Button';
import { Photo } from '@/components/common/Photo';
import { MaskedLines, Reveal } from '@/components/common/Reveal';

/** Type sits in the photograph's own empty space, so no overlay is needed. */
export function EditorialBanner() {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'end start'] });
  const y = useTransform(scrollYProgress, [0, 1], reduced ? ['0%', '0%'] : ['-5%', '5%']);
  const b = useSiteContent()?.banners.find((x) => x.placement === 'home_editorial' && x.photo);
  if (!b) return null;
  return (
    <section ref={ref} className="relative mt-20 overflow-hidden bg-[#fdf6ee] lg:mt-32 lg:h-[min(56vw,54rem)]">
      <motion.div style={{ y }} className="relative aspect-[5/4] w-full max-lg:order-last lg:absolute lg:-inset-y-[6%] lg:aspect-auto lg:h-[112%]">
        <Photo shot={b.photo} alt={b.photoAlt} sizes="100vw" maxWidth={2400} focus={b.focus || undefined} className={b.focus ? undefined : 'object-[70%_60%] lg:object-[50%_60%]'} />
      </motion.div>
      <div className="shell relative flex flex-col items-start pb-14 max-lg:-mt-6 max-lg:bg-[#fdf6ee] max-lg:pt-10 lg:h-full lg:pt-[7vw]">
        <h2 className="display text-[clamp(2.4rem,5.6vw,6rem)]"><MaskedLines key={b.headline.join('|')} lines={b.headline} /></h2>
        <Reveal delay={0.25} className="mt-5 lg:mt-7">
          {b.text && <p className="max-w-sm text-soft lg:text-lg">{b.text}</p>}
          {b.link && <Button to={b.link} className="mt-7">{b.linkLabel || 'Discover'}</Button>}
        </Reveal>
      </div>
    </section>
  );
}
