import type { User } from '@/types';
import { api } from './api';

/**
 * Accounts, backed by the VEYRA API (Django sessions in an HttpOnly cookie).
 * Nothing about the session is stored in the browser's own storage; the server is the only source of truth.
 */

interface UserEnvelope { user: User | null }

export interface Registration {
  firstName: string; lastName: string; email: string; phone: string;
  password: string; passwordConfirm: string; acceptTerms: boolean;
}

export interface ProfileUpdate { firstName?: string; lastName?: string; email?: string; phone?: string; currentPassword?: string }

export const authService = {
  config: () => api.get<{ googleClientId: string | null }>('auth/config/'),
  me: async () => (await api.get<UserEnvelope>('auth/me/')).user,
  login: async (email: string, password: string, remember: boolean) => (await api.post<UserEnvelope>('auth/login/', { email, password, remember })).user!,
  register: async (data: Registration) => (await api.post<UserEnvelope>('auth/register/', data)).user!,
  google: async (credential: string) => (await api.post<UserEnvelope>('auth/google/', { credential })).user!,
  logout: () => api.post<void>('auth/logout/'),
  updateProfile: async (data: ProfileUpdate) => (await api.patch<UserEnvelope>('auth/me/', data)).user!,
  changePassword: (currentPassword: string, newPassword: string) => api.post<void>('auth/password/change/', { currentPassword, newPassword }),
  requestPasswordReset: (email: string) => api.post<void>('auth/password/reset/', { email }),
  confirmPasswordReset: (uid: string, token: string, password: string, passwordConfirm: string) =>
    api.post<void>('auth/password/reset/confirm/', { uid, token, password, passwordConfirm }),
  verifyEmail: async (uid: string, token: string) => (await api.post<UserEnvelope>('auth/email/verify/', { uid, token })).user,
  resendVerification: () => api.post<void>('auth/email/verify/resend/'),
};
