import type { Scope } from '@/services/catalogue';

export interface CategoryPage {
  slug: string; title: string; intro: string; image: string;
  /** object-position for portrait cards; `banner` overrides it for the wide page header. */
  focus?: string; banner?: string;
  /** Which products the page shows, as catalogue API filters. */
  scope: Scope;
}

export const categoryPages: Record<string, CategoryPage> = {
  shop: { slug: 'shop', title: 'Shop All', intro: 'Every piece on VEYRA, from first coat to last earring.', image: '1604882767135-b41fac508fff', scope: {} },
  new: { slug: 'new', title: 'New Arrivals', intro: 'Just landed, and unlikely to wait around.', image: '1690222026690-7975304b0e61', focus: '50% 25%', scope: { new: '1' } },
  women: { slug: 'women', title: 'Women', intro: 'Soft tailoring, fluid dresses and the shoes to carry them.', image: '1779406167603-d0afe0a4cdd7', focus: '50% 30%', banner: '50% 12%', scope: { department: 'women' } },
  men: { slug: 'men', title: 'Men', intro: 'Considered layers, honest fabrics and a good pair of boots.', image: '1619603364937-8d7af41ef206', focus: '50% 22%', scope: { department: 'men' } },
  shoes: { slug: 'shoes', title: 'Shoes', intro: 'Sneakers, heels, sandals and boots for wherever you are headed.', image: '1622760807800-66cf1466fc08', scope: { group: 'shoes' } },
  bags: { slug: 'bags', title: 'Bags', intro: 'Carry less, or carry everything. Either way, carry it well.', image: '1594633313593-bab3825d0caf', focus: '50% 60%', scope: { group: 'bags' } },
  watches: { slug: 'watches', title: 'Watches', intro: 'Quiet dials and straps that get better with wear.', image: '1575260279086-4d6bd9efcbeb', focus: '50% 65%', scope: { group: 'watches' } },
  jewellery: { slug: 'jewellery', title: 'Jewellery', intro: 'Small things, polished.', image: '1590166223826-12dee1677420', focus: '50% 60%', scope: { group: 'jewellery' } },
  accessories: { slug: 'accessories', title: 'Accessories', intro: 'Watches, jewellery, sunglasses, belts, wallets and hats: the last five minutes of getting dressed.', image: '1619987898371-d26ce1f70b52', focus: '50% 25%', scope: { group: ['accessories', 'jewellery', 'watches'] } },
  sale: { slug: 'sale', title: 'Sale', intro: 'The same pieces at a better price, while sizes last.', image: '1645819134235-3a84d184644f', focus: '50% 30%', scope: { sale: '1' } },
};

export const homeCategories = ['women', 'men', 'shoes', 'bags', 'watches', 'jewellery', 'accessories'].map((k) => categoryPages[k]);

/** Campaign photography used outside the catalogue. */
export const campaign = {
  hero: '1690222188885-dce937ff2e6a',
  editorial: '1779406273620-90650f8e1ee4',
  newsletter: '1690222617729-32ec0b878a04',
  auth: '1590131222139-91ba5992e4ed',
  about: '1690222552144-90e0c9fbc10c',
};
