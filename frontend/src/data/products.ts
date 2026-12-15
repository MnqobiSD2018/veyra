import type { Category, Department, Group, Product, ProductColour, Shot } from '@/types';
import { slugify } from '@/utils/format';

/* Mock catalogue. Brands are fictional; photography is from Unsplash. */

const HEX: Record<string, string> = {
  Black: '#1a1a1a', Charcoal: '#3f4144', White: '#ffffff', Ivory: '#f3eee3', Chalk: '#e9e3d8', Sand: '#d9c6a8',
  Camel: '#b98a56', Taupe: '#a8958a', Silver: '#c3c5c8', Grey: '#a9abb0', Rust: '#b1532b', Tan: '#b8733a',
  Chestnut: '#7d3f22', Espresso: '#43302a', Burgundy: '#6e2232', Indigo: '#2c3f63', Denim: '#7794ae', Sky: '#b9c0d8',
  Navy: '#25324a', Olive: '#5c5f45', Gold: '#c9a253', Blush: '#dcb1a8', Rose: '#b76a70', Champagne: '#cfb994',
  Pearl: '#dcdcda', Terracotta: '#b4695b', Tortoise: '#6f4325', Dove: '#b7b9bd', Stripe: '#8a7a63',
};
export const colourHex = (name: string) => HEX[name] ?? '#cccccc';

type Point = [x: number, y: number];

/** Several photographs of the same piece. */
const set = (...ids: string[]): Shot[] => ids.map((id) => ({ id }));
/** One photograph plus two close crops of it, for pieces shot only once. */
const solo = (id: string, a: Point = [0.5, 0.38], b: Point = [0.5, 0.64]): Shot[] => [
  { id }, { id, zoom: 1.6, x: a[0], y: a[1] }, { id, zoom: 2.1, x: b[0], y: b[1] },
];
/** Adds a close crop to a short set. */
const plus = (shots: Shot[], x = 0.5, y = 0.5, zoom = 1.7): Shot[] => [...shots, { id: shots[0].id, zoom, x, y }];

const colour = (name: string, images: Shot[]): ProductColour => ({ name, hex: colourHex(name), images });

const SIZES = {
  women: ['XS', 'S', 'M', 'L', 'XL'],
  men: ['S', 'M', 'L', 'XL', 'XXL'],
  denim: ['24', '26', '28', '30', '32'],
  shoeW: ['36', '37', '38', '39', '40', '41'],
  shoeM: ['40', '41', '42', '43', '44', '45'],
  shoeU: ['37', '38', '39', '40', '41', '42', '43', '44'],
  belt: ['80 cm', '90 cm', '100 cm', '110 cm'],
  ring: ['50', '52', '54', '56'],
  one: ['One size'],
};

const GROUP: Record<Category, Group> = {
  "Women's Clothing": 'clothing', "Men's Clothing": 'clothing',
  Sneakers: 'shoes', Heels: 'shoes', Sandals: 'shoes', Boots: 'shoes', Loafers: 'shoes',
  Handbags: 'bags', Watches: 'watches', Jewellery: 'jewellery',
  Sunglasses: 'accessories', Belts: 'accessories', Wallets: 'accessories', Accessories: 'accessories',
};

interface Entry {
  name: string; brand: string; dept: Department; cat: Category; type?: string;
  price: number; was?: number; colours: ProductColour[]; sizes: keyof typeof SIZES;
  desc: string; material: string;
  /** n = new arrival, b = best seller, f = featured */
  flags?: string; stock?: number; out?: string[];
}

const V = 'VEYRA Studio', ORE = 'Maison Orée', NOOR = 'Atelier Noor', HAR = 'Harrow & Finch', KAR = 'Kariba Line', SAB = 'Sable Road', ONDE = 'Onde';
const W: Category = "Women's Clothing";
const M: Category = "Men's Clothing";

