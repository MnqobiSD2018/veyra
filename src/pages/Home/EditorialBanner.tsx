import { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { campaign } from '@/data/categories';
import { Button } from '@/components/common/Button';
import { Photo } from '@/components/common/Photo';
import { MaskedLines, Reveal } from '@/components/common/Reveal';

/** Type sits in the photograph's own empty space, so no overlay is needed. */
export function EditorialBanner() {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'end start'] });
  const y = useTransform(scrollYProgress, [0, 1], reduced ? ['0%', '0%'] : ['-5%', '5%']);
  return (
    <section ref={ref} className="relative mt-20 overflow-hidden bg-[#fdf6ee] lg:mt-32 lg:h-[min(56vw,54rem)]">
      <motion.div style={{ y }} className="relative aspect-[5/4] w-full max-lg:order-last lg:absolute lg:-inset-y-[6%] lg:aspect-auto lg:h-[112%]">
        <Photo shot={campaign.editorial} alt="Model in a black roll-neck and trousers with a gold chain belt, reclining against a pale backdrop" sizes="100vw" maxWidth={2400} className="object-[70%_60%] lg:object-[50%_60%]" />
      </motion.div>
      <div className="shell relative flex flex-col items-start pb-14 max-lg:-mt-6 max-lg:bg-[#fdf6ee] max-lg:pt-10 lg:h-full lg:pt-[7vw]">
        <h2 className="display text-[clamp(2.4rem,5.6vw,6rem)]"><MaskedLines lines={['THE ART OF', 'EVERYDAY STYLE.']} /></h2>
        <Reveal delay={0.25} className="mt-5 lg:mt-7">
          <p className="max-w-sm text-soft lg:text-lg">One roll-neck, one good belt, and the confidence to stop there.</p>
          <Button to="/collections/the-minimalist" className="mt-7">Discover the edit</Button>
        </Reveal>
      </div>
    </section>
  );
}
