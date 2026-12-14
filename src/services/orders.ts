import type { Order } from '@/types';
import { sampleOrders } from '@/data/orders';
import { read, write } from '@/utils/storage';

const KEY = 'veyra.orders';

export const getPlacedOrders = () => read<Order[]>(KEY, []);
export const getOrders = (): Order[] => [...getPlacedOrders(), ...sampleOrders];
export const findOrder = (id = ''): Order | undefined => {
  const q = id.trim().toUpperCase();
  return getOrders().find((o) => o.id === q || o.id === `VY-${q}`);
};
export const saveOrder = (order: Order) => write(KEY, [order, ...getPlacedOrders()]);
export const newOrderId = () => `VY-${300000 + Math.floor(Math.random() * 600000)}`;

/** Adds working days, skipping Sundays. */
export function estimateDelivery(days: number): string {
  const d = new Date();
  for (let left = days; left > 0;) {
    d.setDate(d.getDate() + 1);
    if (d.getDay() !== 0) left--;
  }
  d.setHours(17, 0, 0, 0);
  return d.toISOString();
}
