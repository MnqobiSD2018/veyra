import { motion, useReducedMotion } from 'framer-motion';
import { Check } from 'lucide-react';
import { stageTimes, type Order } from '@/services/orders';
import { stageIndex, stages } from '@/data/orders';
import { EASE } from '@/utils/motion';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';

/** Five stages: a horizontal rule on wide screens, a vertical one on phones. The line draws to the current stage. */
export function OrderTimeline({ order }: { order: Order }) {
  const reduced = useReducedMotion();
  const current = stageIndex(order.stage);
  const progress = current / (stages.length - 1);
  const times = stageTimes(order);
  const line = { initial: { scaleX: 0, scaleY: 0 }, transition: { duration: 1.3, ease: EASE, delay: 0.2 } };
  return (
    <div className="relative">
      <span aria-hidden className="absolute top-4 bottom-12 left-4 w-px bg-champagne/70 md:top-4 md:right-[10%] md:bottom-auto md:left-[10%] md:h-px md:w-auto" />
      <div aria-hidden className="absolute top-4 bottom-12 left-4 w-px md:hidden"><motion.span className="block h-full w-[2px] origin-top -translate-x-px bg-ink" {...line} animate={{ scaleY: progress, scaleX: 1 }} /></div>
      <div aria-hidden className="absolute top-4 right-[10%] left-[10%] hidden md:block"><motion.span className="block h-[2px] w-full origin-left -translate-y-px bg-ink" {...line} animate={{ scaleX: progress, scaleY: 1 }} /></div>
      <ol className="relative grid gap-7 md:grid-cols-5 md:gap-4">
        {stages.map((s, i) => {
          const done = i < current || order.stage === 'delivered';
          const now = i === current && !done;
          const at = times[s.id];
          return (
            <li key={s.id} aria-current={now ? 'step' : undefined} className="flex gap-5 md:flex-col md:items-center md:text-center">
              <motion.span initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.45, ease: EASE, delay: 0.25 + i * 0.16 }}
                className={cn('relative grid size-8 shrink-0 place-items-center rounded-full border', done ? 'border-ink bg-ink text-paper' : now ? 'border-ink bg-paper' : 'border-champagne bg-paper')}>
                {done ? <Check size={15} strokeWidth={2} /> : <span className={cn('size-2 rounded-full', now ? 'bg-ink' : 'bg-champagne')} />}
                {now && !reduced && <motion.span aria-hidden className="absolute inset-0 rounded-full border border-ink" animate={{ scale: [1, 1.7], opacity: [0.5, 0] }} transition={{ duration: 2.2, ease: 'easeOut', repeat: Infinity }} />}
              </motion.span>
              <div className={i <= current ? undefined : 'text-soft'}>
                <p className="font-medium">{s.label}</p>
                {at && <p className="text-sm text-soft">{formatDate(at, true)}</p>}
                {now && <p className="mt-1 text-sm">{s.note}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
