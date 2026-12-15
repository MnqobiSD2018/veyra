import { createContext, useCallback, useContext, useMemo, useRef, type ReactNode } from 'react';
import type { CartLine, CartLineRef, Product } from '@/types';
import { getProduct } from '@/data/products';
import { useLocalStorage } from '@/hooks/useLocalStorage';

interface CartValue {
  lines: CartLine[];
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

  const commit = useCallback((next: CartLineRef[]) => { latest.current = next; setRefs(next); }, [setRefs]);

  const add = useCallback<CartValue['add']>((product, colour, size, quantity) => {
    const cart = latest.current;
    const inBag = cart.filter((l) => l.productId === product.id).reduce((n, l) => n + l.quantity, 0);
    const adding = Math.max(0, Math.min(quantity, product.stock - inBag));
    if (!adding) return 0;
    const key = `${product.id}|${colour}|${size}`;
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
      const product = getProduct(ref.productId);
      if (!product) return [];
      const others = refs.filter((l) => l.productId === ref.productId && l.key !== ref.key).reduce((n, l) => n + l.quantity, 0);
      const image = (product.colours.find((c) => c.name === ref.colour) ?? product.colours[0]).images[0];
      return [{ ...ref, product, image, lineTotal: product.price * ref.quantity, max: product.stock - others }];
    });
    return {
      lines,
      count: lines.reduce((n, l) => n + l.quantity, 0),
      subtotal: lines.reduce((n, l) => n + l.lineTotal, 0),
      add, setQuantity, remove, clear,
    };
  }, [refs, add, setQuantity, remove, clear]);

  return <CartContext value={value}>{children}</CartContext>;
}

export function useCart() {
  const v = useContext(CartContext);
  if (!v) throw new Error('useCart must be used inside CartProvider');
  return v;
}
