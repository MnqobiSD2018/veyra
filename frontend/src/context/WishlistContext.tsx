import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { Product } from '@/types';
import { ApiError } from '@/services/api';
import { wishlistApi, type ServerWishlist } from '@/services/cart';
import { productCache } from '@/services/catalogue';
import { useProductLookup } from '@/hooks/useProductLookup';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';

/* Saved pieces live on the server. The heart changes at once; the request follows, and a failure puts it back. */

const OLD_LIST_KEY = 'veyra.wishlist'; // lists kept in the browser before Step 6, moved to the server once

interface WishlistValue { items: Product[]; has: (id: string) => boolean; toggle: (id: string) => void }
const WishlistContext = createContext<WishlistValue | null>(null);

export function WishlistProvider({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const { toast } = useToast();
  const [ids, setIds] = useState<string[]>([]);
  const idsRef = useRef(ids);
  const confirmed = useRef<string[]>([]);
  const inFlight = useRef(0);
  const queue = useRef<Promise<unknown>>(Promise.resolve());

  const show = useCallback((next: string[]) => { idsRef.current = next; setIds(next); }, []);
  const settle = useCallback((list: ServerWishlist) => {
    productCache.remember(list.products);
    confirmed.current = list.ids;
    if (inFlight.current === 0) show(list.ids);
  }, [show]);

  const enqueue = useCallback((optimistic: string[] | null, call: () => Promise<ServerWishlist>) => {
    if (optimistic) show(optimistic);
    inFlight.current++;
    queue.current = queue.current.then(call).then(
      (list) => { inFlight.current--; settle(list); },
      (err: unknown) => {
        inFlight.current--;
        if (inFlight.current === 0) show(confirmed.current);
        toast(err instanceof ApiError ? err.message : 'We couldn’t update your wishlist. Please try again.');
      },
    );
  }, [show, settle, toast]);

  const userId = user?.id ?? null;
  useEffect(() => {
    if (!ready) return;
    let live = true;
    queue.current = queue.current.then(() => wishlistApi.get()).then((list) => {
      if (!live) return;
      settle(list);
      let old: string[] = [];
      try { old = JSON.parse(localStorage.getItem(OLD_LIST_KEY) ?? '[]') as string[]; } catch { /* unreadable: drop it */ }
      localStorage.removeItem(OLD_LIST_KEY);
      for (const id of Array.isArray(old) ? old : []) {
        if (typeof id === 'string' && !list.ids.includes(id)) enqueue(null, () => wishlistApi.save(id).catch(() => wishlistApi.get()));
      }
    }, () => { /* the bag already says the server is unreachable */ });
    return () => { live = false; };
  }, [userId, ready, settle, enqueue]);

  const toggle = useCallback((id: string) => {
    const saved = idsRef.current.includes(id);
    enqueue(saved ? idsRef.current.filter((x) => x !== id) : [id, ...idsRef.current],
      () => (saved ? wishlistApi.remove(id) : wishlistApi.save(id)));
  }, [enqueue]);

  // Pieces no longer on sale stay saved on the server but are not shown.
  const lookup = useProductLookup(ids);
  const value = useMemo<WishlistValue>(() => ({
    items: ids.map(lookup.get).filter((p): p is Product => !!p),
    has: (id) => ids.includes(id),
    toggle,
  }), [ids, toggle, lookup.version]); // eslint-disable-line react-hooks/exhaustive-deps
  return <WishlistContext value={value}>{children}</WishlistContext>;
}

export function useWishlist() {
  const v = useContext(WishlistContext);
  if (!v) throw new Error('useWishlist must be used inside WishlistProvider');
  return v;
}
