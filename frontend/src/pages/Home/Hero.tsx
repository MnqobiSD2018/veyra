import { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { campaign } from '@/data/categories';
import { Button } from '@/components/common/Button';
import { Photo } from '@/components/common/Photo';
import { EASE } from '@/utils/motion';

const FRAME = 'object-[60%_0%] lg:object-[50%_0%]';
const rise = (delay: number) => ({ initial: { opacity: 0, y: 20 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.9, ease: EASE, delay } });

export function Hero() {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end start'] });
  const y = useTransform(scrollYProgress, [0, 1], ['0%', reduced ? '0%' : '14%']);

  return (
    <section ref={ref} className="on-dark relative -mt-[calc(4rem+1px)] flex h-[calc(100svh-2.25rem)] max-h-[70rem] min-h-[35rem] items-end overflow-hidden bg-[#d8c6ad] text-paper lg:-mt-[calc(4.75rem+1px)]">
      <motion.div className="absolute inset-0" style={{ y }}>
        <motion.div className="absolute inset-0" initial={{ scale: 1.08 }} animate={{ scale: 1 }} transition={{ duration: 2.2, ease: EASE }}>
          {/* The photograph starts a little lower so the navigation sits on open sky; its own reflection fills the gap. */}
          <div aria-hidden className="absolute inset-x-0 bottom-[calc(100%-1.5rem)] xl:bottom-[calc(100%-2.5rem)] h-full -scale-y-100"><Photo shot={campaign.hero} alt="" sizes="100vw" maxWidth={2400} priority className={FRAME} /></div>
          <div className="absolute inset-x-0 top-6 h-full xl:top-10"><Photo shot={campaign.hero} alt="Two models in cream tailoring and slim sunglasses, standing in a golden field" sizes="100vw" maxWidth={2400} priority className={FRAME} /></div>
        </motion.div>
      </motion.div>
      <div aria-hidden className="absolute inset-x-0 bottom-0 h-[62%] bg-linear-to-t from-[#1c130b]/85 via-[#1c130b]/45 to-transparent" />

      <div className="shell relative pb-8 sm:pb-10 lg:pb-12">
        <h1 aria-label="Fashion, redefined." className="display -ml-[0.04em] text-[clamp(2.9rem,14.2vw,7.5rem)] leading-[0.98] lg:text-[min(7.3vw,8.2rem)] lg:whitespace-nowrap">
          {['FASHION,', 'REDEFINED.'].map((w, i) => (
            <span key={w} aria-hidden className="block overflow-hidden pb-[0.06em] lg:mr-[0.22em] lg:inline-block lg:align-bottom lg:last:mr-0">
              <motion.span className="block" initial={{ y: '110%' }} animate={{ y: 0 }} transition={{ duration: 1.2, ease: EASE, delay: 0.25 + i * 0.14 }}>{w}</motion.span>
            </span>
          ))}
        </h1>
        <div className="mt-4 flex flex-col gap-6 lg:mt-6 lg:flex-row lg:items-center lg:justify-between">
          <motion.p {...rise(0.75)} className="text-lg lg:text-xl">Discover pieces that express your style.</motion.p>
          <motion.div {...rise(0.9)} className="grid grid-cols-1 gap-3 xs:grid-cols-2 sm:flex">
            <Button variant="light" to="/shop" className="px-5 sm:px-9">Shop now</Button>
            <Button variant="ghost-light" to="/collections/the-minimalist" className="px-4 sm:px-7">Explore collections</Button>
          </motion.div>
        </div>
      </div>
    </section>
  );
}
