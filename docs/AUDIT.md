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
| ~~Sign-in accepts any password; user kept in `localStorage`~~ Real accounts with server sessions | `apps/accounts`, `context/AuthContext.tsx` | Step 2 ✓ |
| ~~Addresses kept in `localStorage`~~ Saved to the account on the server | `apps/accounts`, `pages/Account/Addresses.tsx` | Steps 2 and 7 ✓ |
| ~~Product catalogue is mock data (`data/products.ts`)~~ Replaced by the catalogue API | `services/catalogue.ts` | Step 3 ✓ |
| ~~One stock number per product~~ Stock per variant from the shared inventory ledger | `apps/inventory` | Steps 3 and 4 ✓ |
| ~~Bag and wishlist kept only in `localStorage`~~ Kept on the server | `apps/cart`, `apps/wishlist` | Step 6 ✓ |
| ~~Orders saved locally; sample orders mixed in~~ Orders on the server | `apps/orders` | Step 7 ✓ |
| ~~Payment always returns `simulated`~~ Bank transfer verified by finance; Paynow pending keys | `apps/payments` | Step 7 ✓ |
| ~~Delivery zones and fees hard-coded~~ Staff-editable zones, methods and rates | `apps/shipping` | Step 7 ✓ |
| ~~Info pages and homepage text hard-coded~~ Edited in the admin; the shipped copy is the fallback | `apps/content`, `services/content.ts` | Step 12 ✓ |

The mock pieces were deliberately kept behind `services/*`. In each later step the service is switched to the API and the pages mostly stay the same.

## Not present yet

~~Sellers' dashboard~~ (Step 13 ✓), ~~admin dashboard and an audit log~~ (Step 14 ✓), ~~analytics~~ (Step 15 ✓), ~~production settings, deployment guide and acceptance record~~ (Step 16 ✓: `docs/DEPLOYMENT.md`, `docs/ACCEPTANCE.md`).

## Known gaps to handle along the way

- ~~`Product.stock` is one number per product.~~ Fixed: variants in Step 3, shared inventory records and ledger in Step 4.
- ~~Checkout trusts prices calculated in the browser.~~ Fixed in Step 7: the server prices every order.
- ~~Order IDs are random numbers made in the browser.~~ Fixed in Step 7: the server creates them.
- ~~No point of sale.~~ Added in Step 8: a seller till on the shared stock, with store staff roles.
- ~~No seller fulfilment or payouts.~~ Added in Step 9: seller order flow, settlements, payouts with recorded payment details, and full-shipment refunds.
- ~~Anyone could be made a seller by hand; no image processing.~~ Added in Step 10: seller applications with approval and suspension, and the product photo pipeline.
- ~~No notifications, support or editable content.~~ Added in Step 12: in-app and email notifications with preferences, support tickets with disputes and refund requests, and admin-managed site content.
