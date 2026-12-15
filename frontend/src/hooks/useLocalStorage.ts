import { useEffect, useState } from 'react';
import { read, write } from '@/utils/storage';

/** useState that survives reloads and stays in step across browser tabs. */
export function useLocalStorage<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => read(key, initial));
  useEffect(() => write(key, value), [key, value]);
  useEffect(() => {
    const sync = (e: StorageEvent) => {
      if (e.key !== key || !e.newValue) return;
      try { setValue(JSON.parse(e.newValue)); } catch { /* ignore malformed values */ }
    };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, [key]);
  return [value, setValue] as const;
}
