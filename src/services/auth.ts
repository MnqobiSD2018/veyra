import type { User } from '@/types';

/**
 * Simulated sign-in. This is NOT authentication: there is no server, nothing is verified,
 * and passwords are deliberately discarded rather than stored. Replace `authService` with
 * calls to a real backend (sessions, password hashing, rate limiting) before launch.
 */
export interface AuthService {
  login: (email: string, password: string) => Promise<User>;
  register: (user: User, password: string) => Promise<User>;
}

const wait = () => new Promise((r) => setTimeout(r, 700));

export const authService: AuthService = {
  async login(email) {
    await wait();
    const local = email.split('@')[0].replace(/[^a-z]+/gi, ' ').trim().split(' ')[0] || 'Guest';
    return { firstName: local[0].toUpperCase() + local.slice(1), lastName: '', email, phone: '' };
  },
  async register(user) {
    await wait();
    return user;
  },
};
