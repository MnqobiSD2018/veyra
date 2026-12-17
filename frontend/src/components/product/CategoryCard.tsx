import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowRight } from 'lucide-react';
import type { Tile } from '@/services/content';
import { Photo } from '@/components/common/Photo';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

/** A "Shop by category" tile. Tiles are edited in the admin (apps/content), so any page can be linked. */
export function CategoryCard({ tile: c, className, sizes, delay = 0, large }: { tile: Tile; className?: string; sizes: string; delay?: number; large?: boolean }) {
  return (
    <motion.div className={className} initial={{ clipPath: 'inset(0 0 100% 0)' }} whileInView={{ clipPath: 'inset(0 0 0% 0)' }} viewport={{ once: true, amount: 0.1 }} transition={{ duration: 1, ease: EASE, delay }}>
      <Link to={c.link} className="group on-dark relative block size-full overflow-hidden bg-beige">
        <Photo shot={c.photo} alt="" sizes={sizes} focus={c.focus || undefined} className="duration-[1200ms] group-hover:scale-[1.05]" />
        <span aria-hidden className="absolute inset-x-0 bottom-0 h-3/5 bg-linear-to-t from-ink/65 to-transparent" />
        <span className="absolute inset-x-0 bottom-0 flex flex-col items-start p-4 text-paper sm:p-5 lg:p-6">
          <span className={cn('display', large ? 'text-[clamp(1.75rem,4.5vw,3.5rem)]' : 'text-[clamp(1.4rem,2.3vw,2rem)]')}>{c.title}</span>
          <span className="mt-1.5 flex items-center gap-2 text-sm font-medium transition-transform duration-500 ease-veyra lg:translate-y-1 lg:opacity-85 lg:group-hover:translate-y-0 lg:group-hover:opacity-100">
            Shop now<ArrowRight size={15} strokeWidth={1.5} className="transition-transform duration-500 ease-veyra group-hover:translate-x-1.5" />
          </span>
        </span>
      </Link>
    </motion.div>
  );
}
