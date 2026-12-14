import type { Shot } from '@/types';

/** Every photograph is served from Unsplash's image CDN, cropped and compressed at request time. */
const BASE = 'https://images.unsplash.com/photo-';

export interface ImageOptions { width: number; ratio?: string; quality?: number }

export function imageUrl(shot: Shot | string, { width, ratio, quality = 75 }: ImageOptions): string {
  const s: Shot = typeof shot === 'string' ? { id: shot } : shot;
  const q = new URLSearchParams({ auto: 'format', fit: 'crop', q: String(quality), w: String(width) });
  if (ratio) q.set('ar', ratio);
  if (s.zoom || s.x !== undefined || s.y !== undefined) {
    q.set('crop', 'focalpoint');
    q.set('fp-x', String(s.x ?? 0.5));
    q.set('fp-y', String(s.y ?? 0.5));
    if (s.zoom) q.set('fp-z', String(s.zoom));
  }
  return `${BASE}${s.id}?${q}`;
}

const WIDTHS = [240, 360, 480, 640, 828, 1080, 1440, 1920, 2400];

export const imageSrcSet = (shot: Shot | string, ratio?: string, maxWidth = 1440) =>
  WIDTHS.filter((w) => w <= maxWidth).map((w) => `${imageUrl(shot, { width: w, ratio })} ${w}w`).join(', ');

export const shotKey = (s: Shot) => `${s.id}-${s.zoom ?? 1}-${s.x ?? 0}-${s.y ?? 0}`;
