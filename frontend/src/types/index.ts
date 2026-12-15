export type Department = 'women' | 'men' | 'unisex';
export type Group = 'clothing' | 'shoes' | 'bags' | 'watches' | 'jewellery' | 'accessories';
export type Category =
  | "Women's Clothing" | "Men's Clothing"
  | 'Sneakers' | 'Heels' | 'Sandals' | 'Boots' | 'Loafers'
  | 'Handbags' | 'Watches' | 'Jewellery'
  | 'Sunglasses' | 'Belts' | 'Wallets' | 'Accessories';

/** A photograph, optionally cropped in on a focal point to show a detail. */
export interface Shot { id: string; zoom?: number; x?: number; y?: number }

export interface ProductColour { name: string; hex: string; images: Shot[] }

export type StockStatus = 'in-stock' | 'low-stock' | 'sold-out';

export interface Product {
  id: string;
  slug: string;
  name: string;
  brand: string;
  department: Department;
  group: Group;
  category: Category;
  /** Finer browsing label, e.g. "Dresses" within Women's Clothing. */
  type: string;
  description: string;
  material: string;
  price: number;
  originalPrice?: number;
  colours: ProductColour[];
  sizes: string[];
  soldOutSizes: string[];
  stock: number;
  stockStatus: StockStatus;
  featured: boolean;
  isNew: boolean;
  bestSeller: boolean;
  unitsSold: number;
  /** Higher is more recent. */
  addedOrder: number;
}

export interface CartLineRef { key: string; productId: string; colour: string; size: string; quantity: number }
export interface CartLine extends CartLineRef { product: Product; image: Shot; lineTotal: number; max: number }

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

export type SortKey = 'recommended' | 'newest' | 'price-asc' | 'price-desc' | 'best-selling';

export interface Filters {
  types: string[]; sizes: string[]; colours: string[]; brands: string[];
  minPrice?: number; maxPrice?: number; inStock: boolean;
}
