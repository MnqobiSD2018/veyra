import { api } from './api';
import type { StoreRole } from '@/types';

/* The seller's till (Step 8). Prices and stock always come from the server, which checks them again on every sale. */

export interface TillVariant { id: number; size: string; sku: string; available: number }
export interface TillColour { name: string; hex: string; photoId: string; variants: TillVariant[] }
export interface TillProduct { id: number; name: string; styleCode: string; category: string; price: number; available: number; colours: TillColour[] }
export interface PaymentMethod { code: string; name: string; isCash: boolean; asksReference: boolean }
export interface TillSetup {
  store: string; role: StoreRole; capabilities: string[];
  locations: { id: number; name: string; isDefault: boolean }[];
  paymentMethods: PaymentMethod[];
  categories: { slug: string; name: string }[];
}
export interface SaleLine { productName: string; styleCode: string; sku: string; colour: string; size: string; photoId: string; quantity: number; unitPrice: number; lineTotal: number }
export interface Sale {
  number: string; createdAt: string; status: 'completed' | 'reversed'; statusLabel: string; cashier: string; location: string; currency: string;
  subtotal: number; total: number; units: number; paymentMethod: string; paymentMethodName: string; paymentReference: string;
  amountTendered: number | null; changeGiven: number | null; customerName: string; customerPhone: string;
  reversedAt: string | null; reversedBy: string | null; reversalReason: string; stockOnReversal: '' | 'restock' | 'damaged' | 'none';
  lines: SaleLine[];
}
export type SaleSummaryRow = Pick<Sale, 'number' | 'createdAt' | 'status' | 'statusLabel' | 'cashier' | 'total' | 'units' | 'paymentMethodName' | 'customerName'>;
export interface NewSale {
  idempotencyKey: string; location?: number; paymentMethod: string; paymentReference?: string; amountTendered?: number | null;
  customerName?: string; customerPhone?: string; lines: { variantId: number; quantity: number; unitPrice: number }[];
}
export interface Summary {
  start: string; end: string; currency: string; transactions: number; gross: number; units: number;
  byPaymentMethod: { method: string; transactions: number; amount: number }[];
  reversed: { transactions: number; amount: number };
  bestProducts: { productName: string; styleCode: string; units: number; amount: number }[];
  bestVariants: { productName: string; colour: string; size: string; sku: string; units: number; amount: number }[];
  lowStock: { productName: string; colour: string; size: string; sku: string; available: number }[];
  byCashier: { name: string; email: string; transactions: number; amount: number }[];
}
export interface StoreMember {
  id: number; email: string; firstName: string; lastName: string; role: Exclude<StoreRole, 'owner'>; roleLabel: string;
  isActive: boolean; hasPassword: boolean; lastLogin: string | null; createdAt: string;
}
export interface StockRow {
  id: number; product: string; productId: number; styleCode: string; sku: string; colour: string; size: string; location: string;
  onHand: number; reserved: number; available: number; damaged: number; awaitingInspection: number; incoming: number; reorderThreshold: number; lowStock: boolean;
}
interface Page<T> { count: number; next: string | null; results: T[] }

const base = 'seller/pos/';
export const posApi = {
  setup: () => api.get<TillSetup>(`${base}setup/`),
  products: (query: { q?: string; category?: string; location?: number; page?: number }) => api.get<Page<TillProduct>>(`${base}products/`, query),
  sell: (sale: NewSale) => api.post<Sale>(`${base}transactions/`, sale),
  sales: (query: { q?: string; dateFrom?: string; dateTo?: string; paymentMethod?: string; status?: string; page?: number }) =>
    api.get<Page<SaleSummaryRow>>(`${base}transactions/`, { q: query.q, date_from: query.dateFrom, date_to: query.dateTo, payment_method: query.paymentMethod, status: query.status, page: query.page }),
  sale: (number: string) => api.get<Sale>(`${base}transactions/${encodeURIComponent(number)}/`),
  reverse: (number: string, reason: string, stock: 'restock' | 'damaged' | 'none') =>
    api.post<Sale>(`${base}transactions/${encodeURIComponent(number)}/reverse/`, { reason, stock, confirm: true }),
  receiptUrl: (number: string) => `${(import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')}/${base}transactions/${encodeURIComponent(number)}/receipt/`,
  summary: (dateFrom: string, dateTo: string) => api.get<Summary>(`${base}summary/`, { date_from: dateFrom, date_to: dateTo }),
};

export const storeApi = {
  staff: () => api.get<StoreMember[]>('seller/store/staff/'),
  invite: (body: { email: string; firstName: string; lastName: string; role: StoreMember['role'] }) => api.post<StoreMember>('seller/store/staff/', body),
  update: (id: number, body: { role?: StoreMember['role']; isActive?: boolean }) => api.patch<StoreMember>(`seller/store/staff/${id}/`, body),
  stock: (query: { q?: string; low?: 1; page?: number }) => api.get<Page<StockRow>>('seller/store/inventory/', query),
  restock: (id: number, quantity: number, reference: string) => api.post<StockRow>(`seller/store/inventory/${id}/restock/`, { quantity, reference }),
  adjust: (id: number, quantityChange: number, reason: AdjustReason, note: string) =>
    api.post<StockRow>(`seller/store/inventory/${id}/adjust/`, { quantityChange, reason, note }),
  history: (record: number, page = 1) => api.get<Page<StockMovement>>('seller/store/inventory/movements/', { record, page }),
};

export type AdjustReason = 'count_correction' | 'damaged' | 'lost' | 'supplier_discrepancy' | 'returned' | 'other';
export interface StockMovement {
  id: number; createdAt: string; type: string; typeLabel: string; bucket: string; product: string; sku: string; location: string;
  quantityChange: number; previousQuantity: number; newQuantity: number; reason: string; reference: string; user: string | null;
}

export const CAN = {
  sell: 'pos.sell', allSales: 'pos.history_all', reverse: 'pos.reverse', reports: 'pos.reports',
  stock: 'inventory.view', stockManage: 'inventory.manage', staff: 'staff.manage', orders: 'orders.fulfil', finance: 'finance.view', products: 'products.manage', deals: 'deals.submit', settings: 'store.settings',
} as const;

/** Today in the shop's own calendar, as YYYY-MM-DD. */
export const today = () => new Date().toLocaleDateString('en-CA');
