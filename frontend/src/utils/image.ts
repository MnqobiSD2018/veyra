import type { Shot } from '@/types';

/**
 * Photographs come from two places. Uploaded product photos (ids starting with /media/) are processed by VEYRA
 * into 3:4 WebP files at fixed widths. The sample catalogue's photographs come from Unsplash's image CDN, cropped and
 * compressed at request time.
 */
const BASE = 'https://images.unsplash.com/photo-';
/** The widths VEYRA writes for each uploaded product photo (apps/imaging/providers/base.py) and for site content
 * photographs such as the homepage hero (apps/content/images.py). */
const PRODUCT_WIDTHS = [480, 828, 1080, 1440];
const CONTENT_WIDTHS = [640, 1080, 1440, 1920];
const isLocal = (id: string) => id.startsWith('/media/');
const widthsFor = (id: string) => (id.startsWith('/media/content/') ? CONTENT_WIDTHS : PRODUCT_WIDTHS);
/** Where processed photos are served from. Empty means this site's own /media/ path; in production with object
 * storage it is the bucket's public or CDN address, matching the API's MEDIA_PUBLIC_URL. */
const MEDIA_BASE = (import.meta.env.VITE_MEDIA_BASE_URL ?? '').replace(/\/+$/, '');
const localUrl = (id: string, width: number) => {
  const ws = widthsFor(id);
  const file = `${id}-${ws.find((w) => w >= width) ?? ws[ws.length - 1]}.webp`;
  return MEDIA_BASE ? `${MEDIA_BASE}/${file.slice('/media/'.length)}` : file;
};

export interface ImageOptions { width: number; ratio?: string; quality?: number }

export function imageUrl(shot: Shot | string, { width, ratio, quality = 75 }: ImageOptions): string {
  const s: Shot = typeof shot === 'string' ? { id: shot } : shot;
  if (isLocal(s.id)) return localUrl(s.id, width);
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

export function imageSrcSet(shot: Shot | string, ratio?: string, maxWidth = 1440): string {
  const id = typeof shot === 'string' ? shot : shot.id;
  if (isLocal(id)) {
    const ws = widthsFor(id);
    return ws.filter((w) => w <= Math.max(maxWidth, ws[0])).map((w) => `${id}-${w}.webp ${w}w`).join(', ');
  }
  return WIDTHS.filter((w) => w <= maxWidth).map((w) => `${imageUrl(shot, { width: w, ratio })} ${w}w`).join(', ');
}

export const shotKey = (s: Shot) => `${s.id}-${s.zoom ?? 1}-${s.x ?? 0}-${s.y ?? 0}`;
