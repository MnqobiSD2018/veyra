import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import type { MegaMenuContent } from '@/data/navigation';
import { Photo } from '@/components/common/Photo';
import { EASE, riseItem } from '@/utils/motion';

export function MegaMenu({ content, onEnter }: { content: MegaMenuContent; onEnter: () => void }) {
  return (
    <motion.div
      onMouseEnter={onEnter}
      className="absolute inset-x-0 top-full hidden border-b border-line bg-paper shadow-[0_30px_40px_-30px_rgb(17_17_17/0.18)] lg:block"
      initial={{ opacity: 0, clipPath: 'inset(0 0 100% 0)' }}
      animate={{ opacity: 1, clipPath: 'inset(0 0 -20% 0)' }}
      exit={{ opacity: 0, transition: { duration: 0.18 } }}
      transition={{ duration: 0.5, ease: EASE }}
    >
      <motion.div className="shell grid grid-cols-[1.35fr_1fr] gap-16 py-11" initial="hidden" animate="show" variants={{ show: { transition: { staggerChildren: 0.05, delayChildren: 0.08 } } }}>
        <div className="grid grid-cols-3 gap-8">
          {content.columns.map((c) => (
            <motion.div key={c.heading} variants={riseItem}>
              <h3 className="display mb-5 text-xl">{c.heading}</h3>
              <ul className="space-y-2.5">{c.links.map((l) => <li key={l.label}><Link to={l.to} className="link-draw text-soft hover:text-ink">{l.label}</Link></li>)}</ul>
            </motion.div>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-5">
          {content.features.map((f) => (
            <motion.div key={f.title} variants={riseItem}>
              <Link to={f.to} className="group block">
                <div className="relative aspect-[4/5] max-h-80 w-full overflow-hidden bg-ivory"><Photo shot={f.image} alt="" sizes="260px" ratio="4:5" maxWidth={640} focus={f.focus} className="group-hover:scale-[1.04]" /></div>
                <span className="link-draw mt-3 inline-block font-medium">{f.title}</span>
              </Link>
            </motion.div>
          ))}
        </div>
      </motion.div>
    </motion.div>
  );
}
