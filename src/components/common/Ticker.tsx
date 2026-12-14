import { AnimatePresence, motion } from 'framer-motion';

/** Text that rolls over when its value changes: counts, quantities, totals. */
export function Ticker({ value, className }: { value: string | number; className?: string }) {
  return (
    <span className={`relative inline-grid overflow-hidden tabular-nums ${className ?? ''}`}>
      <AnimatePresence initial={false}>
        <motion.span key={value} className="col-start-1 row-start-1 text-center" initial={{ y: '90%', opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: '-90%', opacity: 0 }} transition={{ duration: 0.28, ease: 'easeOut' }}>
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}
