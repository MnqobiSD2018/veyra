import { api } from './api';

export interface Notice { id: number; kind: string; category: string; title: string; body: string; link: string; createdAt: string; read: boolean }
export interface Preference { category: string; label: string; help: string; audience: 'customer' | 'seller' | 'staff'; optional: boolean; email: boolean }

/** Fired after notifications are read, so the bell can update. */
export const NOTICES_READ_EVENT = 'veyra:notices-read';

export const notificationsApi = {
  list: (page = 1, unread = false) => api.get<{ count: number; next: string | null; unread: number; results: Notice[] }>('account/notifications/', { page, unread: unread ? 1 : undefined }),
  unread: () => api.get<{ unread: number }>('account/notifications/unread/'),
  read: (ids?: number[]) => api.post<{ unread: number }>('account/notifications/read/', ids ? { ids } : {}).then((r) => {
    window.dispatchEvent(new CustomEvent(NOTICES_READ_EVENT, { detail: r.unread }));
    return r;
  }),
  preferences: () => api.get<Preference[]>('account/notification-preferences/'),
  setPreferences: (changes: Record<string, boolean>) => api.put<Preference[]>('account/notification-preferences/', { changes }),
};

/** Links in notifications are paths on this site, or the Django admin for staff until the staff dashboard. */
export const isExternal = (link: string) => /^https?:\/\//.test(link);
