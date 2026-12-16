import type { Product } from '@/types';
import { api } from './api';

/* The bag and the wishlist live on the server (Step 6). Guests have them too, tied to their browser session;
   signing in merges a guest's into the account's. Prices and stock always come from the server. */

export interface ServerLine {
  id: number; productId: string; colour: string; size: string; sku: string; quantity: number;
  unitPrice: number; lineTotal: number; available: number; product: Product;
}
export interface ServerCart {
  lines: ServerLine[]; count: number; subtotal: number; currency: string;
  /** What the server changed since the bag was last shown (sold out, fewer left, new price). Show once. */
  notices: string[];
  /** On add: how many were actually added. */
  added?: number;
}
export interface ServerWishlist { ids: string[]; products: Product[] }

export const cartApi = {
  get: () => api.get<ServerCart>('cart/'),
  add: (productId: string, colour: string, size: string, quantity: number) =>
    api.post<ServerCart>('cart/items/', { productId, colour, size, quantity }),
  setQuantity: (id: number, quantity: number) => api.patch<ServerCart>(`cart/items/${id}/`, { quantity }),
  remove: (id: number) => api.delete<ServerCart>(`cart/items/${id}/`),
  clear: () => api.delete<ServerCart>('cart/'),
};

export const wishlistApi = {
  get: () => api.get<ServerWishlist>('wishlist/'),
  save: (productId: string) => api.post<ServerWishlist>('wishlist/', { productId }),
  remove: (productId: string) => api.delete<ServerWishlist>(`wishlist/${productId}/`),
};
