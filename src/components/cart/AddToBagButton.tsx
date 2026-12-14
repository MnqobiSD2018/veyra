import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { cn } from '@/utils/cn';
import { EASE } from '@/utils/motion';
import { Button } from '@/components/common/Button';

type Phase = 'idle' | 'adding' | 'added';

interface Props { label: string; disabled?: boolean; className?: string; /** Return false to cancel the success state. */ onAdd: () => boolean }

/** Idle → a hairline fills while the item travels → a drawn tick → back to idle. */
export function AddToBagButton({ label, disabled, className, onAdd }: Props) {
  const [phase, setPhase] = useState<Phase>('idle');
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  const click = () => {
    if (phase === 'adding') return;
    if (!onAdd()) return;
    timers.current.forEach(clearTimeout);
    setPhase('adding');
    timers.current = [setTimeout(() => setPhase('added'), 1000), setTimeout(() => setPhase('idle'), 2700)];
  };

  return (
    <Button disabled={disabled} onClick={click} aria-live="polite" className={cn('w-full', phase !== 'idle' && 'before:hidden hover:text-paper', className)}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span key={phase} className="flex items-center gap-2.5" initial={{ y: 12, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -12, opacity: 0 }} transition={{ duration: 0.2, ease: EASE }}>
          {phase === 'idle' && label}
          {phase === 'adding' && 'Adding'}
          {phase === 'added' && (
            <>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden><motion.path d="M2.500 8.500l3.500 3.500 7.500-8" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.4, ease: EASE, delay: 0.1 }} /></svg>
              Added
            </>
          )}
        </motion.span>
      </AnimatePresence>
      {phase === 'adding' && <motion.span aria-hidden className="absolute inset-x-0 bottom-0 h-[2px] origin-left bg-champagne" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 1, ease: 'easeInOut' }} />}
    </Button>
  );
}
