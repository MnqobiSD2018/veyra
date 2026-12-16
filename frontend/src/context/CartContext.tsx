import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { CartLine, CartLineRef, Product } from '@/types';
import { ApiError } from '@/services/api';
import { cartApi, type ServerCart } from '@/services/cart';
import { productCache } from '@/services/catalogue';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { variantStock } from '@/utils/stock';

/*
 * The bag is kept on the server. A tap updates the screen at once (so the add-to-bag animation never waits),
 * the request follows, and the server's answer replaces the estimate. Requests run one at a time, in order.
 * Whatever the server corrects (sold out, fewer left, a new price) is shown as a toast.
 */

const MAX_PER_LINE = 20; // matches the server
const OLD_BAG_KEY = 'veyra.cart'; // bags kept in the browser before Step 6, moved to the server once

interface CartValue {
  lines: CartLine[];
  /** True until the bag has been loaded from the server. */
  loading: boolean;
  count: number;
  subtotal: number;
  /** Returns how many will be added (an estimate the server then confirms); 0 when stock has run out. */
  add: (product: Product, colour: string, size: string, quantity: number) => number;
  setQuantity: (key: string, quantity: number) => void;
  remove: (key: string) => void;
  clear: () => void;
  /** Reload the bag from the server, e.g. after checkout changed it there. */
  refresh: () => void;
}

const CartContext = createContext<CartValue | null>(null);

const keyOf = (productId: string, colour: string, size: string) => `${productId}|${colour}|${size}`;
const imageOf = (p: Product, colour: string) => (p.colours.find((c) => c.name === colour) ?? p.colours[0]).images[0];

function fromServer(cart: ServerCart): CartLine[] {
  productCache.remember(cart.lines.map((l) => l.product));
  return cart.lines.map((l) => ({
    key: keyOf(l.productId, l.colour, l.size), id: l.id, productId: l.productId, colour: l.colour, size: l.size,
    quantity: l.quantity, product: l.product, image: imageOf(l.product, l.colour), unitPrice: l.unitPrice,
    lineTotal: l.lineTotal, max: l.available,
  }));
}

const withQuantity = (l: CartLine, quantity: number): CartLine => ({ ...l, quantity, lineTotal: l.unitPrice * quantity });

export function CartProvider({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const { toast } = useToast();
  const [lines, setLines] = useState<CartLine[]>([]);
  const [loading, setLoading] = useState(true);
  // Refs mirror state synchronously, so two quick taps never read a stale bag.
  const shown = useRef<CartLine[]>([]);
  const confirmed = useRef<CartLine[]>([]);
  const inFlight = useRef(0);
  const queue = useRef<Promise<unknown>>(Promise.resolve());

  const show = useCallback((next: CartLine[]) => { shown.current = next; setLines(next); }, []);

  const settle = useCallback((cart: ServerCart) => {
    confirmed.current = fromServer(cart);
    if (inFlight.current === 0) show(confirmed.current);
    cart.notices.forEach((n) => toast(n));
  }, [show, toast]);

  /** Show `optimistic` now, then run `call` after any earlier requests. On failure, go back to what the server last said. */
  const enqueue = useCallback((optimistic: CartLine[] | null, call: () => Promise<ServerCart>, onDone?: (cart: ServerCart) => void) => {
    if (optimistic) show(optimistic);
    inFlight.current++;
    queue.current = queue.current.then(call).then(
      (cart) => { inFlight.current--; settle(cart); onDone?.(cart); },
      (err: unknown) => {
        inFlight.current--;
        if (inFlight.current === 0) show(confirmed.current);
        toast(err instanceof ApiError ? err.message : 'We couldn’t update your bag. Please try again.');
      },
    );
  }, [show, settle, toast]);

  // Load the bag, and again whenever someone signs in or out (signing in merges the guest bag on the server).
  const userId = user?.id ?? null;
  useEffect(() => {
    if (!ready) return; // the first "who am I?" call also sets the CSRF cookie the bag needs
    let live = true;
    setLoading(true);
    queue.current = queue.current.then(() => cartApi.get()).then(
      async (cart) => {
        if (!live) return;
        settle(cart);
        await importOldBag(enqueue);
      },
      () => { if (live) toast('We couldn’t load your bag. Please refresh the page.'); },
    ).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [userId, ready, settle, enqueue, toast]);

  const idFor = (key: string) => confirmed.current.find((l) => l.key === key)?.id;

  const add = useCallback<CartValue['add']>((product, colour, size, quantity) => {
    const key = keyOf(product.id, colour, size);
    const current = shown.current.find((l) => l.key === key);
    const max = Math.min(variantStock(product, colour, size), MAX_PER_LINE);
    const adding = Math.max(0, Math.min(quantity, max - (current?.quantity ?? 0)));
    if (!adding) return 0;
    const next = current
      ? shown.current.map((l) => (l.key === key ? withQuantity(l, l.quantity + adding) : l))
      : [{ key, productId: product.id, colour, size, quantity: adding, product, image: imageOf(product, colour),
           unitPrice: product.price, lineTotal: product.price * adding, max }, ...shown.current];
    enqueue(next, () => cartApi.add(product.id, colour, size, adding), (cart) => {
      if (cart.added !== undefined && cart.added < adding) toast(`Only ${cart.added} more could be added: that’s all we have.`);
    });
    return adding;
  }, [enqueue, toast]);

  const setQuantity = useCallback((key: string, quantity: number) => {
    enqueue(shown.current.map((l) => (l.key === key ? withQuantity(l, quantity) : l)), () => {
      const id = idFor(key);
      return id ? cartApi.setQuantity(id, quantity) : cartApi.get();
    });
  }, [enqueue]);

  const remove = useCallback((key: string) => {
    enqueue(shown.current.filter((l) => l.key !== key), () => {
      const id = idFor(key);
      return id ? cartApi.remove(id) : cartApi.get();
    });
  }, [enqueue]);

  const clear = useCallback(() => enqueue([], () => cartApi.clear()), [enqueue]);
  const refresh = useCallback(() => enqueue(null, () => cartApi.get()), [enqueue]);

  const value = useMemo<CartValue>(() => ({
    lines,
    loading,
    count: lines.reduce((n, l) => n + l.quantity, 0),
    subtotal: lines.reduce((n, l) => n + l.lineTotal, 0),
    add, setQuantity, remove, clear, refresh,
  }), [lines, loading, add, setQuantity, remove, clear, refresh]);

  return <CartContext value={value}>{children}</CartContext>;
}

/** Bags kept in the browser before Step 6 are added to the server bag once, then forgotten. */
async function importOldBag(enqueue: (o: null, call: () => Promise<ServerCart>) => void) {
  let old: CartLineRef[] = [];
  try { old = JSON.parse(localStorage.getItem(OLD_BAG_KEY) ?? '[]') as CartLineRef[]; } catch { /* unreadable: drop it */ }
  localStorage.removeItem(OLD_BAG_KEY);
  for (const ref of Array.isArray(old) ? old : []) {
    if (ref?.productId && ref.colour && ref.size && ref.quantity > 0) {
      enqueue(null, () => cartApi.add(ref.productId, ref.colour, ref.size, Math.min(ref.quantity, MAX_PER_LINE)).catch(() => cartApi.get()));
    }
  }
}

export function useCart() {
  const v = useContext(CartContext);
  if (!v) throw new Error('useCart must be used inside CartProvider');
  return v;
}
