import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion, type TargetAndTransition } from 'framer-motion';
import { X } from 'lucide-react';
import { useDialog } from '@/hooks/useDialog';
import { cn } from '@/utils/cn';
import { slide } from '@/utils/motion';

type Side = 'left' | 'right' | 'bottom' | 'centre';
interface Props { open: boolean; onClose: () => void; label: string; side?: Side; className?: string; header?: ReactNode; footer?: ReactNode; children: ReactNode }

const placement: Record<Side, string> = {
  right: 'inset-y-0 right-0 w-full max-w-[27rem]',
  left: 'inset-y-0 left-0 w-[min(88vw,24rem)]',
  bottom: 'inset-x-0 bottom-0 max-h-[88dvh]',
  centre: 'inset-x-0 bottom-0 max-h-[88dvh] sm:inset-auto sm:top-1/2 sm:left-1/2 sm:w-[min(92vw,40rem)]',
};
const hidden: Record<Side, TargetAndTransition> = {
  right: { x: '100%' }, left: { x: '-100%' }, bottom: { y: '100%' }, centre: { opacity: 0, y: 40 },
};

export function Drawer({ open, ...props }: Props) {
  return createPortal(<AnimatePresence>{open && <Panel key="panel" {...props} />}</AnimatePresence>, document.body);
}

function Panel({ onClose, label, side = 'right', className, header, footer, children }: Omit<Props, 'open'>) {
  const ref = useDialog<HTMLDivElement>(onClose);
  const centred = side === 'centre' && matchMedia('(min-width: 40rem)').matches;
  return (
    <div className="fixed inset-0 z-[70]">
      <motion.div className="absolute inset-0 bg-ink/45" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.35 }} />
      <motion.div
        ref={ref} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1}
        className={cn('absolute flex flex-col bg-paper outline-none', placement[side], className)}
        style={centred ? { translateX: '-50%', translateY: '-50%' } : undefined}
        initial={centred ? { opacity: 0, scale: 0.98 } : hidden[side]}
        animate={centred ? { opacity: 1, scale: 1 } : { x: 0, y: 0, opacity: 1 }}
        exit={centred ? { opacity: 0, scale: 0.98 } : hidden[side]}
        transition={slide}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-line pr-2 pl-5 sm:pl-6">
          <div className="min-w-0 font-medium">{header ?? label}</div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-11 place-items-center transition-transform duration-300 hover:rotate-90"><X size={20} strokeWidth={1.4} /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">{children}</div>
        {footer && <div className="shrink-0 border-t border-line pb-[env(safe-area-inset-bottom)]">{footer}</div>}
      </motion.div>
    </div>
  );
}
