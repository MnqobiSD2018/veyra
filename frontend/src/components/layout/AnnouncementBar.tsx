import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { useSiteContent } from '@/services/content';
import { EASE } from '@/utils/motion';

export function AnnouncementBar() {
  const items = useSiteContent()?.announcements ?? [];
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused || items.length < 2) return;
    const t = setInterval(() => setI((n) => (n + 1) % items.length), 4800);
    return () => clearInterval(t);
  }, [paused, items.length]);
  if (!items.length) return null;
  const a = items[i % items.length];
  return (
    <div className="relative h-9 overflow-hidden bg-ink text-[13px] text-paper" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <AnimatePresence initial={false}>
        <motion.p key={`${i}-${a.text}`} className="absolute inset-0 grid place-items-center px-4 text-center" initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -14, opacity: 0 }} transition={{ duration: 0.6, ease: EASE }}>
          {a.link ? <Link to={a.link} className="underline-offset-4 hover:underline">{a.text}</Link> : a.text}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}
