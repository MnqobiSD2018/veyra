import type { Order, OrderItem, OrderStage } from '@/types';

export const stages: { id: OrderStage; label: string; note: string }[] = [
  { id: 'placed', label: 'Order Placed', note: 'We have your order.' },
  { id: 'confirmed', label: 'Payment Confirmed', note: 'Payment received and verified.' },
  { id: 'processing', label: 'Processing', note: 'Picked, checked and wrapped.' },
  { id: 'dispatched', label: 'Dispatched', note: 'On its way with the courier.' },
  { id: 'delivered', label: 'Delivered', note: 'Handed over at the door.' },
];
export const stageIndex = (s: OrderStage) => stages.findIndex((x) => x.id === s);

const ago = (days: number, hour = 10) => {
  const d = new Date();
  d.setDate(d.getDate() - days);
  d.setHours(hour, 24, 0, 0);
  return d.toISOString();
};
/** The pieces in the sample orders: style code, first colour and price when the samples were written. */
const PIECES: Record<string, [id: string, colour: string, price: number]> = {
  'elia-relaxed-suit-jacket': ['vy-001', 'Sand', 198],
  'kariba-linen-camp-shirt': ['vy-025', 'Ivory', 58],
  'linear-38': ['vy-055', 'Taupe', 145],
  'lyra-pointed-pump': ['vy-033', 'Black', 132],
};
const item = (slug: string, size: string, quantity = 1, colour?: string): OrderItem => {
  const [productId, first, unitPrice] = PIECES[slug];
  return { productId, colour: colour ?? first, size, quantity, unitPrice };
};
const customer = { fullName: 'Sample Customer', email: 'sample@veyra.example', phone: '077 000 0000' };
const address = { line1: '12 Sample Avenue', suburb: 'Avondale', city: 'Harare' };

const build = (o: Omit<Order, 'subtotal' | 'total' | 'customer' | 'address'>): Order => {
  const subtotal = o.items.reduce((n, i) => n + i.unitPrice * i.quantity, 0);
  return { ...o, subtotal, total: subtotal + o.deliveryFee, customer, address };
};

/** Sample orders, dated relative to today so the timelines always look current. */
export const sampleOrders: Order[] = [
  build({
    id: 'VY-204817', placedAt: ago(1, 8), stage: 'processing',
    timeline: { placed: ago(1, 8), confirmed: ago(1, 9), processing: ago(0, 0) },
    items: [item('kariba-linen-camp-shirt', 'L', 2, 'Navy')],
    deliveryFee: 8, deliveryMethod: 'Nationwide courier', paymentMethod: 'EcoCash', estimated: ago(-3, 17),
  }),
  build({
    id: 'VY-203366', placedAt: ago(3), stage: 'dispatched', courier: 'Nationwide courier',
    timeline: { placed: ago(3), confirmed: ago(3, 11), processing: ago(2, 9), dispatched: ago(1, 15) },
    items: [item('elia-relaxed-suit-jacket', 'M'), item('lyra-pointed-pump', '38')],
    deliveryFee: 0, deliveryMethod: 'Nationwide courier', paymentMethod: 'Visa, Mastercard or ZimSwitch', estimated: ago(-1, 17),
  }),
  build({
    id: 'VY-198204', placedAt: ago(41), stage: 'delivered', courier: 'Nationwide courier',
    timeline: { placed: ago(41), confirmed: ago(41, 11), processing: ago(40), dispatched: ago(39, 14), delivered: ago(37, 12) },
    items: [item('linear-38', 'One size')],
    deliveryFee: 8, deliveryMethod: 'Nationwide courier', paymentMethod: 'InnBucks', estimated: ago(37),
  }),
];
