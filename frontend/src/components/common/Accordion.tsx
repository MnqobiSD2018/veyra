import { useId, useState, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

export function Accordion({ title, children, defaultOpen = false, className }: { title: ReactNode; children: ReactNode; defaultOpen?: boolean; className?: string }) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  return (
    <div className={cn('border-b border-line', className)}>
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className="flex min-h-13 w-full items-center justify-between gap-4 py-3.5 text-left font-medium">
        {title}
        <span aria-hidden className="relative size-3.5 shrink-0">
          <span className="absolute inset-x-0 top-1/2 h-px bg-current" />
          <span className={cn('absolute inset-y-0 left-1/2 w-px bg-current transition-transform duration-400 ease-veyra', open && 'scale-y-0')} />
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div id={id} className="overflow-hidden" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.38, ease: EASE }}>
            <div className="pb-5 text-soft">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
