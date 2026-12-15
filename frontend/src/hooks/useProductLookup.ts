import { useEffect, useSyncExternalStore } from 'react';
import { productCache, requestProducts } from '@/services/catalogue';

/** Products by id from the shared cache, fetching any not seen yet. `version` changes whenever the cache does. */
export function useProductLookup(ids: string[]) {
  const version = useSyncExternalStore(productCache.subscribe, productCache.version);
  const key = ids.join(',');
  useEffect(() => { requestProducts(key ? key.split(',') : []); }, [key]);
  return { get: productCache.get, loading: ids.some((id) => !productCache.known(id)), version };
}
