import { useEffect, useState } from 'react';
import type { Product } from '@/types';
import { getProduct } from '@/data/products';
import { read, write } from '@/utils/storage';

const KEY = 'veyra.recent';

/** Products viewed before this one. Recording the current one never changes the list on screen. */
export function useRecentlyViewed(currentId: string): Product[] {
  const [ids, setIds] = useState<string[]>([]);
  useEffect(() => {
    const previous = read<string[]>(KEY, []).filter((id) => id !== currentId);
    setIds(previous.slice(0, 4));
    write(KEY, [currentId, ...previous].slice(0, 9));
  }, [currentId]);
  return ids.map(getProduct).filter((p): p is Product => !!p);
}
