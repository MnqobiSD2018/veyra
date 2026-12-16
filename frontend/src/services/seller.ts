import { api } from './api';

/* A seller's online orders and what VEYRA owes them (Step 9). Till takings are separate: see services/pos.ts. */

export type FulfilStep = 'confirm_stock' | 'accept' | 'ready' | 'dispatch' | 'deliver' | 'delivery_failed' | 'return';
export type SellerAction = FulfilStep | 'report';
export type OrderTab = 'new' | 'preparing' | 'dispatched' | 'delivered' | 'problems' | 'closed' | 'unpaid';

export interface SellerOrderLine {
  id: number; productName: string; styleCode: string; sku: string; colour: string; size: string; quantity: number;
  unitSupplierPrice: number; sellerPayable: number; photoId: string;
}
export interface Issue {
  id: number; kind: string; kindLabel: string; raisedBy: 'seller' | 'customer' | 'staff'; raisedByLabel: string; message: string;
  createdAt: string; resolvedAt: string | null; resolution: string;
}
export interface SellerOrder {
  number: string; orderNumber: string; placedAt: string; paid: boolean; paidAt: string | null; status: string; statusLabel: string;
  customerName: string; city: string;
  delivery: { name: string; phone: string; addressLine1: string; suburb: string; city: string; instructions: string } | null;
  deliveryMethod: string; isCollection: boolean; sellerPayable: number; dispatchBy: string | null; courier: string; trackingReference: string;
  stockConfirmedAt: string | null; acceptedAt: string | null; readyAt: string | null; dispatchedAt: string | null; deliveredAt: string | null;
  receivedBy: string; deliveryNote: string; refundedAt: string | null;
  settlement: { status: string; label: string; amount: number } | null;
  actions: SellerAction[]; issues: Issue[]; lines: SellerOrderLine[];
}
export interface SellerOrderPage { count: number; next: string | null; results: SellerOrder[]; counts: Record<OrderTab, number> }

export interface PayoutAccount {
  id: number; method: 'bank_transfer' | 'mobile_money'; methodLabel: string; accountName: string; bankName: string; branch: string;
  mobileProvider: string; number: string; status: 'pending' | 'verified' | 'rejected' | 'replaced'; statusLabel: string;
  reviewNote: string; createdAt: string; reviewedAt: string | null;
}
export interface Finance {
  balances: { available: number; pending: number; inPayout: number; paid: number };
  releaseAfter: string; canRequest: boolean; minimumPayout: number;
  account: PayoutAccount | null; pendingAccount: PayoutAccount | null;
}
export interface SellerSettlement {
  id: number; kind: 'payable' | 'recovery'; order: string; shipment: string; amount: number; status: string; statusLabel: string;
  statusNote: string; payoutNumber: string | null; paidOn: string | null; createdAt: string;
}
export interface SellerPayout {
  number: string; amount: number; status: 'requested' | 'approved' | 'paid' | 'rejected' | 'failed'; statusLabel: string;
  account: string | null; settlements: string[]; createdAt: string; amountPaid: number | null; method: string; reference: string;
  paidOn: string | null; reason: string;
}
export interface NewAccount {
  method: 'bank_transfer' | 'mobile_money'; accountName: string; number: string; bankName?: string; branch?: string; mobileProvider?: string;
}

const enc = encodeURIComponent;

export const sellerOrdersApi = {
  list: (tab: OrderTab, q = '', page = 1) => api.get<SellerOrderPage>('seller/orders/', { tab, q: q || undefined, page }),
  get: (number: string) => api.get<SellerOrder>(`seller/orders/${enc(number)}/`),
  step: (number: string, step: FulfilStep, body: { courier?: string; trackingReference?: string; receivedBy?: string; note?: string } = {}) =>
    api.post<SellerOrder>(`seller/orders/${enc(number)}/${step}/`, body),
  report: (number: string, kind: 'cannot_fulfil' | 'other', message: string) =>
    api.post<SellerOrder>(`seller/orders/${enc(number)}/report/`, { kind, message }),
};

export const financeApi = {
  overview: () => api.get<Finance>('seller/finance/'),
  settlements: (page = 1) => api.get<{ count: number; next: string | null; results: SellerSettlement[] }>('seller/finance/settlements/', { page }),
  payouts: () => api.get<{ results: SellerPayout[] }>('seller/finance/payouts/').then((r) => r.results),
  request: () => api.post<SellerPayout>('seller/finance/payouts/'),
  submitAccount: (body: NewAccount) => api.post<PayoutAccount>('seller/finance/account/', body),
};
