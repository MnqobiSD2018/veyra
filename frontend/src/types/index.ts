export type Department = 'women' | 'men' | 'unisex';
export type Group = 'clothing' | 'shoes' | 'bags' | 'watches' | 'jewellery' | 'accessories';

/** A photograph, optionally cropped in on a focal point to show a detail. */
export interface Shot { id: string; zoom?: number; x?: number; y?: number }

export interface ProductColour { name: string; hex: string; images: Shot[] }

/** One colour in one size: what is actually stocked. */
export interface Variant { colour: string; size: string; stock: number }

export type StockStatus = 'in-stock' | 'low-stock' | 'sold-out';

export interface Product {
  id: string;
  /** Printed on labels and order slips, e.g. VY-001. */
  styleCode: string;
  slug: string;
  name: string;
  brand: string;
  department: Department;
  group: Group;
  category: string;
  /** Finer browsing label, e.g. "Dresses" within Women's Clothing. */
  type: string;
  description: string;
  material: string;
  price: number;
  originalPrice?: number | null;
  colours: ProductColour[];
  variants: Variant[];
  sizes: string[];
  /** Sizes sold out in every colour. */
  soldOutSizes: string[];
  stock: number;
  stockStatus: StockStatus;
  featured: boolean;
  isNew: boolean;
  bestSeller: boolean;
  unitsSold: number;
  publishedAt: string | null;
}

export interface SizeChart { name: string; slug: string; columns: string[]; rows: string[][]; note: string }

/** A product page's extra detail. Measurements are the garment's own, in the unit the seller chose. */
export interface ProductDetail extends Product {
  attributes: Record<string, string>;
  sizeChart: SizeChart | null;
  measurements: { unit: 'cm' | 'in'; columns: string[]; rows: string[][] } | null;
}

export interface Facets {
  type: string[];
  size: string[];
  colour: { name: string; hex: string }[];
  brand: string[];
  price: [number, number];
}

export interface CartLineRef { key: string; productId: string; colour: string; size: string; quantity: number }
/** A bag line. Prices and `max` come from the server; between a tap and its reply they are estimated from the product. */
export interface CartLine extends CartLineRef { id?: number; product: Product; image: Shot; unitPrice: number; lineTotal: number; max: number }

export interface Address {
  id: number; label: string; fullName: string; phone: string;
  line1: string; suburb: string; city: string; isDefault: boolean;
}
/** An address being written; `id` is missing until the server saves it. */
export type AddressDraft = Omit<Address, 'id'> & { id?: number };

export type AccountType = 'customer' | 'seller' | 'staff';

/** The signed-in user, as the API describes them. Roles and capabilities are decided by the server. */
export interface User {
  id: number;
  email: string;
  firstName: string;
  lastName: string;
  fullName: string;
  phone: string;
  accountType: AccountType;
  staffRoles: string[];
  capabilities: string[];
  emailVerified: boolean;
  hasPassword: boolean;
  dateJoined: string;
}

export type OrderStage = 'placed' | 'confirmed' | 'processing' | 'dispatched' | 'delivered';

export interface OrderItem { productId: string; colour: string; size: string; quantity: number; unitPrice: number }

export interface Order {
  id: string;
  placedAt: string;
  stage: OrderStage;
  /** ISO timestamps for each stage reached so far. */
  timeline: Partial<Record<OrderStage, string>>;
  items: OrderItem[];
  subtotal: number;
  deliveryFee: number;
  total: number;
  deliveryMethod: string;
  paymentMethod: string;
  customer: { fullName: string; email: string; phone: string };
  address: { line1: string; suburb: string; city: string; instructions?: string };
  estimated: string;
  courier?: string;
}

export type SortKey = 'recommended' | 'newest' | 'price-asc' | 'price-desc' | 'best-selling' | 'relevance';

export interface Filters {
  types: string[]; sizes: string[]; colours: string[]; brands: string[];
  minPrice?: number; maxPrice?: number; inStock: boolean;
}
