import { api } from './api';

/* The seller dashboard (Step 13). Online figures (customers pay VEYRA, which owes the seller) and in-store figures
   (customers pay the seller at the till) are always kept apart. */

export interface OnlineFigures {
  orders: number; awaitingAction: number; inTransit: number; completed: number; cancelled: number; returned: number; units: number;
  supplierEarnings?: number;
}
export interface InStoreFigures { sales: number; units: number; turnover: number; reversed: number }
export interface Balances { available: number; pending: number; inPayout: number; paid: number }
export interface RefundFigures { count: number; customerRefunds: number; recoveredFromYou: number }

export interface Overview {
  store: string; role: string;
  products?: { total: number; active: number; pending: number; draft: number; rejected: number; archived: number };
  stock?: { onHand: number; reserved: number; damaged: number; low: number; out: number };
  online?: OnlineFigures; inStore?: InStoreFigures;
  money?: Balances & { owedToVeyra: number; refunds: RefundFigures };
  rating?: { average: number | null; count: number };
  recentOrders?: { id: number; number: string; status: string; statusLabel: string; paidAt: string; units: number; sellerPayable?: number }[];
  lowStock?: { id: number; product: string; colour: string; size: string; available: number; threshold: number }[];
}

export type Period = '7d' | '30d' | '90d' | '365d';
export interface DayFigures { date: string; onlineUnits: number; onlineEarnings: number; posUnits: number; posTurnover: number }
export interface TopProduct {
  id: number | null; name: string; onlineUnits: number; onlineEarnings: number; posUnits: number; posTurnover: number; costOfUnits: number | null;
}
export interface Analytics { period: Period; start: string; end: string; online: OnlineFigures; inStore: InStoreFigures; series: DayFigures[]; topProducts: TopProduct[] }

export interface Earnings {
  onlineUnits: number; posUnits: number; onlineSupplierEarnings: number; posTurnover: number; awaitingSettlement: number;
  available: number; inPayout: number; paid: number; owedToVeyra: number; refunds: RefundFigures;
  refundList: { number: string; order: string; amount: number; reason: string; status: string; statusLabel: string; createdAt: string }[];
}

export interface SellerReview {
  id: number; product: string; productSlug: string; rating: number; title: string; body: string; displayName: string; colour: string; size: string; publishedAt: string;
}
export interface StoreSettings {
  storeName: string; slug: string; description: string; phone: string; city: string; address: string; businessType: string;
  businessName: string; approvedAt: string | null; email: string;
}
export interface Campaign {
  id: number; name: string; kind: string; status: string; statusLabel: string; startsAt: string; endsAt: string;
  products: { id: number; name: string; salePrice: number; regularPrice: number }[];
}

export type ProductStatus = 'draft' | 'pending' | 'approved' | 'rejected' | 'published' | 'archived';
export type ListingAction = 'submit' | 'archive' | 'publish' | 'return_to_draft';
export interface ListingPricing {
  submittedSupplierPrice: number | null; status: string; statusLabel: string; retailPrice: number | null; payablePerUnit: number | null; rejectedNote: string;
}
export interface ListingRow {
  id: number; name: string; styleCode: string; slug: string; status: ProductStatus; statusLabel: string; reviewNote: string; category: string;
  cover: string | null; colours: number; updatedAt: string; pricing: ListingPricing; onlineUnits: number; posUnits: number;
  stock: { onHand: number; available: number; low: boolean }; photosWaiting: number; photosRejected: number; actions: ListingAction[];
}
export interface ProductCounts { total: number; active: number; pending: number; draft: number; rejected: number; archived: number }

export interface SizeRow { id?: number; size: string; stock: number; sku?: string; reserved?: number }
export interface ColourRow { id?: number; name: string; hex: string; sizes: SizeRow[]; photos?: number }
export interface MeasurementRow { size: string; name: string; value: string | number }
export interface ChartInput { mode: 'default' | 'existing' | 'custom'; id?: number | null; columns: string[]; rows: string[][]; note?: string }
export interface ListingInput {
  name: string; category: number | ''; brand: string; department: string; productType: string; description: string; material: string;
  tags: string[]; supplierPrice: string; costPrice: string; colours: ColourRow[]; measurementUnit: 'cm' | 'in';
  measurements: MeasurementRow[]; sizeChart: ChartInput; weightG: string; packageLengthCm: string; packageWidthCm: string;
  packageHeightCm: string; dispatchDays: string; fulfilmentNote: string;
}
export interface Listing {
  id: number; name: string; styleCode: string; slug: string; status: ProductStatus; statusLabel: string; reviewNote: string; fresh: boolean;
  category: number; group: string; brand: string; department: string; productType: string; description: string; material: string; tags: string[];
  costPrice: number | null; pricing: ListingPricing; colours: ColourRow[]; measurementUnit: 'cm' | 'in'; measurements: MeasurementRow[];
  sizeChart: ChartInput; weightG: number | null; packageLengthCm: number | null; packageWidthCm: number | null; packageHeightCm: number | null;
  dispatchDays: number; fulfilmentNote: string; actions: ListingAction[]; missing: string[];
}
export interface ListingOptions {
  categories: { id: number; name: string; parent: number | null; group: string; hasChildren: boolean }[];
  departments: { value: string; label: string }[];
  sizePresets: Record<string, { name: string; sizes: string[] }[]>;
  measurements: Record<string, string[]>;
  sizeCharts: { id: number; name: string; standard: boolean; columns: string[]; rows: string[][] }[];
  reviewRules: string[];
}

const blank = (v: string) => (v.trim() === '' ? null : v.trim());
/** The form keeps text; the API wants numbers or nothing. */
export const toPayload = (f: ListingInput) => ({
  ...f, supplierPrice: blank(f.supplierPrice), costPrice: blank(f.costPrice), weightG: blank(f.weightG), packageLengthCm: blank(f.packageLengthCm),
  packageWidthCm: blank(f.packageWidthCm), packageHeightCm: blank(f.packageHeightCm), dispatchDays: blank(f.dispatchDays),
});

export const dashboardApi = {
  overview: () => api.get<Overview>('seller/overview/'),
  analytics: (period: Period) => api.get<Analytics>('seller/analytics/', { period }),
  earnings: () => api.get<Earnings>('seller/earnings/'),
  reviews: (stars?: number) => api.get<{ rating: { average: number | null; count: number; stars: Record<string, number> }; results: SellerReview[] }>('seller/reviews/', { stars }),
  promotions: () => api.get<{ campaigns: Campaign[] }>('seller/promotions/').then((r) => r.campaigns),
  settings: () => api.get<StoreSettings>('seller/settings/'),
  saveSettings: (body: Pick<StoreSettings, 'description' | 'phone' | 'city' | 'address'>) => api.put<StoreSettings>('seller/settings/', body),
};

export const listingsApi = {
  list: (query: { q?: string; status?: string }) => api.get<{ counts: ProductCounts; results: ListingRow[] }>('seller/listings/', query),
  options: () => api.get<ListingOptions>('seller/listings/options/'),
  get: (id: number) => api.get<Listing>(`seller/listings/${id}/`),
  create: (f: ListingInput) => api.post<Listing>('seller/listings/', toPayload(f)),
  update: (id: number, f: ListingInput) => api.put<Listing>(`seller/listings/${id}/`, toPayload(f)),
  act: (id: number, action: ListingAction) => api.post<Listing>(`seller/listings/${id}/${action}/`),
};