const entries: Entry[] = [
  // Women
  { name: 'Elia Relaxed Suit Jacket', brand: V, dept: 'women', cat: W, type: 'Tailoring', price: 198, sizes: 'women', flags: 'nbf', stock: 14, colours: [colour('Sand', set('1779406165962-7df12de281b1', '1779406166699-662a041a12a9', '1779406166737-bbf12abfdfe7'))], desc: 'An easy, slightly oversized jacket cut to be worn open over almost nothing. Soft shoulders, a deep lapel and just enough weight to hold its line.', material: '62% viscose, 34% recycled polyester, 4% elastane. Fully lined.' },
  { name: 'Aurelle Belted Trench', brand: ORE, dept: 'women', cat: W, type: 'Outerwear', price: 189, sizes: 'women', flags: 'bf', stock: 9, colours: [colour('Sand', solo('1633821879282-0c4e91f96232', [0.5, 0.3], [0.5, 0.75]))], desc: 'The trench, pared back. Storm flap, horn-effect buttons and a belt long enough to knot rather than buckle.', material: '100% cotton gabardine with a water-repellent finish.' },
  { name: 'Cassia Wrap Coat', brand: ORE, dept: 'women', cat: W, type: 'Outerwear', price: 245, was: 310, sizes: 'women', stock: 4, out: ['XS'], flags: 'f', colours: [colour('Camel', plus(set('1539533018447-63fcce2678e3', '1539533113208-f6df8cc8b543'), 0.5, 0.35))], desc: 'A double-faced wool coat with no buttons to interrupt it. Wrap, tie and go.', material: '70% wool, 30% recycled polyamide. Unlined, double-faced.' },
  { name: 'Noor Column Dress', brand: NOOR, dept: 'women', cat: W, type: 'Dresses', price: 148, sizes: 'women', flags: 'bf', stock: 18, colours: [colour('Black', solo('1623580674393-edf6eb7090f8', [0.5, 0.28], [0.45, 0.55]))], desc: 'A clean floor-length column with a high side split. It does the talking, so you don’t have to.', material: '94% crepe viscose, 6% elastane. Concealed back zip.' },
  { name: 'Solène Draped Maxi Dress', brand: NOOR, dept: 'women', cat: W, type: 'Dresses', price: 165, sizes: 'women', flags: 'nf', stock: 11, colours: [colour('Taupe', plus(set('1785354745594-c205b95004e2', '1785354745571-2b7df3fdfe50'), 0.5, 0.3, 1.6))], desc: 'Metres of fluid fabric fall from a fitted waist. Made for the moment you turn around.', material: '100% lyocell with a soft, matte drape.' },
  { name: 'Lune Satin Slip Dress', brand: NOOR, dept: 'women', cat: W, type: 'Dresses', price: 128, was: 160, sizes: 'women', stock: 7, flags: 'b', colours: [colour('Silver', solo('1664076458686-3449062080ac', [0.5, 0.35], [0.5, 0.65]))], desc: 'Bias-cut satin that skims rather than clings, with a low back and fine straps.', material: '100% recycled satin. Hand wash cold.' },
  { name: 'Ombra Sculpted Dress', brand: SAB, dept: 'women', cat: W, type: 'Dresses', price: 96, sizes: 'women', flags: 'n', stock: 22, colours: [colour('Taupe', solo('1763551229890-64e97d845251', [0.45, 0.3], [0.5, 0.62]))], desc: 'A close, second-skin midi in double-layered jersey. Holds its shape from desk to dinner.', material: '88% modal, 12% elastane.' },
  { name: 'Isola Open-Collar Mini Dress', brand: V, dept: 'women', cat: W, type: 'Dresses', price: 118, sizes: 'women', flags: 'nf', stock: 13, colours: [colour('White', plus(set('1583346292527-522309cc9be3', '1583346218633-2cc571c517c7'), 0.5, 0.32))], desc: 'Crisp, sleeveless and sharply collared. The shirt dress with the shirt edited out.', material: '55% linen, 45% viscose.' },
  { name: 'Palma Off-Shoulder Mini', brand: SAB, dept: 'women', cat: W, type: 'Dresses', price: 67, was: 84, sizes: 'women', stock: 6, colours: [colour('White', solo('1615453590051-9cc24146d6ae', [0.5, 0.3], [0.5, 0.5]))], desc: 'Gathered and tiered, with sleeves that sit just off the shoulder. Holiday dressing, whether or not you are on one.', material: '100% cotton poplin.' },
  { name: 'Rhea Tailored Blazer', brand: V, dept: 'women', cat: W, type: 'Tailoring', price: 158, sizes: 'women', flags: 'bf', stock: 20, colours: [colour('Black', plus(set('1775704848013-d28bcc9bc042', '1775704847874-1f9f403e4edb'), 0.5, 0.4))], desc: 'A single-breasted blazer with a strong shoulder and a longer body. Wears equally well with denim or bare legs.', material: '64% polyester, 32% viscose, 4% elastane. Satin lined.' },
  { name: 'Maren Oversized Blazer', brand: V, dept: 'women', cat: W, type: 'Tailoring', price: 172, sizes: 'women', flags: 'n', stock: 8, colours: [colour('White', set('1793652060620-96ac34361067', '1793655522219-2145b876a32a', '1793655534046-95d3346ec2f5'))], desc: 'Borrowed proportions in clean optic white. Roll the sleeves and treat it as a dress.', material: '98% cotton twill, 2% elastane.' },
  { name: 'Orla Fluid Suit Jacket', brand: ORE, dept: 'women', cat: W, type: 'Tailoring', price: 176, was: 220, sizes: 'women', stock: 5, colours: [colour('Camel', set('1668952135120-7d997b1b3778', '1668952135137-ecce16edf5b5', '1668952135061-2bd8d2638fda'))], desc: 'Tailoring that moves. An unstructured jacket with dropped shoulders and a long, loose line.', material: '100% lyocell twill.' },
  { name: 'Halden Cable Knit', brand: HAR, dept: 'women', cat: W, type: 'Knitwear', price: 112, sizes: 'women', flags: 'b', stock: 16, colours: [colour('Chalk', solo('1574201635302-388dd92a4c3f', [0.5, 0.35], [0.6, 0.6]))], desc: 'A generous, heavyweight jumper for cold highveld mornings.', material: '60% wool, 40% cotton. 5-gauge cable.' },
  { name: 'Vesper Leather Jacket', brand: SAB, dept: 'women', cat: W, type: 'Outerwear', price: 298, sizes: 'women', flags: 'f', stock: 6, out: ['XL'], colours: [colour('Black', solo('1562751361-8839562e351b', [0.5, 0.35], [0.5, 0.5]))], desc: 'A cropped leather jacket with minimal hardware and a collar you will want to turn up.', material: '100% lambskin, cotton lining.' },
  { name: 'Siena High-Rise Trousers', brand: V, dept: 'women', cat: W, type: 'Trousers', price: 88, was: 110, sizes: 'women', stock: 12, colours: [colour('Rust', solo('1551854838-212c50b4c184', [0.5, 0.45], [0.5, 0.6]))], desc: 'A sharply creased, high-waisted trouser in a colour that does the styling for you.', material: '68% viscose, 28% polyamide, 4% elastane.' },
  { name: 'Calla Off-Shoulder Blouse', brand: NOOR, dept: 'women', cat: W, type: 'Tops', price: 74, sizes: 'women', stock: 15, colours: [colour('White', solo('1671549845004-2770b1aa8dc5', [0.5, 0.35], [0.5, 0.6]))], desc: 'Billowed sleeves, an elasticated neckline and an unfussy romantic streak.', material: '100% cotton voile.' },
  { name: 'Tamsin Straight Jean', brand: HAR, dept: 'women', cat: W, type: 'Denim', price: 92, sizes: 'denim', flags: 'bf', stock: 30, out: ['24'], colours: [colour('Denim', set('1789110854969-94d36ba7636e', '1789110853913-5bf5df25661e', '1789110853382-0e9179793312')), colour('Indigo', plus(set('1789110854236-8de32351d62a'), 0.5, 0.25, 1.8))], desc: 'High on the waist, straight through the leg, cropped at the ankle. The pair you reach for without thinking.', material: '99% organic cotton, 1% elastane. 12 oz denim.' },
  { name: 'Marlo Utility Co-ord', brand: SAB, dept: 'women', cat: W, type: 'Sets', price: 134, sizes: 'women', flags: 'n', stock: 10, colours: [colour('Chalk', set('1638206824023-4202268b34ad', '1638206824094-f7b52ad3c934', '1638206824103-855ac4dcd15c'))], desc: 'A matching overshirt and tapered trouser. Two decisions made in one.', material: '100% brushed cotton.' },

  // Men
  { name: 'Hollis Wool Overcoat', brand: HAR, dept: 'men', cat: M, type: 'Outerwear', price: 265, sizes: 'men', flags: 'bf', stock: 9, colours: [colour('Camel', plus(set('1665832102183-b232574131ff', '1665832103026-462c445cad5b'), 0.5, 0.35))], desc: 'A knee-length overcoat in dense camel wool, cut with enough room for a roll-neck underneath.', material: '80% wool, 20% recycled polyamide.' },
  { name: 'Ashdown City Coat', brand: HAR, dept: 'men', cat: M, type: 'Outerwear', price: 240, was: 320, sizes: 'men', stock: 3, out: ['S', 'XXL'], flags: 'f', colours: [colour('Grey', plus(set('1635205383450-e0fee6fe73c4', '1635205383325-aa3e6fb5ba55'), 0.5, 0.4))], desc: 'Pale grey, single-breasted and worn best over black. The quiet way to be noticed.', material: '75% wool, 25% viscose.' },
  { name: 'Laurent Double-Breasted Suit', brand: ORE, dept: 'men', cat: M, type: 'Tailoring', price: 385, sizes: 'men', flags: 'nf', stock: 5, colours: [colour('Ivory', set('1795642106333-224e7f5fdefa', '1795642106359-ce31639df991', '1795642106357-a8e2c35c938f'))], desc: 'A full suit in warm ivory with peak lapels and a fluid, wide-leg trouser.', material: '100% tropical wool. Half canvas construction.' },
  { name: 'Camden Soft Blazer', brand: HAR, dept: 'men', cat: M, type: 'Tailoring', price: 168, sizes: 'men', stock: 11, colours: [colour('Tan', solo('1697319501786-8f5dc64326ad', [0.5, 0.35], [0.5, 0.55]))], desc: 'Unlined and unpadded, so it behaves more like a cardigan than a jacket.', material: '52% cotton, 48% linen.' },
  { name: 'Stirling Leather Jacket', brand: SAB, dept: 'men', cat: M, type: 'Outerwear', price: 320, sizes: 'men', flags: 'b', stock: 7, colours: [colour('Black', solo('1675877879221-871aa9f7c314', [0.5, 0.35], [0.5, 0.55]))], desc: 'A clean moto jacket that will look better in five years than it does today.', material: '100% cowhide, viscose lining.' },
  { name: 'Essential Heavy Tee', brand: V, dept: 'men', cat: M, type: 'T-Shirts', price: 32, sizes: 'men', flags: 'bf', stock: 60, colours: [colour('White', plus(set('1521572163474-6864f9cf17ab', '1576417677416-6ca3adfb5435'), 0.5, 0.2))], desc: 'A substantial cotton tee with a close collar that keeps its shape wash after wash.', material: '100% combed cotton, 240 gsm.' },
  { name: 'Kariba Linen Camp Shirt', brand: KAR, dept: 'men', cat: M, type: 'Shirts', price: 58, sizes: 'men', flags: 'nbf', stock: 34, colours: [colour('Ivory', plus(set('1713881587420-113c1c43e28a', '1713881676551-b16f22ce4719'), 0.5, 0.42)), colour('White', plus(set('1713881604560-085594ed2c3d'), 0.5, 0.42)), colour('Sky', plus(set('1713881842156-3d9ef36418cc'), 0.5, 0.42)), colour('Navy', plus(set('1713881649391-a1c8ddaf83cd'), 0.5, 0.42))], desc: 'Cut square and worn loose, in a linen that gets softer every time you take it to the lake.', material: '100% European linen, garment washed.' },
  { name: 'Rowan Striped Shirt', brand: KAR, dept: 'men', cat: M, type: 'Shirts', price: 78, sizes: 'men', flags: 'n', stock: 17, colours: [colour('Stripe', set('1791631064425-0e7e04aa9a95', '1791631064348-0337580f80d1', '1791631064154-cee0331c8c1e', '1791631064238-db745b659500'))], desc: 'Earth-toned stripes on a brushed cotton shirt with a soft, unfused collar.', material: '100% brushed cotton.' },
  { name: 'Nyanga Knit Polo', brand: KAR, dept: 'men', cat: M, type: 'Knitwear', price: 68, sizes: 'men', flags: 'nb', stock: 21, colours: [colour('Camel', set('1761956255479-484d7d4fe68a', '1761956260682-fe12109d7878', '1761956261160-5219e7d7fd52', '1761956259746-87f51318d347'))], desc: 'An open-collar polo in fine-gauge knit. Relaxed enough for Sunday, smart enough for Monday.', material: '70% cotton, 30% silk-touch viscose.' },
  { name: 'Soren Merino Roll-Neck', brand: ORE, dept: 'men', cat: M, type: 'Knitwear', price: 94, was: 120, sizes: 'men', stock: 8, colours: [colour('Burgundy', set('1642886512785-b5fee9faad7f', '1642886512884-529c2fa16aa9', '1642886512782-937cd45bdf64'))], desc: 'A slim merino roll-neck in deep burgundy. Layers under tailoring, stands up alone.', material: '100% extra-fine merino.' },
  { name: 'Fenn Roll-Neck', brand: V, dept: 'men', cat: M, type: 'Knitwear', price: 86, sizes: 'men', stock: 14, colours: [colour('Ivory', solo('1516914943479-89db7d9ae7f2', [0.5, 0.45], [0.5, 0.7]))], desc: 'A light roll-neck in the softest ivory, for wearing close to the skin.', material: '85% cotton, 15% cashmere.' },
  { name: 'Arden Zip Hoodie', brand: V, dept: 'men', cat: M, type: 'Sweats', price: 72, sizes: 'men', flags: 'b', stock: 26, colours: [colour('Charcoal', solo('1677538537484-324385aff147', [0.5, 0.4], [0.5, 0.65]))], desc: 'A dense, logo-free hoodie with a double-layer hood that sits properly.', material: '100% loopback cotton, 420 gsm.' },

  // Shoes
  { name: 'Orbit Court Sneaker', brand: ONDE, dept: 'unisex', cat: 'Sneakers', price: 118, sizes: 'shoeU', flags: 'bf', stock: 28, colours: [colour('Sand', set('1603808033192-082d6919d3e1', '1603808033176-9d134e6f2c74', '1603808033596-5d1fa1629eae', '1603808033587-935942847de4'))], desc: 'White leather, sand suede and a sole that has been kept deliberately plain.', material: 'Leather and suede upper, natural rubber sole.' },
  { name: 'Cloud Low Sneaker', brand: ONDE, dept: 'women', cat: 'Sneakers', price: 124, sizes: 'shoeW', flags: 'nbf', stock: 19, out: ['36'], colours: [colour('Chalk', set('1622760806530-3cb6301c087d', '1622760807800-66cf1466fc08', '1622760806364-5ccac8096b59', '1622760808027-095ea611f657'))], desc: 'Tone-on-tone chalk from lace to sole. The sneaker for people who say they don’t wear sneakers.', material: 'Full-grain leather, padded textile lining.' },
  { name: 'Lyra Pointed Pump', brand: ORE, dept: 'women', cat: 'Heels', price: 132, sizes: 'shoeW', flags: 'bf', stock: 15, colours: [colour('Black', set('1596703263926-eb0762ee17e4', '1596702874230-b5706dfb5bc7', '1596702876489-9d11e5806161'))], desc: 'A sharply pointed pump on a 95 mm heel, balanced so you can walk in it as well as stand.', material: 'Polished leather, leather lining.' },
  { name: 'Adèle Pointed Pump', brand: ORE, dept: 'women', cat: 'Heels', price: 102, was: 128, sizes: 'shoeW', stock: 6, colours: [colour('Blush', solo('1535043934128-cf0b28d52f95', [0.45, 0.45], [0.5, 0.7]))], desc: 'A soft neutral pump that lengthens the leg and disappears into the outfit.', material: 'Patent leather, leather lining.' },
  { name: 'Triad Strappy Heel', brand: NOOR, dept: 'women', cat: 'Heels', price: 138, sizes: 'shoeW', flags: 'nf', stock: 12, colours: [colour('Black', set('1789110519471-74ac17dd1cf6', '1789110519274-5613cdc02fb2')), colour('Silver', set('1789110519282-744f4955e1ba', '1789110519500-00ec76088f81')), colour('Gold', plus(set('1789110519321-f598dd52c7fd'), 0.5, 0.6))], desc: 'Three fine straps, one slender heel. Choose your metal.', material: 'Mirror-finish leather, 100 mm heel.' },
  { name: 'Paloma Crossover Slide', brand: KAR, dept: 'women', cat: 'Sandals', price: 51, was: 64, sizes: 'shoeW', flags: 'b', stock: 18, colours: [colour('Tan', solo('1613662632164-7f2b081a5b46', [0.35, 0.5], [0.65, 0.5]))], desc: 'Two wide leather straps and a moulded footbed. Summer, solved.', material: 'Vegetable-tanned leather, rubber sole.' },
  { name: 'Mono Slide', brand: ONDE, dept: 'unisex', cat: 'Sandals', price: 56, sizes: 'shoeU', stock: 24, flags: 'n', colours: [colour('Black', set('1793993534085-5d1ecbf1647a', '1793993536134-93f560a05b8a', '1793993541212-79d531634527'))], desc: 'A monolithic all-black slide with a single smooth strap.', material: 'Smooth leather strap, EVA footbed.' },
  { name: 'Zambezi Leather Sandal', brand: KAR, dept: 'men', cat: 'Sandals', price: 78, sizes: 'shoeM', stock: 13, colours: [colour('Espresso', solo('1628375385879-1af64230c2e1', [0.5, 0.75], [0.55, 0.8]))], desc: 'A hardworking two-strap sandal with a contoured sole, made for long, warm days.', material: 'Oiled leather, cork and rubber sole.' },
  { name: 'Harlow Chelsea Boot', brand: HAR, dept: 'women', cat: 'Boots', price: 176, sizes: 'shoeW', flags: 'bf', stock: 10, colours: [colour('Tan', solo('1605733160314-4fc7dac4bb16', [0.45, 0.5], [0.6, 0.65])), colour('Black', solo('1605732440685-d0654d81aa30', [0.5, 0.45], [0.5, 0.65]))], desc: 'A low-heeled ankle boot with a gently almond toe, in soft suede or polished black.', material: 'Suede or calf leather, stacked heel.' },
  { name: 'Nocturne Stiletto Boot', brand: NOOR, dept: 'women', cat: 'Boots', price: 198, sizes: 'shoeW', flags: 'n', stock: 5, out: ['41'], colours: [colour('Black', solo('1605733513549-de9b150bd70d', [0.5, 0.35], [0.5, 0.7]))], desc: 'A fitted ankle boot on a fine heel. Evening wear, from the ground up.', material: 'Nappa leather, 105 mm heel.' },
  { name: 'Alder Lace-Up Boot', brand: HAR, dept: 'men', cat: 'Boots', price: 210, sizes: 'shoeM', flags: 'bf', stock: 8, colours: [colour('Espresso', set('1608256246200-53e635b5b65f', '1608256255256-411200dde1ee', '1608256301056-3806c4970e64', '1608256285861-02f5c607e454'))], desc: 'A Goodyear-welted boot in grained leather. Resole it, don’t replace it.', material: 'Pebble-grain leather, Goodyear welt.' },
  { name: 'Conti Horsebit Loafer', brand: ORE, dept: 'men', cat: 'Loafers', price: 158, sizes: 'shoeM', flags: 'n', stock: 9, colours: [colour('Chestnut', solo('1616406432452-07bc5938759d', [0.4, 0.45], [0.6, 0.55]))], desc: 'A burnished loafer with a slim metal bit. Wear without socks, or with very good ones.', material: 'Hand-burnished calf leather.' },
  { name: 'Dario Suede Loafer', brand: ORE, dept: 'men', cat: 'Loafers', price: 118, was: 148, sizes: 'shoeM', stock: 0, colours: [colour('Camel', solo('1676121270762-47c8d3a7b9d5', [0.35, 0.45], [0.65, 0.45]))], desc: 'Buttery suede on a flexible sole, with a slim metal bit.', material: 'Suede upper, leather lining.' },

  // Bags
  { name: 'Safari Leather Tote', brand: KAR, dept: 'women', cat: 'Handbags', type: 'Totes', price: 168, sizes: 'one', flags: 'bf', stock: 11, colours: [colour('Tan', solo('1624687943971-e86af76d57de', [0.5, 0.6], [0.5, 0.35]))], desc: 'A tall, unlined tote in waxed leather that marks and mellows as you use it.', material: 'Waxed full-grain leather. Fits a 13-inch laptop.' },
  { name: 'Mercer Top-Handle Bag', brand: HAR, dept: 'women', cat: 'Handbags', type: 'Top handles', price: 224, sizes: 'one', stock: 6, flags: 'f', colours: [colour('Chestnut', plus(set('1691480150204-66dd1eb77391', '1691480250099-a63081ecfcb8'), 0.5, 0.55))], desc: 'A polished everyday holdall with twin handles and a roomy, zipped interior.', material: 'Polished calf leather, brass hardware.' },
  { name: 'Mini Camera Crossbody', brand: V, dept: 'unisex', cat: 'Handbags', type: 'Crossbody', price: 98, sizes: 'one', flags: 'bf', stock: 23, colours: [colour('Black', set('1620786514684-ff35b5aae55e', '1620786514663-8c3f57ffe17c', '1620786514669-06e2340fce71'))], desc: 'Phone, cards, keys, lipstick. A compact crossbody for everything that matters.', material: 'Pebbled leather, adjustable strap.' },
  { name: 'Arc Structured Tote', brand: V, dept: 'women', cat: 'Handbags', type: 'Totes', price: 186, sizes: 'one', stock: 9, colours: [colour('Black', plus(set('1614179689702-355944cd0918', '1614179689741-0ebd3f0ff34b'), 0.5, 0.6))], desc: 'A work bag with posture. Structured sides, twin handles and a clean front.', material: 'Saffiano-finish leather, microsuede lining.' },
  { name: 'Juno Flap Bag', brand: NOOR, dept: 'women', cat: 'Handbags', type: 'Top handles', price: 154, sizes: 'one', flags: 'nf', stock: 10, colours: [colour('Black', set('1618274181513-c5b7e595a2e7', '1618274181543-076b04f00c1e')), colour('Rose', set('1618274199869-89066d856879', '1618274199893-032d7339e2f1'))], desc: 'A neat barrel shape with a turn-lock flap and a detachable strap.', material: 'Smooth calf leather, polished hardware.' },
  { name: 'Petal Pleated Bag', brand: NOOR, dept: 'women', cat: 'Handbags', type: 'Top handles', price: 142, sizes: 'one', flags: 'nf', stock: 7, colours: [colour('Pearl', set('1761646237863-3346a1257e68', '1761646237922-274f46f9ea6c', '1761646237959-30ae5ad82d36')), colour('Champagne', plus(set('1761646238176-b480909e6ba6'), 0.5, 0.65))], desc: 'Sculptural pleats that open like a fan. Half bag, half object.', material: 'Pleated recycled satin, rigid handle.' },
  { name: 'Dove Satchel', brand: ORE, dept: 'women', cat: 'Handbags', type: 'Top handles', price: 172, sizes: 'one', flags: 'b', stock: 8, colours: [colour('Dove', set('1683921470299-b8f0f3331657', '1683921377994-928bd73b889f')), colour('Blush', plus(set('1683921590274-a83862cb11c3'), 0.5, 0.5))], desc: 'A small, ladylike satchel in barely-there colour with a slim top handle.', material: 'Grained calf leather.' },
  { name: 'Marsh Shoulder Bag', brand: V, dept: 'women', cat: 'Handbags', type: 'Shoulder bags', price: 109, was: 136, sizes: 'one', stock: 5, colours: [colour('Chestnut', solo('1594633313593-bab3825d0caf', [0.5, 0.62], [0.5, 0.68]))], desc: 'A small croc-embossed flap bag on a wide, comfortable strap.', material: 'Croc-embossed calf leather, cotton lining.' },
  { name: 'Transit Crossbody', brand: HAR, dept: 'men', cat: 'Handbags', type: 'Crossbody', price: 104, sizes: 'one', stock: 14, flags: 'n', colours: [colour('Black', set('1709898838174-83c3e155654c', '1709898131972-084f7342eaa0', '1709899373206-26c623817a49', '1709899629440-64da054379d4'))], desc: 'A slim, hands-free case with two zipped compartments and an easy strap.', material: 'Full-grain leather, cotton lining.' },
  { name: 'Rivet Leather Backpack', brand: SAB, dept: 'unisex', cat: 'Handbags', type: 'Backpacks', price: 164, sizes: 'one', flags: 'b', stock: 12, colours: [colour('Terracotta', set('1622560480605-d83c853bc5c3', '1622560257067-108402fcedc0')), colour('Burgundy', set('1622560480654-d96214fdc887', '1622560482379-c9813322e95a', '1622560482357-789dc8a50923'))], desc: 'A grown-up backpack in soft leather with a single front pocket and no visible branding.', material: 'Milled leather, twill lining.' },

  // Watches
  { name: 'Meridian Chronograph', brand: ONDE, dept: 'men', cat: 'Watches', type: 'Chronograph', price: 245, sizes: 'one', flags: 'bf', stock: 9, colours: [colour('Espresso', solo('1542496658-e33a6d0d50f6', [0.5, 0.5], [0.5, 0.28]))], desc: 'A cream dial, three registers and a strap that will wear in beautifully.', material: '42 mm steel case, quartz movement, leather strap.' },
  { name: 'Linear 38', brand: ONDE, dept: 'unisex', cat: 'Watches', type: 'Minimal', price: 145, sizes: 'one', flags: 'bf', stock: 16, colours: [colour('Taupe', solo('1524592094714-0f0654e20314', [0.5, 0.55], [0.5, 0.3]))], desc: 'A white dial, thin markers and nothing else. Time, without the noise.', material: '38 mm steel case, quartz movement, leather strap.' },
  { name: 'Eclipse Watch', brand: ONDE, dept: 'men', cat: 'Watches', type: 'Minimal', price: 165, sizes: 'one', flags: 'nf', stock: 12, colours: [colour('Tan', solo('1565530557873-14ab8a68a85b', [0.5, 0.5], [0.5, 0.25])), colour('Black', solo('1565531185009-b89c734b9719', [0.5, 0.5], [0.6, 0.6]))], desc: 'A matte black dial on warm tan leather, or blacked out completely.', material: '41 mm matte steel case, quartz movement.' },
  { name: 'Savanna Wood Watch', brand: KAR, dept: 'unisex', cat: 'Watches', type: 'Bracelet', price: 168, was: 210, sizes: 'one', stock: 4, colours: [colour('Chestnut', set('1771734038906-f046f89967d1', '1771734038750-ff6269568e38', '1771734038693-f6100136d7c1', '1771734038910-162d5c912fd3'))], desc: 'An angular bracelet watch in two-tone timber. No two grains are alike.', material: 'Sandalwood case and bracelet, quartz movement.' },
  { name: 'Rosé Slim Watch', brand: ONDE, dept: 'women', cat: 'Watches', type: 'Minimal', price: 138, sizes: 'one', flags: 'n', stock: 13, colours: [colour('Blush', solo('1580226223521-5412ec88237a', [0.5, 0.45], [0.45, 0.7]))], desc: 'A fine rose-toned case with a pale dial and an even paler strap.', material: '34 mm rose-tone case, quartz movement, leather strap.' },
  { name: 'Heritage Dress Watch', brand: ORE, dept: 'men', cat: 'Watches', type: 'Dress', price: 295, sizes: 'one', stock: 5, colours: [colour('Silver', solo('1717157197005-b851de4abc63', [0.5, 0.5], [0.5, 0.65]))], desc: 'Slim, silver and correct. A proper dress watch on a black strap.', material: '39 mm steel case, sapphire crystal, leather strap.' },

  // Jewellery
  { name: 'Halo Pendant', brand: NOOR, dept: 'women', cat: 'Jewellery', type: 'Necklaces', price: 64, sizes: 'one', flags: 'bf', stock: 20, colours: [colour('Gold', solo('1783541507490-edb026e2a961', [0.55, 0.65], [0.5, 0.4]))], desc: 'A smooth open ring on a fine snake chain. Simple enough to never take off.', material: '18k gold-plated brass, 45 cm chain.' },
  { name: 'Cord Chain', brand: SAB, dept: 'unisex', cat: 'Jewellery', type: 'Necklaces', price: 118, sizes: 'one', stock: 9, flags: 'f', colours: [colour('Gold', solo('1771734065116-61e16b353ded', [0.4, 0.5], [0.35, 0.7]))], desc: 'A weighty, flat-linked chain that sits right on the collarbone.', material: '18k gold-plated steel, 50 cm.' },
  { name: 'Fold Hoops', brand: NOOR, dept: 'women', cat: 'Jewellery', type: 'Earrings', price: 52, sizes: 'one', flags: 'n', stock: 17, colours: [colour('Gold', plus(set('1615655114865-4cc1bda5901e', '1615655096345-61a54750068d'), 0.5, 0.45))], desc: 'Two metals folded into one generous hoop.', material: 'Gold and rhodium-plated brass.' },
  { name: 'Droplet Earrings', brand: NOOR, dept: 'women', cat: 'Jewellery', type: 'Earrings', price: 48, sizes: 'one', flags: 'bf', stock: 25, colours: [colour('Gold', set('1727990865600-91f8cb8b0168', '1727990864588-757416bf8062', '1727990865472-bcc8f35ef1a4'))], desc: 'Polished, liquid-looking drops that catch the light every time you turn your head.', material: '18k gold-plated brass, silver posts.' },
  { name: 'Tidal Pearl Earrings', brand: NOOR, dept: 'women', cat: 'Jewellery', type: 'Earrings', price: 58, sizes: 'one', flags: 'n', stock: 14, colours: [colour('Pearl', plus(set('1682822749969-61a63203c501', '1682822801057-d05f74a07a2f'), 0.5, 0.55))], desc: 'Baroque freshwater pearls, each one slightly and pleasingly different.', material: 'Freshwater pearl, gold-plated silver.' },
  { name: 'Shoreline Pearl Ring', brand: NOOR, dept: 'women', cat: 'Jewellery', type: 'Rings', price: 72, sizes: 'ring', stock: 8, colours: [colour('Gold', set('1748679451503-f0d7f150817b', '1748679451184-97ddab571605', '1748679451857-2a25d0808857'))], desc: 'Fine stacked bands holding a trio of small pearls.', material: 'Gold-plated sterling silver, freshwater pearl.' },
  { name: 'Everyday Ring Set', brand: V, dept: 'women', cat: 'Jewellery', type: 'Rings', price: 45, was: 56, sizes: 'ring', stock: 11, colours: [colour('Gold', plus(set('1631982690223-8aa4be0a2497', '1631982686092-e6561a853187'), 0.5, 0.45))], desc: 'Slim bands made to be mixed, stacked and occasionally lost in coat pockets.', material: 'Gold-plated sterling silver.' },

  // Sunglasses, belts, wallets, accessories
  { name: 'Rue Sunglasses', brand: V, dept: 'unisex', cat: 'Sunglasses', price: 78, sizes: 'one', flags: 'bf', stock: 22, colours: [colour('Black', solo('1584036553516-bf83210aa16c', [0.4, 0.5], [0.6, 0.52]))], desc: 'A half-rim black frame with lightly graduated lenses.', material: 'Acetate frame, UV400 lenses.' },
  { name: 'Mira Oversized Sunglasses', brand: ORE, dept: 'women', cat: 'Sunglasses', price: 86, sizes: 'one', flags: 'nf', stock: 13, colours: [colour('Champagne', solo('1508296695146-257a814070b4', [0.4, 0.5], [0.6, 0.5]))], desc: 'Large, softly squared and tinted like late afternoon.', material: 'Bio-acetate frame, gradient UV400 lenses.' },
  { name: 'Siesta Tortoise Sunglasses', brand: KAR, dept: 'unisex', cat: 'Sunglasses', price: 92, sizes: 'one', flags: 'n', stock: 15, colours: [colour('Tortoise', plus(set('1760446031507-ed534e0f9605', '1760446032400-506ec8963e6a'), 0.5, 0.5))], desc: 'Warm tortoiseshell with deep brown lenses for strong midday sun.', material: 'Acetate frame, polarised UV400 lenses.' },
  { name: 'Orbis Round Sunglasses', brand: SAB, dept: 'unisex', cat: 'Sunglasses', price: 74, sizes: 'one', stock: 18, colours: [colour('Black', solo('1587310311582-aa7610e90826', [0.4, 0.5], [0.6, 0.5]))], desc: 'Round dark lenses with a slim keyhole bridge.', material: 'Acetate frame, UV400 lenses.' },
  { name: 'Sol Square Aviator', brand: SAB, dept: 'unisex', cat: 'Sunglasses', price: 66, was: 88, sizes: 'one', stock: 7, colours: [colour('Gold', solo('1589642380614-4a8c2147b857', [0.45, 0.5], [0.6, 0.45]))], desc: 'A squared-off aviator with fine gold wire and amber lenses.', material: 'Metal frame, gradient UV400 lenses.' },
  { name: 'Bridle Leather Belt', brand: HAR, dept: 'men', cat: 'Belts', price: 42, sizes: 'belt', flags: 'b', stock: 27, colours: [colour('Tan', solo('1666723043169-22e29545675c', [0.5, 0.5], [0.6, 0.65]))], desc: 'One length of thick leather and a solid square buckle.', material: 'English bridle leather, 35 mm.' },
  { name: 'Woven Leather Belt', brand: HAR, dept: 'men', cat: 'Belts', price: 46, sizes: 'belt', stock: 12, colours: [colour('Espresso', solo('1711443982852-b3df5c563448', [0.5, 0.45], [0.55, 0.65]))], desc: 'Hand-braided, so every point is a belt hole.', material: 'Braided calf leather, 30 mm.' },
  { name: 'Field Belt', brand: SAB, dept: 'unisex', cat: 'Belts', price: 30, was: 38, sizes: 'belt', stock: 10, colours: [colour('Olive', solo('1752386223406-b3d94092d790', [0.55, 0.5], [0.35, 0.5]))], desc: 'A wide olive belt with an antiqued buckle.', material: 'Waxed leather, 40 mm.' },
  { name: 'Grain Bifold Wallet', brand: HAR, dept: 'men', cat: 'Wallets', price: 48, sizes: 'one', flags: 'bf', stock: 21, colours: [colour('Tan', solo('1628483211662-9bcc692c46dc', [0.5, 0.45], [0.35, 0.5]))], desc: 'A slim bifold that will take on the shape of your pocket.', material: 'Vegetable-tanned leather. Six card slots.' },
  { name: 'Card Sleeve', brand: V, dept: 'unisex', cat: 'Wallets', price: 32, sizes: 'one', flags: 'n', stock: 33, colours: [colour('Black', solo('1601592996763-f05c9c80a7f1', [0.45, 0.45], [0.6, 0.6]))], desc: 'Four cards, folded notes, no bulk.', material: 'Pebbled calf leather.' },
  { name: 'Harbour Bifold', brand: ONDE, dept: 'men', cat: 'Wallets', price: 54, sizes: 'one', stock: 9, colours: [colour('Navy', plus(set('1579014134953-1580d7f123f3', '1579014135336-204aa2f9a7b5'), 0.5, 0.55))], desc: 'A deep navy bifold with a full-length note section.', material: 'Smooth calf leather. Eight card slots.' },
  { name: 'Panama Straw Hat', brand: KAR, dept: 'unisex', cat: 'Accessories', type: 'Hats', price: 62, sizes: 'one', flags: 'nf', stock: 12, colours: [colour('Sand', solo('1752014364743-e80acc2c9b6e', [0.5, 0.35], [0.5, 0.5]))], desc: 'Tightly woven straw with a tan leather band. Bring your own veranda.', material: 'Toquilla straw, leather band.' },
  { name: 'Wren Felt Hat', brand: SAB, dept: 'women', cat: 'Accessories', type: 'Hats', price: 68, sizes: 'one', stock: 8, colours: [colour('Blush', solo('1548652035-16d4cacff1e6', [0.5, 0.3], [0.5, 0.45]))], desc: 'A soft, wide brim in dusty rose wool felt.', material: '100% wool felt.' },
  { name: 'Ribbed Beanie', brand: V, dept: 'unisex', cat: 'Accessories', type: 'Hats', price: 28, sizes: 'one', flags: 'b', stock: 40, colours: [colour('Sand', set('1775805043561-832a11d75870', '1775805043556-cac2163574ea', '1775805043471-102a8653952f'))], desc: 'A chunky rib with a deep turn-up.', material: '50% wool, 50% recycled acrylic.' },
  { name: 'Liquid Silk Scarf', brand: NOOR, dept: 'women', cat: 'Accessories', type: 'Scarves', price: 54, sizes: 'one', flags: 'b', stock: 16, colours: [colour('Ivory', set('1606259458027-54d2a728b6ab', '1606259457951-2aad1ee3ecf2', '1606259457945-67dc66271ee6'))], desc: 'A generous square of heavy ivory silk, for neck, hair or handbag.', material: '100% mulberry silk twill, 90 × 90 cm.' },
];

