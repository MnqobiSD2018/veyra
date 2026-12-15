import { motion } from 'framer-motion';
import { Check } from 'lucide-react';
import type { Shot } from '@/types';
import { useUI } from '@/context/UIContext';
import { Photo } from '@/components/common/Photo';
import { EASE, slide } from '@/utils/motion';

export interface Added { id: number; image: Shot; name: string; colour: string; size: string; /** Viewport offset that clears the header. */ top: number }

/** Confirmation that unfolds beneath the bag icon once the thumbnail lands. */
export function AddedNotice({ added, onClose }: { added: Added; onClose: () => void }) {
  const { open } = useUI();
  return (
    <motion.div
      role="status"
      style={{ top: added.top }}
      className="fixed inset-x-3 z-[60] border border-line bg-paper p-4 shadow-[0_24px_50px_-24px_rgb(17_17_17/0.35)] sm:right-[clamp(1rem,4vw,3.5rem)] sm:left-auto sm:w-92"
      initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={slide}
    >
      <div className="flex items-center gap-4">
        <div className="relative h-20 w-15 shrink-0 overflow-hidden bg-ivory"><Photo key={added.id} shot={added.image} alt="" sizes="60px" ratio="3:4" maxWidth={240} /></div>
        <div className="min-w-0 flex-1">
          <p className="caps flex items-center gap-2"><Check size={15} strokeWidth={2} />Added to your bag</p>
          <p className="mt-1 truncate">{added.name}</p>
          <p className="text-sm text-soft">{added.colour}{added.size !== 'One size' && `, ${added.size}`}</p>
        </div>
        <button type="button" className="link-drawn min-h-11 shrink-0 self-center text-sm font-medium" onClick={() => { onClose(); open('bag'); }}>View bag</button>
      </div>
      <motion.span key={added.id} aria-hidden className="absolute inset-x-0 bottom-0 h-px origin-left bg-ink" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.8, ease: EASE, delay: 0.15 }} />
    </motion.div>
  );
}
