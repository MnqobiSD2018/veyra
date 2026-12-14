import type { Product } from '@/types';

export interface CategoryPage {
  slug: string; title: string; intro: string; image: string;
  /** object-position for portrait cards; `banner` overrides it for the wide page header. */
  focus?: string; banner?: string;
  match: (p: Product) => boolean;
}

export const categoryPages: Record<string, CategoryPage> = {
  shop: { slug: 'shop', title: 'Shop All', intro: 'Every piece on VEYRA, from first coat to last earring.', image: '1604882767135-b41fac508fff', match: () => true },
  new: { slug: 'new', title: 'New Arrivals', intro: 'Just landed, and unlikely to wait around.', image: '1690222026690-7975304b0e61', focus: '50% 25%', match: (p) => p.isNew },
  women: { slug: 'women', title: 'Women', intro: 'Soft tailoring, fluid dresses and the shoes to carry them.', image: '1779406167603-d0afe0a4cdd7', focus: '50% 30%', banner: '50% 12%', match: (p) => p.department === 'women' },
  men: { slug: 'men', title: 'Men', intro: 'Considered layers, honest fabrics and a good pair of boots.', image: '1619603364937-8d7af41ef206', focus: '50% 22%', match: (p) => p.department === 'men' },
  shoes: { slug: 'shoes', title: 'Shoes', intro: 'Sneakers, heels, sandals and boots for wherever you are headed.', image: '1622760807800-66cf1466fc08', match: (p) => p.group === 'shoes' },
  bags: { slug: 'bags', title: 'Bags', intro: 'Carry less, or carry everything. Either way, carry it well.', image: '1594633313593-bab3825d0caf', focus: '50% 60%', match: (p) => p.group === 'bags' },
  watches: { slug: 'watches', title: 'Watches', intro: 'Quiet dials and straps that get better with wear.', image: '1575260279086-4d6bd9efcbeb', focus: '50% 65%', match: (p) => p.group === 'watches' },
  jewellery: { slug: 'jewellery', title: 'Jewellery', intro: 'Small things, polished.', image: '1590166223826-12dee1677420', focus: '50% 60%', match: (p) => p.group === 'jewellery' },
  accessories: { slug: 'accessories', title: 'Accessories', intro: 'Watches, jewellery, sunglasses, belts, wallets and hats: the last five minutes of getting dressed.', image: '1619987898371-d26ce1f70b52', focus: '50% 25%', match: (p) => ['accessories', 'jewellery', 'watches'].includes(p.group) },
  sale: { slug: 'sale', title: 'Sale', intro: 'The same pieces at a better price, while sizes last.', image: '1645819134235-3a84d184644f', focus: '50% 30%', match: (p) => !!p.originalPrice },
};

export const homeCategories = ['women', 'men', 'shoes', 'bags', 'watches', 'jewellery', 'accessories'].map((k) => categoryPages[k]);

export interface Collection { slug: string; title: string; intro: string; image: string; focus?: string; products: string[] }

export const collections: Collection[] = [
  { slug: 'everyday-essentials', title: 'Everyday Essentials', intro: 'The quiet pieces you will wear most.', image: '1601379327928-bedfaf9da2d0', products: ['essential-heavy-tee', 'tamsin-straight-jean', 'halden-cable-knit', 'fenn-roll-neck', 'cloud-low-sneaker', 'mini-camera-crossbody', 'linear-38', 'card-sleeve', 'rhea-tailored-blazer', 'bridle-leather-belt'] },
  { slug: 'streetwear-edit', title: 'Streetwear Edit', intro: 'Loose fits and good sneakers.', image: '1684283377169-e3dcfec7790c', focus: '50% 25%', products: ['arden-zip-hoodie', 'stirling-leather-jacket', 'orbit-court-sneaker', 'ribbed-beanie', 'transit-crossbody', 'essential-heavy-tee', 'marlo-utility-co-ord', 'mono-slide', 'orbis-round-sunglasses', 'cord-chain'] },
  { slug: 'the-minimalist', title: 'The Minimalist Collection', intro: 'Black, ivory, and the space between.', image: '1654512697681-8434b50096dd', focus: '50% 25%', products: ['noor-column-dress', 'maren-oversized-blazer', 'laurent-double-breasted-suit', 'arc-structured-tote', 'lyra-pointed-pump', 'linear-38', 'fenn-roll-neck', 'ashdown-city-coat', 'isola-open-collar-mini-dress', 'liquid-silk-scarf'] },
  { slug: 'weekend-looks', title: 'Weekend Looks', intro: 'Linen, leather sandals, nowhere to be.', image: '1772714601004-23b94ae3913d', focus: '50% 40%', products: ['kariba-linen-camp-shirt', 'nyanga-knit-polo', 'calla-off-shoulder-blouse', 'palma-off-shoulder-mini', 'paloma-crossover-slide', 'zambezi-leather-sandal', 'panama-straw-hat', 'safari-leather-tote', 'siesta-tortoise-sunglasses', 'tamsin-straight-jean'] },
  { slug: 'statement-accessories', title: 'Statement Accessories', intro: 'One good thing, worn boldly.', image: '1689193502879-362660fad4a8', focus: '50% 30%', products: ['petal-pleated-bag', 'juno-flap-bag', 'fold-hoops', 'cord-chain', 'mira-oversized-sunglasses', 'triad-strappy-heel', 'eclipse-watch', 'wren-felt-hat', 'tidal-pearl-earrings', 'halo-pendant'] },
];
export const getCollection = (slug?: string) => collections.find((x) => x.slug === slug);

/** Campaign photography used outside the catalogue. */
export const campaign = {
  hero: '1690222188885-dce937ff2e6a',
  editorial: '1779406273620-90650f8e1ee4',
  newsletter: '1690222617729-32ec0b878a04',
  auth: '1590131222139-91ba5992e4ed',
  about: '1690222552144-90e0c9fbc10c',
};
