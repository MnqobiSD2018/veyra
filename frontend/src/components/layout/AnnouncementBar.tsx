import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { announcements } from '@/data/navigation';
import { EASE } from '@/utils/motion';

export function AnnouncementBar() {
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused) return;
    const t = setInterval(() => setI((n) => (n + 1) % announcements.length), 4800);
    return () => clearInterval(t);
  }, [paused]);
  return (
    <div className="relative h-9 overflow-hidden bg-ink text-[13px] text-paper" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <AnimatePresence initial={false}>
        <motion.p key={i} className="absolute inset-0 grid place-items-center px-4 text-center" initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -14, opacity: 0 }} transition={{ duration: 0.6, ease: EASE }}>
          {announcements[i]}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}
