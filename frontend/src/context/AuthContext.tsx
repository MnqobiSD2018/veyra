import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { Address, AddressDraft, User } from '@/types';
import { authService, type ProfileUpdate, type Registration } from '@/services/auth';
import { addressService } from '@/services/addresses';
import { SIGNED_OUT_EVENT } from '@/services/api';

interface AuthValue {
  /** The signed-in user, or null. Only meaningful once `ready` is true. */
  user: User | null;
  /** False until the first "who am I?" answer arrives, so pages don't bounce signed-in users to the login page. */
  ready: boolean;
  googleClientId: string | null;
  addresses: Address[];
  login: (email: string, password: string, remember: boolean) => Promise<void>;
  register: (data: Registration) => Promise<void>;
  loginWithGoogle: (credential: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: (user: User | null) => void;
  updateProfile: (data: ProfileUpdate) => Promise<User>;
  saveAddress: (draft: AddressDraft) => Promise<Address>;
  removeAddress: (id: number) => Promise<void>;
  makeDefaultAddress: (id: number) => Promise<void>;
}
const AuthContext = createContext<AuthValue | null>(null);

/** Keys the simulated version of the app used. Cleared once so stale data can't be mistaken for an account. */
const LEGACY_KEYS = ['veyra.user', 'veyra.addresses'];

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [googleClientId, setGoogleClientId] = useState<string | null>(null);
  const [addresses, setAddresses] = useState<Address[]>([]);

  const loadAddresses = useCallback(async (u: User | null) => {
    setAddresses(u ? await addressService.list().catch(() => []) : []);
  }, []);

  /** Addresses arrive with the user, never after, so pages that read both (checkout) see them together. */
  const signedIn = useCallback(async (u: User | null) => {
    const list = u ? await addressService.list().catch(() => []) : [];
    setAddresses(list);
    setUser(u);
  }, []);

  useEffect(() => {
    LEGACY_KEYS.forEach((k) => { try { localStorage.removeItem(k); } catch { /* storage blocked */ } });
    let live = true;
    Promise.all([authService.me().catch(() => null), authService.config().catch(() => ({ googleClientId: null }))])
      .then(async ([u, config]) => {
        if (!live) return;
        setGoogleClientId(config.googleClientId);
        await signedIn(u);
      })
      .finally(() => live && setReady(true));
    const onSignedOut = () => { setUser(null); setAddresses([]); };
    window.addEventListener(SIGNED_OUT_EVENT, onSignedOut);
    return () => { live = false; window.removeEventListener(SIGNED_OUT_EVENT, onSignedOut); };
  }, [signedIn]);

  const value = useMemo<AuthValue>(() => ({
    user, ready, googleClientId, addresses, setUser,
    login: async (email, password, remember) => signedIn(await authService.login(email, password, remember)),
    register: async (data) => signedIn(await authService.register(data)),
    loginWithGoogle: async (credential) => signedIn(await authService.google(credential)),
    logout: async () => {
      await authService.logout().catch(() => undefined);
      setUser(null);
      setAddresses([]);
    },
    refreshUser: async () => setUser(await authService.me()),
    updateProfile: async (data) => {
      const next = await authService.updateProfile(data);
      setUser(next);
      return next;
    },
    saveAddress: async (draft) => {
      const saved = await addressService.save(draft);
      await loadAddresses(user); // the server may have moved the default
      return saved;
    },
    removeAddress: async (id) => {
      await addressService.remove(id);
      await loadAddresses(user);
    },
    makeDefaultAddress: async (id) => {
      await addressService.makeDefault(id);
      await loadAddresses(user);
    },
  }), [user, ready, googleClientId, addresses, signedIn, loadAddresses]);
  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth() {
  const v = useContext(AuthContext);
  if (!v) throw new Error('useAuth must be used inside AuthProvider');
  return v;
}
