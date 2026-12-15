import type { Product } from '@/types';

/** Pieces left in one colour and size. */
export const variantStock = (p: Product, colour: string, size: string) =>
  p.variants.find((v) => v.colour === colour && v.size === size)?.stock ?? 0;
