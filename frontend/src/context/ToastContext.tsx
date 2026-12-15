import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { ToastNotification, type ToastItem } from '@/components/common/ToastNotification';

interface ToastValue { toast: (message: string, action?: ToastItem['action']) => void }
const ToastContext = createContext<ToastValue | null>(null);
let nextId = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((cur) => cur.filter((t) => t.id !== id)), []);
  const toast = useCallback<ToastValue['toast']>((message, action) => {
    const id = ++nextId;
    setItems((cur) => [...cur.slice(-1), { id, message, action }]);
    setTimeout(() => dismiss(id), action ? 5500 : 3200);
  }, [dismiss]);
  const value = useMemo(() => ({ toast }), [toast]);
  return (
    <ToastContext value={value}>
      {children}
      <ToastNotification items={items} onDismiss={dismiss} />
    </ToastContext>
  );
}

export function useToast() {
  const v = useContext(ToastContext);
  if (!v) throw new Error('useToast must be used inside ToastProvider');
  return v;
}
