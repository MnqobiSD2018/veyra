import { createContext, useCallback, useContext, useMemo, useRef, type ReactNode } from 'react';
import type { CartLine, CartLineRef, Product } from '@/types';
import { useProductLookup } from '@/hooks/useProductLookup';
import { variantStock } from '@/utils/stock';
import { useLocalStorage } from '@/hooks/useLocalStorage';

interface CartValue {
  lines: CartLine[];
  /** True until every piece in the bag has been loaded from the catalogue. */
  loading: boolean;
  count: number;
  subtotal: number;
  /** Returns how many were added; fewer than asked (or 0) when stock runs out. */
  add: (product: Product, colour: string, size: string, quantity: number) => number;
  setQuantity: (key: string, quantity: number) => void;
  remove: (key: string) => void;
  clear: () => void;
}

const CartContext = createContext<CartValue | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const [refs, setRefs] = useLocalStorage<CartLineRef[]>('veyra.cart', []);
  // Mirrors state synchronously so two quick clicks cannot both read a stale cart.
  const latest = useRef(refs);
  latest.current = refs;

  const lookup = useProductLookup([...new Set(refs.map((r) => r.productId))]);
  const commit = useCallback((next: CartLineRef[]) => { latest.current = next; setRefs(next); }, [setRefs]);

  const add = useCallback<CartValue['add']>((product, colour, size, quantity) => {
    const cart = latest.current;
    // Stock is counted per colour and size: three left in black M says nothing about ivory M.
    const key = `${product.id}|${colour}|${size}`;
    const inBag = cart.filter((l) => l.key === key).reduce((n, l) => n + l.quantity, 0);
    const adding = Math.max(0, Math.min(quantity, variantStock(product, colour, size) - inBag));
    if (!adding) return 0;
    commit(cart.some((l) => l.key === key)
      ? cart.map((l) => (l.key === key ? { ...l, quantity: l.quantity + adding } : l))
      : [{ key, productId: product.id, colour, size, quantity: adding }, ...cart]);
    return adding;
  }, [commit]);

  const setQuantity = useCallback((key: string, quantity: number) =>
    commit(latest.current.map((l) => (l.key === key ? { ...l, quantity } : l))), [commit]);
  const remove = useCallback((key: string) => commit(latest.current.filter((l) => l.key !== key)), [commit]);
  const clear = useCallback(() => commit([]), [commit]);

  const value = useMemo<CartValue>(() => {
    const lines = refs.flatMap<CartLine>((ref) => {
      const product = lookup.get(ref.productId);
      if (!product) return [];
      const image = (product.colours.find((c) => c.name === ref.colour) ?? product.colours[0]).images[0];
      return [{ ...ref, product, image, lineTotal: product.price * ref.quantity, max: variantStock(product, ref.colour, ref.size) }];
    });
    return {
      lines,
      loading: lookup.loading,
      count: lines.reduce((n, l) => n + l.quantity, 0),
      subtotal: lines.reduce((n, l) => n + l.lineTotal, 0),
      add, setQuantity, remove, clear,
    };
  }, [refs, add, setQuantity, remove, clear, lookup.loading, lookup.version]); // eslint-disable-line react-hooks/exhaustive-deps

  return <CartContext value={value}>{children}</CartContext>;
}

export function useCart() {
  const v = useContext(CartContext);
  if (!v) throw new Error('useCart must be used inside CartProvider');
  return v;
}
