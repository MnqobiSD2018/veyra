import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';

export type Panel = 'bag' | 'search' | 'menu' | null;
interface UIValue { panel: Panel; open: (p: Panel) => void; close: () => void }
const UIContext = createContext<UIValue | null>(null);

/** Which site-wide panel is open. Only one can be at a time. */
export function UIProvider({ children }: { children: ReactNode }) {
  const [panel, setPanel] = useState<Panel>(null);
  const value = useMemo<UIValue>(() => ({ panel, open: setPanel, close: () => setPanel(null) }), [panel]);
  return <UIContext value={value}>{children}</UIContext>;
}

export function useUI() {
  const v = useContext(UIContext);
  if (!v) throw new Error('useUI must be used inside UIProvider');
  return v;
}
