import { AnimatePresence, motion } from 'framer-motion';
import { slide } from '@/utils/motion';

export interface ToastItem { id: number; message: string; action?: { label: string; onClick: () => void } }

export function ToastNotification({ items, onDismiss }: { items: ToastItem[]; onDismiss: (id: number) => void }) {
  return (
    <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-[max(1.25rem,env(safe-area-inset-bottom))] z-[95] flex flex-col items-center gap-2 max-lg:bottom-24">
      <AnimatePresence>
        {items.map((t) => (
          <motion.div key={t.id} layout initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8 }} transition={slide} className="on-dark pointer-events-auto flex min-h-12 items-center gap-5 bg-ink px-5 py-3 text-sm text-paper shadow-lg">
            <span>{t.message}</span>
            {t.action && <button type="button" className="link-drawn font-medium" onClick={() => { t.action!.onClick(); onDismiss(t.id); }}>{t.action.label}</button>}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
