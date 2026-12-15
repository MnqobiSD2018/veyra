import type { Address, AddressDraft } from '@/types';
import { api } from './api';

const base = 'account/addresses/';

export const addressService = {
  list: () => api.get<Address[]>(base),
  save: ({ id, ...data }: AddressDraft) => (id ? api.patch<Address>(`${base}${id}/`, data) : api.post<Address>(base, data)),
  remove: (id: number) => api.delete<void>(`${base}${id}/`),
  makeDefault: (id: number) => api.post<Address>(`${base}${id}/make-default/`),
};
