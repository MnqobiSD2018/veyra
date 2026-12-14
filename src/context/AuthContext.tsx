import { createContext, useContext, useMemo, type ReactNode } from 'react';
import type { Address, User } from '@/types';
import { authService } from '@/services/auth';
import { useLocalStorage } from '@/hooks/useLocalStorage';

interface AuthValue {
  user: User | null;
  addresses: Address[];
  login: (email: string, password: string) => Promise<void>;
  register: (user: User, password: string) => Promise<void>;
  logout: () => void;
  updateUser: (user: User) => void;
  setAddresses: (next: Address[]) => void;
}
const AuthContext = createContext<AuthValue | null>(null);

/** Holds the simulated session. See services/auth.ts for what a real one needs. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useLocalStorage<User | null>('veyra.user', null);
  const [addresses, setAddresses] = useLocalStorage<Address[]>('veyra.addresses', []);
  const value = useMemo<AuthValue>(() => ({
    user, addresses, setAddresses,
    login: async (email, password) => setUser(await authService.login(email, password)),
    register: async (next, password) => setUser(await authService.register(next, password)),
    logout: () => setUser(null),
    updateUser: setUser,
  }), [user, addresses, setUser, setAddresses]);
  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth() {
  const v = useContext(AuthContext);
  if (!v) throw new Error('useAuth must be used inside AuthProvider');
  return v;
}
