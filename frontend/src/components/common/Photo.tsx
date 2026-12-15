import { useCallback, useState } from 'react';
import type { Shot } from '@/types';
import { imageSrcSet, imageUrl } from '@/utils/image';
import { cn } from '@/utils/cn';
import { Mark } from './Logo';

interface Props {
  shot: Shot | string;
  alt: string;
  /** Crop requested from the CDN, e.g. "3:4". */
  ratio?: string;
  sizes: string;
  priority?: boolean;
  maxWidth?: number;
  focus?: string;
  className?: string;
}

/** Responsive photograph that fills its parent, fades in once decoded, and degrades to the brand mark. */
export function Photo({ shot, alt, ratio, sizes, priority, maxWidth = 1440, focus, className }: Props) {
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const check = useCallback((el: HTMLImageElement | null) => { if (el?.complete && el.naturalWidth) setState('ready'); }, []);

  if (state === 'error') {
    return <div role="img" aria-label={alt} className="absolute inset-0 grid place-items-center bg-beige text-champagne"><Mark /></div>;
  }
  return (
    <>
      {state === 'loading' && <span aria-hidden className="skeleton absolute inset-0" />}
      <img
        ref={check}
        src={imageUrl(shot, { width: 828, ratio })}
        srcSet={imageSrcSet(shot, ratio, maxWidth)}
        sizes={sizes}
        alt={alt}
        loading={priority ? 'eager' : 'lazy'}
        fetchPriority={priority ? 'high' : undefined}
        decoding="async"
        draggable={false}
        onLoad={() => setState('ready')}
        onError={() => setState('error')}
        style={focus ? { objectPosition: focus } : undefined}
        className={cn('absolute inset-0 size-full object-cover transition-[opacity,transform] duration-700 ease-veyra', state === 'loading' && 'opacity-0', className)}
      />
    </>
  );
}
