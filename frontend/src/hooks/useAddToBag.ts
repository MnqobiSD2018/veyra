import { useCallback } from 'react';
import type { Product } from '@/types';
import { useCart } from '@/context/CartContext';
import { useFlight } from '@/context/FlightContext';
import { useToast } from '@/context/ToastContext';

interface Request { product: Product; colour: string; size: string; quantity?: number; from?: Element | null }

/** Adds to the cart, flies the product image to the bag icon, then confirms. Returns false if stock ran out. */
export function useAddToBag() {
  const { add } = useCart();
  const { fly } = useFlight();
  const { toast } = useToast();

  return useCallback(({ product, colour, size, quantity = 1, from }: Request): boolean => {
    const added = add(product, colour, size, quantity);
    if (added === 0) {
      toast(`All ${product.stock} in stock are already in your bag.`);
      return false;
    }
    const image = (product.colours.find((c) => c.name === colour) ?? product.colours[0]).images[0];
    fly({ image, from, quantity: added, label: { name: product.name, colour, size } });
    return true;
  }, [add, fly, toast]);
}
