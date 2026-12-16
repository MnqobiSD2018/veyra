export interface MenuLink { label: string; to: string }
export interface MegaMenuContent {
  columns: { heading: string; links: MenuLink[] }[];
  features: { image: string; focus?: string; title: string; to: string }[];
}
export interface NavItem extends MenuLink { mega?: MegaMenuContent; accent?: boolean; edit?: boolean }

const t = (base: string, ...types: string[]): MenuLink[] =>
  types.map((x) => ({ label: x, to: `/${base}?type=${encodeURIComponent(x)}` }));

export const navItems: NavItem[] = [
  { label: 'Home', to: '/' },
  { label: 'New Arrivals', to: '/new' },
  {
    label: 'Women', to: '/women',
    mega: {
      columns: [
        { heading: 'Clothing', links: t('women', 'Dresses', 'Tailoring', 'Outerwear', 'Knitwear', 'Denim', 'Trousers', 'Tops') },
        { heading: 'Shoes and bags', links: t('women', 'Heels', 'Sneakers', 'Boots', 'Sandals', 'Totes', 'Top handles') },
        { heading: 'Edits', links: [{ label: 'All women', to: '/women' }, { label: 'The Minimalist Collection', to: '/collections/the-minimalist' }, { label: 'Weekend Looks', to: '/collections/weekend-looks' }] },
      ],
      features: [
        { image: '1779406166699-662a041a12a9', focus: '50% 20%', title: 'Soft tailoring', to: '/women?type=Tailoring' },
        { image: '1785354745571-2b7df3fdfe50', focus: '50% 30%', title: 'Dresses that move', to: '/women?type=Dresses' },
      ],
    },
  },
  {
    label: 'Men', to: '/men',
    mega: {
      columns: [
        { heading: 'Clothing', links: t('men', 'Outerwear', 'Tailoring', 'Shirts', 'T-Shirts', 'Knitwear', 'Sweats') },
        { heading: 'Shoes and more', links: t('men', 'Boots', 'Loafers', 'Sandals', 'Belts', 'Wallets', 'Crossbody') },
        { heading: 'Edits', links: [{ label: 'All men', to: '/men' }, { label: 'Streetwear Edit', to: '/collections/streetwear-edit' }, { label: 'Everyday Essentials', to: '/collections/everyday-essentials' }] },
      ],
      features: [
        { image: '1665832103026-462c445cad5b', focus: '50% 25%', title: 'The overcoat', to: '/product/hollis-wool-overcoat' },
        { image: '1713881676551-b16f22ce4719', title: 'Kariba linen', to: '/product/kariba-linen-camp-shirt' },
      ],
    },
  },
  { label: 'Shoes', to: '/shoes' },
  { label: 'Bags', to: '/bags' },
  {
    label: 'Accessories', to: '/accessories',
    mega: {
      columns: [
        { heading: 'Watches', links: [{ label: 'All watches', to: '/watches' }, ...t('watches', 'Minimal', 'Chronograph', 'Dress', 'Bracelet')] },
        { heading: 'Jewellery', links: [{ label: 'All jewellery', to: '/jewellery' }, ...t('jewellery', 'Necklaces', 'Earrings', 'Rings')] },
        { heading: 'Finishing touches', links: t('accessories', 'Sunglasses', 'Belts', 'Wallets', 'Hats', 'Scarves') },
      ],
      features: [
        { image: '1524592094714-0f0654e20314', title: 'Linear 38', to: '/product/linear-38' },
        { image: '1689193502879-362660fad4a8', focus: '50% 25%', title: 'Statement accessories', to: '/collections/statement-accessories' },
      ],
    },
  },
  { label: 'The $2 Edit', to: '/the-2-edit', edit: true },
  { label: 'Sale', to: '/sale', accent: true },
];

export const announcements = ['Discover the latest arrivals.', 'Your next favourite look starts here.', 'Explore the VEYRA collection.'];

export const footerColumns: { heading: string; links: MenuLink[] }[] = [
  { heading: 'Shop', links: [{ label: 'New Arrivals', to: '/new' }, { label: 'Women', to: '/women' }, { label: 'Men', to: '/men' }, { label: 'Watches', to: '/watches' }, { label: 'Jewellery', to: '/jewellery' }, { label: 'The $2 Edit', to: '/the-2-edit' }, { label: 'Sale', to: '/sale' }] },
  { heading: 'Help', links: [{ label: 'Customer Support', to: '/info/support' }, { label: 'Track an order', to: '/track' }, { label: 'FAQs', to: '/info/faqs' }, { label: 'Shipping Information', to: '/info/shipping' }, { label: 'Returns and Refunds', to: '/info/returns' }] },
  { heading: 'Company', links: [{ label: 'About VEYRA', to: '/info/about' }, { label: 'Sell on VEYRA', to: '/sell' }, { label: 'Contact', to: '/info/contact' }, { label: 'Privacy Policy', to: '/info/privacy' }, { label: 'Terms and Conditions', to: '/info/terms' }] },
];

export const popularSearches = ['Linen shirt', 'Black dress', 'Sneakers', 'Trench', 'Gold earrings', 'Crossbody'];
