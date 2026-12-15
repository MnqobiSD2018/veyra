# Storefront audit (Step 1)

This audit covers the VEYRA 1.0 frontend as it stood before backend work began, in December 2026. Its purpose is to record what each later step replaces and what it must keep.

## Stack

React 19, TypeScript 7, Vite 8, Tailwind CSS v4 (tokens live in `index.css`), React Router 7 with a data router and lazy-loaded routes, Framer Motion 15, Lucide icons, and self-hosted fonts (Bodoni Moda and Instrument Sans). The project has no state library: everything uses React context plus `localStorage` under keys starting with `veyra.`.

## What exists and works (keep)

| Area | Where | Notes |
|---|---|---|
| Design system | `index.css`, `components/common/*` | Black, ivory, beige and champagne tokens, buttons, fields, drawers, toasts, skeletons and empty states |
| Layout and navigation | `components/layout`, `components/navigation` | Announcement bar, mega menu, mobile menu, footer |
| Catalogue | `pages/Shop`, `components/product/*`, `hooks/useCatalogueFilters` | Filters, sorting, filter drawer, and filters kept in the URL |
| Product page | `pages/ProductDetails`, `ProductGallery`, `ColourSwatches`, `SizeSelector`, `SizeGuide` | Gallery changes per colour, has swipe and zoom, size guide, complete-the-look and related products |
| Search | `components/search/SearchOverlay`, `pages/Search` | Local ranked search with suggestions |
| Bag | `context/CartContext`, `components/cart/*`, `FlightContext` | Drawer, add-to-bag animation, delivery meter |
| Wishlist | `context/WishlistContext`, `components/wishlist/*` | Local only |
| Checkout | `pages/Checkout` | Zimbabwe address form, delivery choice, placeholder payment methods |
| Account | `pages/Account/*` | Profile, addresses, saved items, settings |
| Orders | `pages/Orders/*` | History, detail, tracking, timeline |
| Accessibility and motion | `utils/motion`, `utils/scroll` | Respects reduced motion, moves focus to the first form error |

## What is simulated (replace in later steps)

| Simulated piece | File(s) | Replaced in |
|---|---|---|
| Sign-in accepts any password; user kept in `localStorage` | `services/auth.ts`, `context/AuthContext.tsx` | Step 2 |
| Addresses kept in `localStorage` | `AuthContext`, `pages/Account/Addresses.tsx` | Step 2 (profile) / Step 7 (shipping) |
| ~~Product catalogue is mock data (`data/products.ts`)~~ Replaced by the catalogue API | `services/catalogue.ts` | Step 3 ✓ |
| One stock number per product; sold-out sizes are a list | `types/index.ts` (`stock`, `soldOutSizes`) | Steps 3 and 4 (stock per variant) |
| Bag and wishlist kept only in `localStorage` | `CartContext`, `WishlistContext` | Step 6 |
| Orders saved locally; sample orders mixed in | `services/orders.ts`, `data/orders.ts` | Step 7 |
| Payment always returns `simulated` | `services/payments.ts` | Step 7 |
| Delivery zones and fees hard-coded | `data/checkout.ts` | Step 7 |
| Info pages and homepage text hard-coded | `data/info.ts`, `pages/Home/*` | Step 12 |

The mock pieces were deliberately kept behind `services/*`. In each later step the service is switched to the API and the pages mostly stay the same.

## Not present yet

Sellers, a seller dashboard, POS, admin dashboard, multi-vendor orders, supplier pricing and markup, stock records and history, image processing, the $2 Edit, reviews, notifications, support tickets, content management, analytics and an audit log.

## Known gaps to handle along the way

- `Product.stock` is one number per product, which cannot give stock per colour and size (Part 5F). Step 3 will add `variants[]` to the API's product type and keep the fields the existing components read.
- Checkout trusts prices calculated in the browser. From Step 7 the backend will recalculate every price.
- Order IDs are random numbers made in the browser. From Step 7 the server will create them.
