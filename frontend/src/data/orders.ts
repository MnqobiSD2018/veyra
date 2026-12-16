import type { OrderStage } from '@/services/orders';

export const stages: { id: OrderStage; label: string; note: string }[] = [
  { id: 'placed', label: 'Order Placed', note: 'We have your order and are holding your pieces.' },
  { id: 'confirmed', label: 'Payment Confirmed', note: 'Payment received and verified.' },
  { id: 'processing', label: 'Processing', note: 'Picked, checked and wrapped.' },
  { id: 'dispatched', label: 'Dispatched', note: 'On its way with the courier.' },
  { id: 'delivered', label: 'Delivered', note: 'Handed over at the door.' },
];
export const stageIndex = (s: OrderStage) => stages.findIndex((x) => x.id === s);
