import { useRef, useState, type PointerEvent } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ZoomIn } from 'lucide-react';
import type { Shot } from '@/types';
import { Photo } from '@/components/common/Photo';
import { imageUrl, shotKey } from '@/utils/image';
import { EASE } from '@/utils/motion';
import { cn } from '@/utils/cn';

interface Props { images: Shot[]; name: string; frameRef: React.RefObject<HTMLDivElement | null> }

/** Thumbnails beside (desktop) or below (mobile). Tap or click to zoom; swipe to move between photographs. */
export function ProductGallery({ images, name, frameRef }: Props) {
  const [[index, direction], setView] = useState<[number, number]>([0, 0]);
  const [zoomed, setZoomed] = useState(false);
  const [origin, setOrigin] = useState('50% 50%');
  const press = useRef({ x: 0, y: 0 });
  const go = (i: number) => { setZoomed(false); setView([(i + images.length) % images.length, i > index ? 1 : -1]); };

  const track = (e: PointerEvent) => {
    const r = e.currentTarget.getBoundingClientRect();
    setOrigin(`${((e.clientX - r.left) / r.width) * 100}% ${((e.clientY - r.top) / r.height) * 100}%`);
  };

  return (
    <div className="flex flex-col gap-3 lg:flex-row-reverse lg:gap-4">
      <div ref={frameRef} className="relative aspect-[4/5] min-w-0 flex-1 overflow-hidden bg-ivory max-sm:-mx-4">
        <AnimatePresence initial={false} custom={direction}>
          <motion.div key={shotKey(images[index])} className={cn('absolute inset-0 bg-ivory', zoomed ? 'touch-none' : 'touch-pan-y')} initial={{ opacity: 0, x: direction * 36 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.5, ease: EASE }}
            drag={zoomed || images.length < 2 ? false : 'x'} dragConstraints={{ left: 0, right: 0 }} dragElastic={0.25}
            onDragEnd={(_, info) => { const flick = Math.abs(info.velocity.x) > 400 && Math.abs(info.offset.x) > 20; if (flick || Math.abs(info.offset.x) > 45) go(index + (info.offset.x < 0 ? 1 : -1)); }}
            onPointerDown={(e) => { press.current = { x: e.clientX, y: e.clientY }; }}
            onTap={(e) => {
              const p = e as globalThis.PointerEvent;
              // A swipe also ends in a "tap"; only a press that stayed put should zoom.
              if (Math.hypot(p.clientX - press.current.x, p.clientY - press.current.y) > 10) return;
              const r = frameRef.current!.getBoundingClientRect();
              setOrigin(`${((p.clientX - r.left) / r.width) * 100}% ${((p.clientY - r.top) / r.height) * 100}%`);
              setZoomed((z) => !z);
            }}
            onPointerMove={zoomed ? track : undefined} onPointerLeave={(e) => e.pointerType === 'mouse' && setZoomed(false)}
          >
            <div className={cn('absolute inset-0 transition-transform duration-500 ease-veyra', zoomed ? 'scale-[2.1] cursor-zoom-out' : 'cursor-zoom-in')} style={{ transformOrigin: origin }}>
              <Photo shot={images[index]} alt={`${name}, view ${index + 1} of ${images.length}`} ratio="4:5" sizes="(min-width:1024px) 48vw, 100vw" maxWidth={1920} priority className="mix-blend-multiply" />
            </div>
          </motion.div>
        </AnimatePresence>
        <button type="button" aria-pressed={zoomed} aria-label={zoomed ? 'Zoom out' : 'Zoom in'} onClick={() => { setOrigin('50% 50%'); setZoomed(!zoomed); }} className="absolute right-2 bottom-2 grid size-11 place-items-center bg-paper/90"><ZoomIn size={18} strokeWidth={1.4} /></button>
        <span aria-hidden className="absolute bottom-4 left-4 text-sm tabular-nums mix-blend-difference text-paper lg:hidden">{index + 1} / {images.length}</span>
      </div>

      {images.length > 1 && (
        <ul className="flex gap-2 lg:w-20 lg:flex-col lg:gap-3 xl:w-24" aria-label="Product photographs">
          {images.map((s, i) => (
            <li key={shotKey(s)} className="w-16 lg:w-full">
              <button type="button" aria-label={`View photograph ${i + 1}`} aria-current={i === index} onClick={() => i !== index && go(i)} className="relative block aspect-[4/5] w-full overflow-hidden bg-ivory">
                <img src={imageUrl(s, { width: 200, ratio: '4:5' })} alt="" className={cn('size-full object-cover mix-blend-multiply transition-opacity duration-300', i === index ? 'opacity-100' : 'opacity-60 hover:opacity-100')} />
                {i === index && <motion.span layoutId="thumb" className="absolute inset-x-0 bottom-0 h-[2px] bg-ink" transition={{ duration: 0.4, ease: EASE }} />}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