export const products: Product[] = entries.map((e, i) => {
  const flags = e.flags ?? '';
  const stock = e.stock ?? 12;
  const spread = (i * 7919 + 53) % 97; // stable spread, so popularity and recency orders look natural
  return {
    id: `vy-${String(i + 1).padStart(3, '0')}`,
    slug: slugify(e.name),
    name: e.name, brand: e.brand, department: e.dept,
    category: e.cat, group: GROUP[e.cat], type: e.type ?? e.cat,
    description: e.desc, material: e.material,
    price: e.price, originalPrice: e.was,
    colours: e.colours, sizes: SIZES[e.sizes], soldOutSizes: e.out ?? [],
    stock, stockStatus: stock === 0 ? 'sold-out' : stock <= 5 ? 'low-stock' : 'in-stock',
    featured: flags.includes('f'), isNew: flags.includes('n'), bestSeller: flags.includes('b'),
    unitsSold: spread + (flags.includes('b') ? 400 : 60),
    addedOrder: spread + (flags.includes('n') ? 200 : 0),
  };
});

const byId = new Map(products.map((p) => [p.id, p]));
const bySlug = new Map(products.map((p) => [p.slug, p]));
export const getProduct = (id: string) => byId.get(id);
export const getProductBySlug = (slug = '') => bySlug.get(slug);
