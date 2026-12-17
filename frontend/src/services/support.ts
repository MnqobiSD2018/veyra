import { api } from './api';

/* Conversations with VEYRA's support team: questions, refund requests and disputes about a delivery. */

export type TicketStatus = 'open' | 'pending' | 'resolved' | 'closed';
export interface TicketSummary {
  number: string; audience: 'customer' | 'seller'; kind: string; kindLabel: string; subject: string;
  status: TicketStatus; statusLabel: string; orderNumber: string | null; shipmentNumber: string | null;
  createdAt: string; lastMessageAt: string; resolvedAt: string | null;
}
export interface TicketMessage { id: number; role: 'customer' | 'seller' | 'staff'; author: string; body: string; createdAt: string }
export interface Ticket extends TicketSummary { resolution: string; messages: TicketMessage[]; canReply: boolean; isDispute: boolean }
export interface Choice { value: string; label: string }
export interface SupportOptions { customer: Choice[]; seller: Choice[]; problems: Choice[] }
export interface NewTicket { kind: string; subject: string; message: string; orderNumber?: string; shipmentNumber?: string; problem?: string }
export interface Opened { number: string; link: string }

const base = (audience: 'customer' | 'seller') => (audience === 'seller' ? { audience: 'seller' } : undefined);

export const supportApi = {
  options: () => api.get<SupportOptions>('support/options/'),
  contact: (body: NewTicket & { name?: string; email?: string }) => api.post<Opened>('support/contact/', body),
  list: (audience: 'customer' | 'seller' = 'customer') => api.get<{ count: number; results: TicketSummary[] }>('support/tickets/', base(audience)),
  open: (body: NewTicket, audience: 'customer' | 'seller' = 'customer') => api.post<Opened>('support/tickets/', body, { query: base(audience) }),
  get: (number: string, audience: 'customer' | 'seller' = 'customer') => api.get<Ticket>(`support/tickets/${encodeURIComponent(number)}/`, base(audience)),
  reply: (number: string, body: string, audience: 'customer' | 'seller' = 'customer') =>
    api.post<Ticket>(`support/tickets/${encodeURIComponent(number)}/reply/`, { body }, { query: base(audience) }),
  close: (number: string, audience: 'customer' | 'seller' = 'customer') =>
    api.post<Ticket>(`support/tickets/${encodeURIComponent(number)}/close/`, undefined, { query: base(audience) }),
  guest: (number: string, key: string) => api.get<Ticket>(`support/guest/${encodeURIComponent(number)}/`, { key }),
  guestReply: (number: string, key: string, body: string) => api.post<Ticket>(`support/guest/${encodeURIComponent(number)}/`, { body }, { query: { key } }),
};
