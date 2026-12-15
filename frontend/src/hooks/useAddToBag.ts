import { useCallback } from 'react';
import type { Product } from '@/types';
import { useCart } from '@/context/CartContext';
import { useFlight } from '@/context/FlightContext';
import { useToast } from '@/context/ToastContext';
import { variantStock } from '@/utils/stock';

interface Request { product: Product; colour: string; size: string; quantity?: number; from?: Element | null }

/** Adds to the cart, flies the product image to the bag icon, then confirms. Returns false if stock ran out. */
export function useAddToBag() {
  const { add } = useCart();
  const { fly } = useFlight();
  const { toast } = useToast();

  return useCallback(({ product, colour, size, quantity = 1, from }: Request): boolean => {
    const added = add(product, colour, size, quantity);
    if (added === 0) {
      const left = variantStock(product, colour, size);
      toast(left ? `All ${left} in ${colour}, size ${size}, are already in your bag.` : `${colour} in size ${size} is sold out.`);
      return false;
    }
    const image = (product.colours.find((c) => c.name === colour) ?? product.colours[0]).images[0];
    fly({ image, from, quantity: added, label: { name: product.name, colour, size } });
    return true;
  }, [add, fly, toast]);
}
