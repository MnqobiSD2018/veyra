# VEYRA

A fashion storefront built with React, TypeScript, Vite, Tailwind CSS, React Router and Framer Motion.

```
npm install
npm run dev      # development server
npm run build    # type-check and production build into dist/
```

## What is simulated

| Feature | Today | Replace in |
| --- | --- | --- |
| Catalogue | 81 sample products | `src/data/`, read through `src/services/catalogue.ts` |
| Payments | No provider; nothing is charged | `src/services/payments.ts` |
| Accounts | Any details work, nothing is verified, passwords are discarded | `src/services/auth.ts` |
| Orders | Saved in the browser, plus three samples | `src/services/orders.ts` |
| Newsletter and contact forms | Nothing is sent | `NewsletterForm.tsx`, `InfoPage.tsx` |

Bag, wishlist, account and orders persist in `localStorage` under keys starting `veyra.`.

## Before launch

- Photographs load directly from Unsplash. Replace them with your own product photography.
- Brands, prices, stock and policy pages are sample content. Have the policies reviewed.
- Serve `index.html` for unknown paths, because routing happens in the browser.
