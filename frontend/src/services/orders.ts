import { api } from './api';

/* Orders live on the server (Step 7). Totals, prices and stock are worked out there; the browser only shows them. */

export type OrderStage = 'placed' | 'confirmed' | 'processing' | 'dispatched' | 'delivered';
export type OrderStatus = 'awaiting_payment' | 'paid' | 'cancelled' | 'expired' | 'needs_attention' | 'refunded';

export interface OrderLine {
  productId: string | null; productSlug: string; productName: string; colour: string; size: string;
  quantity: number; unitPrice: number; regularPrice: number; offerKind: '' | 'deal' | 'flash'; lineTotal: number; photoId: string;
}
export interface Shipment {
  number: string; sellerName: string; status: string; statusLabel: string; stage: OrderStage; subtotal: number; deliveryFee: number;
  estimated: string | null; courier: string; trackingReference: string;
  acceptedAt: string | null; dispatchedAt: string | null; deliveredAt: string | null; receivedBy: string; refundedAt: string | null;
  canReport: boolean; openProblem: string | null; lines: OrderLine[];
}
export interface Refund { number: string; shipment: string | null; amount: number; status: 'approved' | 'paid'; paidOn: string | null }
export type ProblemKind = 'missing' | 'delayed' | 'damaged' | 'other';
export interface OrderEvent { kind: string; label: string; message: string; shipment: string | null; createdAt: string }
export interface PaymentInstructions { kind: string; message: string; reference: string; bank: Record<string, string> }
export interface Order {
  number: string; placedAt: string; status: OrderStatus; statusLabel: string; stage: OrderStage;
  email: string; fullName: string; phone: string; addressLine1: string; suburb: string; city: string; instructions: string;
  deliveryMethodName: string; isCollection: boolean; currency: string;
  subtotal: number; deliveryTotal: number; discountTotal: number; couponCode: string; total: number;
  paymentDueAt: string; paidAt: string | null;
  payment: { reference: string; status: string; method: string; instructions: PaymentInstructions | null } | null;
  shipments: Shipment[]; timeline: OrderEvent[]; canCancel: boolean; refunds: Refund[];
}
export interface OrderListItem {
  number: string; placedAt: string; status: OrderStatus; statusLabel: string; stage: OrderStage; total: number; items: number; photoIds: string[];
}

export interface CheckoutOptions {
  cities: string[];
  deliveryMethods: { code: string; name: string; detail: string; collection: boolean; cities: string[] | null; fee: number;
                     freeFrom: number | null; minDays: number; maxDays: number }[];
  paymentMethods: { code: string; name: string; detail: string }[];
}
export interface Quote {
  parts: { sellerName: string; items: number; subtotal: number; deliveryFee: number; freeDelivery: boolean; discount: number }[];
  subtotal: number; deliveryTotal: number; discountTotal: number; total: number; notices: string[];
  coupon: { code: string; description: string } | null;
  /** Why the code given didn't apply. The totals leave it out. */
  couponError: string;
  /** What $2 Edit and sale prices save on this bag. */
  promotionSavings: number;
}
export interface PlaceOrder {
  email: string; fullName: string; phone: string; addressLine1: string; suburb: string; city: string; instructions: string;
  deliveryMethod: string; paymentMethod: string; expectedTotal: number; couponCode?: string;
}

export const checkoutApi = {
  options: () => api.get<CheckoutOptions>('checkout/options/'),
  quote: (city: string, deliveryMethod: string, couponCode = '') => api.post<Quote>('checkout/quote/', { city, deliveryMethod, couponCode }),
  place: (body: PlaceOrder) => api.post<{ order: Order }>('checkout/', body),
};

export const ordersApi = {
  list: () => api.get<{ results: OrderListItem[] }>('orders/').then((r) => r.results),
  get: (number: string) => api.get<Order>(`orders/${encodeURIComponent(number)}/`),
  track: (number: string, email: string) => api.post<Order>('orders/track/', { number, email }),
  cancel: (number: string) => api.post<Order>(`orders/${encodeURIComponent(number)}/cancel/`),
  /** Report a problem with one shipment. Uses the order number and email, so it works for guests and on any device. */
  report: (order: Pick<Order, 'number' | 'email'>, shipment: string, kind: ProblemKind, message: string) =>
    api.post<Order>('orders/track/report/', { number: order.number, email: order.email, shipment, kind, message }),
};

/** When the order (or each part of it) reached each stage, from its timeline. */
export function stageTimes(order: Order): Partial<Record<OrderStage, string>> {
  const first = (kind: string) => order.timeline.find((e) => e.kind === kind)?.createdAt;
  const lastOf = (kind: string) => {
    const all = order.timeline.filter((e) => e.kind === kind);
    const live = order.shipments.filter((s) => s.status !== 'cancelled' && s.status !== 'returned').length;
    return all.length >= live ? all[all.length - 1]?.createdAt : undefined; // only once every shipment got there
  };
  return { placed: first('placed'), confirmed: first('payment_confirmed'), processing: lastOf('accepted'),
           dispatched: lastOf('dispatched'), delivered: lastOf('delivered') };
}

/** The latest date any shipment is expected. */
export const expectedBy = (order: Order) =>
  order.shipments.map((s) => s.estimated).filter((d): d is string => !!d).sort().at(-1) ?? null;

export const isClosed = (o: { status: OrderStatus }) => o.status === 'cancelled' || o.status === 'expired' || o.status === 'refunded';
