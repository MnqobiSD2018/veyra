import type { Filters, Product, SortKey } from '@/types';
import { getProductBySlug, products } from '@/data/products';

/* All catalogue reads go through here, so a real API can replace the mock data in one place. */

export const sortOptions: { key: SortKey; label: string }[] = [
  { key: 'recommended', label: 'Recommended' },
  { key: 'newest', label: 'Newest' },
  { key: 'price-asc', label: 'Price: Low to High' },
  { key: 'price-desc', label: 'Price: High to Low' },
  { key: 'best-selling', label: 'Best Selling' },
];

/** Two pieces of clothing, then one finishing piece, so a page reads as outfits rather than as a stockroom. */
function weave(list: Product[]): Product[] {
  const clothes = list.filter((p) => p.group === 'clothing');
  const rest = list.filter((p) => p.group !== 'clothing');
  const out: Product[] = [];
  while (clothes.length || rest.length) out.push(...clothes.splice(0, 2), ...rest.splice(0, 1));
  return out;
}

export function sortProducts(list: Product[], key: SortKey): Product[] {
  const by: Record<SortKey, (a: Product, b: Product) => number> = {
    recommended: (a, b) => Number(b.stock > 0) - Number(a.stock > 0) || Number(b.featured) - Number(a.featured) || (b.unitsSold % 97) - (a.unitsSold % 97),
    newest: (a, b) => b.addedOrder - a.addedOrder,
    'price-asc': (a, b) => a.price - b.price,
    'price-desc': (a, b) => b.price - a.price,
    'best-selling': (a, b) => b.unitsSold - a.unitsSold,
  };
  const sorted = [...list].sort(by[key]);
  return key === 'recommended' ? weave(sorted) : sorted;
}

const any = (picked: string[], has: (v: string) => boolean) => picked.length === 0 || picked.some(has);

export function filterProducts(list: Product[], f: Filters): Product[] {
  return list.filter((p) =>
    any(f.types, (v) => p.type === v) &&
    any(f.sizes, (v) => p.sizes.includes(v) && !p.soldOutSizes.includes(v)) &&
    any(f.colours, (v) => p.colours.some((c) => c.name === v)) &&
    any(f.brands, (v) => p.brand === v) &&
    (f.minPrice === undefined || p.price >= f.minPrice) &&
    (f.maxPrice === undefined || p.price <= f.maxPrice) &&
    (!f.inStock || p.stock > 0));
}

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const words = (s: string) => fold(s).split(/[^a-z0-9]+/).filter(Boolean);
/** Light plural handling: dresses → dress, accessories → accessor, shoes → shoe. */
const stem = (w: string) =>
  w.length < 4 || w.endsWith('ss') ? w : /(?:ss|ch|sh|x)es$/.test(w) ? w.slice(0, -2) : w.endsWith('ies') ? w.slice(0, -3) : w.replace(/s$/, '');

const index = products.map((p) => ({
  p,
  name: words(p.name),
  kind: words([p.type, p.category, p.group].join(' ')),
  rest: words([p.brand, p.department, p.description, p.material, ...p.colours.map((c) => c.name)].join(' ')),
}));

/** Every term must match the start of some word; what a piece is and what it is called count for more than its description. */
export function searchProducts(query: string): Product[] {
  const terms = words(query).map(stem);
  if (!terms.length) return [];
  return index
    .map(({ p, name, kind, rest }) => {
      let score = 0;
      for (const t of terms) {
        const hit = (list: string[]) => list.some((w) => w.startsWith(t));
        const points = (hit(name) ? 10 : 0) + (hit(kind) ? 8 : 0) || (hit(rest) ? 3 : 0);
        if (!points) return { p, score: 0 };
        score += points;
      }
      return { p, score: score + (p.bestSeller ? 1 : 0) };
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score || b.p.unitsSold - a.p.unitsSold)
    .map((r) => r.p);
}

const vocabulary = [...new Set(products.flatMap((p) => [p.type, p.name]))];
export function suggestTerms(query: string, limit = 5): string[] {
  const q = fold(query.trim());
  return q ? vocabulary.filter((v) => words(v).some((w) => w.startsWith(q)) || fold(v).includes(q)).slice(0, limit) : [];
}

const suits = (a: Product, b: Product) => a.department === 'unisex' || b.department === 'unisex' || a.department === b.department;

/** One in-stock piece from each other department of the store: an outfit, not more of the same. */
export function completeTheLook(product: Product, count = 4): Product[] {
  const order = ['clothing', 'shoes', 'bags', 'jewellery', 'watches', 'accessories'] as const;
  const seed = Number(product.id.slice(3));
  return order
    .filter((g) => g !== product.group)
    .flatMap((g) => {
      const pool = products.filter((p) => p.group === g && suits(p, product) && p.stock > 0 && p.type !== 'Sets');
      return pool.length ? [pool[seed % pool.length]] : [];
    })
    .slice(0, count);
}

export function relatedProducts(product: Product, count = 4): Product[] {
  const score = (p: Product) =>
    (p.type === product.type ? 5 : 0) + (p.group === product.group ? 3 : 0) + (p.department === product.department ? 2 : 0) - Math.abs(p.price - product.price) / 200;
  return products.filter((p) => p.id !== product.id && p.stock > 0).sort((a, b) => score(b) - score(a)).slice(0, count);
}

export const newArrivals = () => sortProducts(products.filter((p) => p.isNew), 'newest');
export const bestSellers = () => sortProducts(products.filter((p) => p.bestSeller), 'best-selling');

/** The homepage edit, chosen and ordered by hand so each row reads as a set. */
const TRENDING = ['elia-relaxed-suit-jacket', 'juno-flap-bag', 'hollis-wool-overcoat', 'triad-strappy-heel', 'solene-draped-maxi-dress', 'orbit-court-sneaker', 'kariba-linen-camp-shirt', 'petal-pleated-bag'];
export const trending = () => TRENDING.map((s) => getProductBySlug(s)).filter((p): p is Product => !!p);
