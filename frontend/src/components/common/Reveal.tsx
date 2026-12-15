import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { EASE, riseItem, stagger } from '@/utils/motion';

const viewport = { once: true, margin: '0px 0px -8% 0px' } as const;

/** Rises into place the first time it is scrolled into view. */
export function Reveal({ children, className, delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  return (
    <motion.div className={className} initial={{ opacity: 0, y: 26 }} whileInView={{ opacity: 1, y: 0 }} viewport={viewport} transition={{ duration: 0.75, ease: EASE, delay }}>
      {children}
    </motion.div>
  );
}

/** Parent for RevealItem: children enter one after another. */
export function RevealGroup({ children, className }: { children: ReactNode; className?: string }) {
  return <motion.div className={className} variants={stagger} initial="hidden" whileInView="show" viewport={{ once: true, amount: 0.08 }}>{children}</motion.div>;
}
export function RevealItem({ children, className }: { children: ReactNode; className?: string }) {
  return <motion.div className={className} variants={riseItem}>{children}</motion.div>;
}

/** Headline whose lines slide up from behind a mask. */
export function MaskedLines({ lines, className, delay = 0 }: { lines: string[]; className?: string; delay?: number }) {
  return (
    <span className={className} aria-label={lines.join(' ')} role="text">
      {lines.map((line, i) => (
        <span key={line} aria-hidden className="-mb-[0.14em] block overflow-hidden pb-[0.14em]">
          <motion.span className="block" initial={{ y: '112%' }} whileInView={{ y: 0 }} viewport={{ once: true }} transition={{ duration: 1.1, ease: EASE, delay: delay + i * 0.12 }}>
            {line}
          </motion.span>
        </span>
      ))}
    </span>
  );
}
