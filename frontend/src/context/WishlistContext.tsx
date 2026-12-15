import { createContext, useContext, useMemo, type ReactNode } from 'react';
import type { Product } from '@/types';
import { useProductLookup } from '@/hooks/useProductLookup';
import { useLocalStorage } from '@/hooks/useLocalStorage';

interface WishlistValue { items: Product[]; has: (id: string) => boolean; toggle: (id: string) => void }
const WishlistContext = createContext<WishlistValue | null>(null);

export function WishlistProvider({ children }: { children: ReactNode }) {
  const [ids, setIds] = useLocalStorage<string[]>('veyra.wishlist', []);
  const lookup = useProductLookup(ids);
  const value = useMemo<WishlistValue>(() => ({
    items: ids.map(lookup.get).filter((p): p is Product => !!p),
    has: (id) => ids.includes(id),
    toggle: (id) => setIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [id, ...cur])),
  }), [ids, setIds, lookup.version]); // eslint-disable-line react-hooks/exhaustive-deps
  return <WishlistContext value={value}>{children}</WishlistContext>;
}

export function useWishlist() {
  const v = useContext(WishlistContext);
  if (!v) throw new Error('useWishlist must be used inside WishlistProvider');
  return v;
}
