# VEYRA 2.0 build plan

This plan splits the VEYRA 2.0 specification (Parts 1–36) into 16 steps. Each step:

- ends with something that runs and has been tested;
- is committed and pushed to GitHub before the next step starts;
- is ticked off here, with notes on anything left pending.

Steps are ordered by dependency. Inventory and pricing come before the cart and checkout because Part 36 says the cart and checkout must use them. The POS comes right after checkout, so both sales channels share the same stock rules from the start.

Legend: ☐ not started · ◐ in progress · ☑ done · ⏸ waiting on external credentials

---

## Stage A: Foundation

### Step 1: Audit and restructure ☑
*Parts 1, 2 (structure), 22 (env files)*
- Audit the current storefront: pages, components, mock data, and localStorage state.
- Move the React app into `frontend/` without changing how it looks or works.
- Create `backend/` (Django 5 + DRF) with `config/` split into base, dev and prod settings, plus `.env.example`.
- Create the local PostgreSQL database `veyra` and wire up CORS and the `/api/v1/` prefix.
- Add a health endpoint and OpenAPI docs at `/api/v1/docs/`.
- **Test:** the frontend still builds, behaves as it does today and calls the backend health endpoint. Django checks and migrations pass.

### Step 2: Accounts, roles and authentication ☑
*Parts 3, 12 (role model), 15 (auth)*
- Custom `User` model (email login) with roles: Customer, Seller, and the staff roles. Granular permissions.
- Register, log in and log out using HttpOnly JWT cookies with refresh and CSRF protection. Password reset, email verification (console email in dev) and rate limiting.
- Google OAuth via `django-allauth` ⏸ (needs Google client ID and secret).
- Public sign-up can only create customers or pending sellers.
- Connect the existing Login, Register and Account pages to the API.
- **Test:** API tests for registration, login, refresh, roles and blocked privilege escalation, plus a browser test of the real pages.

### Step 3: Categories, products, variants and size charts ☑
*Parts 2 (products, categories), 5 (sections A, D, E), 16*
- Category tree and attributes managed by admins. Products with colours, sizes, variants and per-colour images.
- Optional measurements in cm or inches, per size. Size charts (VEYRA defaults and custom).
- Product status workflow: draft → pending → approved/rejected → published → archived.
- Seed command that turns today's 30+ mock products into clearly labelled seed data.
- Connect the shop, search, filters, product detail, colour switching and size chart to the API, then remove mock data from live flows.
- **Test:** API tests for filtering, search and visibility (unapproved products hidden). Browser test of the storefront.

### Step 4: Unified inventory ☑
*Parts 2 (inventory), 27, 33*
- Inventory location, per-variant records (on hand, reserved, damaged, available) and an append-only movement ledger.
- Initial stock, restock, adjustment with a reason, damaged stock, and returns classified before they go back on sale.
- Row locking so stock can never go negative.
- **Test:** concurrency test showing two buyers cannot both take the last unit (Scenario C groundwork), and ledger tests.

### Step 5: Central pricing and markup ☑
*Parts 28, 31.3*
- Seller supplier price, admin markup (percentage or fixed), retail price, price history, change requests and approval that is tracked separately from product approval.
- All prices calculated on the backend with Decimal and a fixed rounding rule.
- **Test:** Scenario D ($10 supplier price + 30% markup = $13 everywhere). The seller cannot change the retail price.

## Stage B: Commerce

### Step 6: Cart and wishlist ☑
*Parts 2 (cart, wishlist), 8*
- Server-side cart (one cart can hold several sellers) and wishlist, with the guest cart merged in at login.
- Connect the existing bag drawer, add-to-bag animation and wishlist pages without changing their look.
- **Test:** API and browser tests. Stale prices and stock are corrected on the server.

### Step 7: Checkout, orders, shipping and payments ☑
*Parts 8–10, 29, 30.5*
- One parent order with a suborder per seller. Immutable price snapshots on every line. Stock reserved and released atomically.
- Delivery zones, methods and fees, worked out per seller suborder.
- Payment provider layer: a "manual / bank transfer" provider that works today, a Paynow Zimbabwe adapter ⏸ (needs merchant integration ID and key), and idempotent webhooks. An order is only paid after the payment is verified.
- Double-entry financial ledger.
- **Test:** Scenarios B, E (payment side) and F. Webhook replay is ignored.

### Step 8: Seller POS ☑
*Parts 26, 33 (POS)*
- POS screen (product grid on one side, current sale on the other) using the shared inventory and approved prices.
- Idempotent checkout, receipts (print and PDF), transaction history, and authorised reversals.
- Store staff roles: owner, manager, cashier, inventory assistant.
- POS takings are recorded separately from VEYRA's online money.
- **Test:** Scenarios A, C (POS against online), G and H.

### Step 9: Fulfilment, settlements and payouts ☑
*Parts 9 (payouts), 29.3–29.5, 30*
- Seller order flow: accept, confirm stock, prepare, dispatch with tracking, delivered.
- Settlement records and release rules that admins can configure. A payout is only marked paid when the amount, method and reference are recorded.
- Seller payout details, with sensitive fields masked.
- Customer order timeline with each seller's shipment shown separately.
- **Test:** Scenarios E (settlement), F (fulfilment) and I.

## Stage C: Marketplace features

### Step 10: Seller onboarding and image pipeline ☑
*Parts 3 (seller sign-up), 2 (sellers), 6*
- Seller application with documents, then admin approval, rejection or suspension.
- Image upload checks (type, size, resolution, blur and duplicate checks with Pillow). The original upload is always kept.
- Image provider layer: a local Pillow provider (crop to 3:4, resize, optimise) and a Photoroom adapter ⏸ (needs API key).
- Background processing through a simple task queue. Image moderation statuses.
- **Test:** upload → process → moderate. Originals are kept after reprocessing.

### Step 11: The $2 Edit, promotions and reviews ☑
*Parts 7, 2 (promotions, reviews)*
- Deal submissions showing the seller's expected earnings. Admin approval and scheduling. The $2 price is enforced at checkout. Deals expire automatically and are removed when sold out. Funding model: VEYRA, the seller, or shared.
- Coupons, campaigns and flash sales. Verified-purchase reviews with moderation.
- `/the-2-edit` landing page and homepage section.
- **Test:** the $2 Deals journey from Part 21.

### Step 12: Notifications, support and content ☑
*Parts 14, 2 (support, content), 11 (content management)*
- In-app and email notifications with user preferences.
- Support tickets, disputes and refund requests.
- Admin-managed homepage hero, banners, FAQs and legal pages, wired into the existing storefront.
- **Test:** notifications fire at each order and approval step. Content edits appear on the site.

## Stage D: Dashboards

### Step 13: Seller dashboard ☑
*Parts 5, 32*
- Seller pages: overview, products (the multi-section listing form, with drag-and-drop image upload and reordering), variants and stock, inventory and stock movements, orders and fulfilment, POS and its transactions, analytics, earnings and settlements, staff, store settings, reviews, promotions and support.
- Online and POS figures are always shown separately.
- **Test:** the seller journey from Part 21, at all responsive widths.

### Step 14: Super Admin dashboard ☐
*Parts 4, 11, 12, 31*
- Custom React admin with all 17 sidebar sections: seller and product moderation, image moderation, the pricing queue, orders, the settlements desk, customers, the $2 Edit, categories, inventory overview, POS overview, fulfilment monitoring, support, content, staff and roles, settings, and audit logs.
- Every sensitive action is written to the audit log.
- **Test:** the administrator journey from Part 21. Each staff role can only do what it is allowed to.

### Step 15: Analytics and reports ☐
*Parts 4 (analytics), 13, 34*
- Recharts dashboards for revenue, sales, customers, sellers, products, orders, and POS against online sales.
- Date ranges, comparison with the previous period, and empty states. All figures come from real records.
- Exports to CSV, Excel and PDF.
- **Test:** chart totals match the database totals, and exports open correctly.

## Stage E: Release

### Step 16: QA, security and handover ☐
*Parts 15, 19 (responsive), 21, 22, 25*
- Run every scenario in Parts 21 and 35 end to end.
- Responsive pass at 320, 375, 768, 1024 and 1440px. Security review.
- Production settings, cloud storage for images, deployment guide, super admin setup and README.
- **Test:** the acceptance checklist in Part 25.

---

## External credentials (can be added later; nothing is blocked)

| Service | Needed for | Until then |
|---|---|---|
| Google OAuth client | Google sign-in | Email and password sign-in works; the Google button explains it isn't configured |
| Paynow Zimbabwe merchant keys and current developer documentation | Online card and mobile money | Bank transfer, confirmed by finance staff. The Paynow slot is registered but switched off: it is not built until it can be tested in Paynow's test mode |
| VEYRA's bank account details (`BANK_TRANSFER_*`) | Showing bank details at checkout | Customers are told the details will be emailed to them |
| Photoroom API key and current API documentation | Background removal and replacement | Local Pillow processing: crop or pad to 3:4, resize and optimise. The Photoroom slot is registered but switched off: it is not built until it can be tested with a key |
| SMTP / email service | Real emails | Emails are printed to the console in development |
| Cloud storage (e.g. S3 or Cloudinary) | Production images | Local media folder in development |

## Progress log

| Step | Status | Commit | Notes |
|---|---|---|---|
| 1 | ☑ | see git log | Storefront moved to `frontend/`; Django 6.1 + DRF backend with custom user model, split settings, JSON error format, health check, Swagger docs; local PostgreSQL 18 database `veyra`; API client with Vite proxy. 10 backend tests pass; storefront unchanged and checked in the browser with the API both running and stopped. |
| 2 | ☑ | see git log | Custom user with account type and staff roles mapped to capabilities (`roles.py`) and `HasCapability` permission class; session sign-in in an HttpOnly cookie with CSRF on login/register; register, login and logout, "keep me signed in", password change and reset, email verification, rate limits, Argon2 hashing; Google sign-in via a verified ID token (built and tested with mocks, hidden until `GOOGLE_OAUTH_CLIENT_ID` is set ⏸); addresses API with one default per user. Frontend login, register, forgot/reset password, verify email, profile, settings and addresses use the API. 55 backend tests; browser-tested at 320–1440px. Seller sign-up moves to Step 10 with seller onboarding. Audit logging of these events comes with the audit app in Step 14 (security events are logged to the `veyra.security` logger for now). |
| 6 | ☑ | see git log | `cart` and `wishlist` apps. Server-side bag (one line per variant, any number of sellers, at most 20 a line) and wishlist for customers and guests; a guest's are tied to the browser session and merged into the account's at sign-in. Every read re-checks the bag against shared inventory and approved prices: removes pieces no longer on sale or sold out, lowers quantities, points out price changes, each explained once. Prices sent by the browser are ignored. CSRF enforced for guests too. API: `/api/v1/cart/`, `cart/items/`, `cart/items/{id}/`, `/api/v1/wishlist/`, `wishlist/{id}/`, `wishlist/{id}/move-to-bag/`. `clear_old_guest_bags` command. Storefront bag and wishlist contexts now use the API with optimistic updates queued in order (look and animation unchanged); old browser bags and wishlists are moved to the server once. 149 backend tests; browser-tested adding, the one-time import, a sold-out correction, quantity, remove and undo, and the wishlist. Checkout still places orders in the browser until Step 7. |
| 7 | ☑ | see git log | `orders`, `shipping`, `payments` and `ledger` apps. Checkout runs in one transaction on the server: the bag is re-checked, every line priced from the approved price, stock held (reserved) per line with row locks, delivery priced per seller, and the order refused (nothing kept) if the bag, a price or the total the shopper saw changed. One parent order (VY-xxxxxx) with a suborder per seller (-A, -B…); every line keeps a snapshot of supplier price, retail price, markup, seller payable and product details, which a database trigger stops anyone changing. Delivery zones, methods and fees (with per-zone, per-seller and per-seller-in-zone rates and a free-delivery threshold) are staff-editable and seeded to match the old storefront. Payments go through a provider registry: bank transfer works today (finance confirms the exact amount, date and bank reference); Paynow is registered but switched off, pending merchant keys and documentation ⏸. Webhooks are authenticated by the provider, recorded once per event (replays ignored) and never trusted alone: the provider is asked to confirm before an order is paid. Only a verified payment makes held stock leave for good, releases suborders to sellers and posts the double-entry ledger (cash; seller payable per seller and suborder; markup revenue; delivery fees). Ledger entries are append-only and a deferred trigger refuses an unbalanced transaction at commit. Unpaid orders can be cancelled by the customer and expire after the payment window (`expire_unpaid_orders`), releasing stock; a late payment re-takes the stock if it is still there, otherwise the order needs attention and the money is recorded as owed back. APIs for customers (orders, tracking by number and email, rate-limited), staff (orders with accept/dispatch/deliver per shipment, payments, ledger, delivery settings) and sellers (their own suborders, read-only until Step 9). Storefront checkout, confirmation, order history and detail, tracking and the account overview use the API; sample orders and the simulated gateway are gone. 181 backend tests, including Scenarios B, E (payment side) and F; browser-tested placing, tracking and cancelling an order. `seed_catalogue --remove` now refuses once orders include seed products. |
| 8 | ☑ | see git log | `stores` and `pos` apps. A seller's till at `/seller/pos`, in its own plain frame: product grid with search, category chips and a size/colour picker showing live stock; the current sale with quantity steppers, payment method (cash, mobile money, card, bank transfer), cash received with suggested notes and the change to give, an optional reference and customer name. The server prices every line from the approved retail price and refuses a sale if a price or the stock changed (409); stock leaves the shared inventory record, so the online shop and the till can never sell the same piece. Checkout is idempotent: the till sends one key per version of the sale, a retry returns the same receipt and the same key with different lines is refused. Receipts on screen, printed (print CSS shows only the receipt) and as a PDF made on the server. Sales history with search, dates, payment method and status; cashiers see only their own. Completed sales can't be edited or deleted (sale lines are locked by a database trigger); managers and owners can reverse a sale with a reason, choosing whether the pieces go back on sale, are kept as damaged or weren't returned. Takings by period, payment method and cashier, best sellers and low stock, for counting the till. POS money is recorded only as the store's own takings: it never enters VEYRA's ledger, payouts or online balance, and recording a cash or mobile money payment is not treated as verifying it. Store staff: owner (the seller), manager, cashier and inventory assistant, each with its own capabilities; owners and managers invite staff by email (a set-password link, no password chosen for them), change roles below their own and switch access off. Staff belong to exactly one store and can only reach that store's sales and stock. Stock page to receive deliveries. Sellers and store staff land on the till after signing in; the account menu links to it. Not included: offline selling (no reliable sync yet), discounts at the till, and till shifts/cash-up sessions (the takings page covers reconciliation for now). The dev settings also accept `*.localhost` host names so two people can be signed in side by side while testing. 197 backend tests, including Scenarios A, C (till against online, with a real race), G and H; browser-tested selling, receipt print/PDF, reversal, takings, receiving stock, inviting a cashier and the cashier's restricted view. |
| 9 | ☑ | see git log | `settlements` app, and fulfilment in `orders`. A paid shipment goes to the seller to confirm stock, accept, prepare (or mark ready for collection), dispatch with a tracking reference and mark delivered with the name of whoever received it; a failed delivery can be re-sent, and a parcel can come back. Dispatch-by is two working days after payment. Sellers and VEYRA can report a problem with a shipment; so can the customer, from the order page or by order number and email on the tracking page. Open problems hold the seller's payment until operations resolve them. Every seller shipment has a settlement: its status follows the order (awaiting stock, acceptance, dispatch or delivery, ready, then approved/pending, in payout, paid), with the release point set by admins (after stock is confirmed, accepted (default), dispatched or delivered), plus hold, dispute, reject and release. Before anything is approved or paid the server re-checks: payment verified, seller active, stock and acceptance, release point reached, no open problem, not refunded and verified payout details. Payouts (PO-YYMM-xxxxx) are requested by the seller or created by finance, approved, then marked paid only with the exact amount, method, reference and date; failed or rejected payouts free their settlements again. Payout details (bank or mobile money) are encrypted, shown only as the last four digits, verified by someone other than whoever entered them, and revealing a full number is audit-logged. Refunds are for a whole shipment: say what came back and in what condition (sellable pieces go back on sale), the ledger reverses the seller's share, markup and delivery, and the money is recorded as owed until finance records the transfer. A refund after the seller was paid creates a recovery taken from the next payout; paid payouts, settlements and refunds can never be edited or deleted (database trigger). Late payments for orders whose stock had gone can be refunded the same way. Seller screens in the store area: Orders (tabs with counts, search, the next step for each order) and Payouts (balances, release rule, settlements, payouts, payout details). Emails: new order to the seller, shipment updates and refunds to the customer, problems to operations (`OPERATIONS_EMAIL`). Not included yet: the admin settlements desk (Step 14; finance uses the API and a read-only Django admin), part refunds, payment-provider fees (none until Paynow), and seller approval checks beyond 'active' (Step 10). 211 backend tests, including Scenarios E, F and I; browser-tested a guest order through stock check, acceptance, dispatch, payout details, payout, a customer problem report and a refund after payout. |
| 10 | ☑ | see git log | `sellers`, `imaging` and a database task queue in `core`. Seller applications at `/sell` for any signed-in customer (Google included): store, contact, business type and details, location and documents (ID always; business registration for registered businesses), saved as a draft and sent once complete and the email is verified. Staff with seller rights approve (the account becomes a seller and the store opens), reject with a reason (the applicant fixes and resends) or suspend with a reason (products leave the shop, cart and search; till, orders and photos close for the owner and their staff; settlements can't be approved or paid) and reinstate. Every decision is recorded and emailed. Documents are sniffed by content, kept outside public media and opened only by the applicant or seller staff, with each staff opening logged. Existing sellers were given approved profiles by migration, and store names now come from the profile. Photos: per-colour upload for sellers (owner and manager) and staff; Pillow checks for type, size, resolution, shape, focus, lighting, JPEG compression and near-duplicates (perceptual hash); unusable photos are kept as rejected with the reason. Background processing with retries; failures go to a person. Local provider: category rules (clothing fills the frame, other groups are contained with padding in the photo's own edge colour, with a fallback to padding when a crop would cut the piece), 3:4 WebP at four widths with metadata stripped, no colour changes and nothing generated. Originals are never changed; reprocessing writes a new version and the shop keeps the approved one until the new one is approved. Review queue, rejection reasons, original viewing (logged) and usage per provider and month, through the API; the image moderation screen is part of Step 14. Photoroom is registered but switched off until it can be built and tested with a key ⏸. Seller screens: Photos (products with what's missing, per-colour upload by drag and drop, status, flags and reasons, reorder, remove) and a status screen for applicants and suspended stores. Uploaded photos show everywhere the storefront shows images. Watermarks and unsuitable content can't be detected reliably with Pillow, so every seller photo is reviewed by a person. 233 backend tests, including upload → process → review, originals kept after reprocessing, and the seller application journey; browser-tested an application from form to approval and suspension, and a seller photo from upload to the product page. |
| 11 | ☑ | see git log | Three apps: `dollar_deals`, `promotions` and `reviews`. **$2 Edit:** the store owner offers a piece at exactly $2 from `/seller/deals`, seeing the usual price, the discount, who pays it and what they earn per unit before agreeing; VEYRA approves (or rejects or removes with a reason; nobody approves their own store's deal) or adds one of its own. Settings: who funds the discount (VEYRA by default, the seller, or shared by percentage), per-order limit (2), longest run (30 days). Each deal has a set number of units and an end date; units are claimed in the same transaction as the order and given back if it is cancelled or expires, the deal leaves the shop when sold out, and the `promotions.expire` task ends deals and campaigns on time. The bag and checkout enforce the $2 price, units left and the per-order limit on the server. **Promotions:** campaigns and flash sales (sale price per piece, scheduled, can't overlap for one piece), and coupons (percent or fixed, minimum spend, maximum discount, dates, total and per-customer limits, first order only). Coupons and flash sales are VEYRA-funded; coupons never apply to $2 Edit or flash pieces. Each order line records its regular price, offer, and who funded the discount; the ledger posts the discounts so promotional cost is never absorbed silently. **Reviews:** only customers whose piece was delivered and not refunded can review it, once; every review is moderated (publish, reject with a reason, hide) before it appears, with product and seller ratings from published reviews only. Storefront: `/the-2-edit` (ribbon, category chips, search, stock indicators), a homepage band, a nav item, offer badges on cards and the product page, a promo code at checkout, savings and code on order screens, and reviews on the product page. Admin screens for deals, campaigns, coupons and review moderation come in Step 14 (API at `/api/v1/manage/…` now). The till sells at regular prices. 255 backend tests, including the Part 21 $2 Deals journey; browser-tested: Rudo offered a jacket at $2, it was approved and appeared in the $2 Edit, the homepage and the nav; a guest bought two (a third was refused) with a code on another piece; payment was confirmed and Rudo saw the order and the deal's sales. |
| 12 | ☑ | see git log | Three apps: `notifications`, `support` and `content`. **Notifications:** one `notify()` records an in-app notification and queues its email (task queue, four attempts) inside the caller's transaction, so a change that rolls back tells nobody. Wired into every order step (placed with payment instructions, paid, cancelled, expired, payment failed, dispatched, ready, delivered, delivery failed, refund), seller decisions (application, approval, rejection, suspension, product, price, photo and $2 deal decisions), new orders, low stock (at most every six hours per item), new reviews, payout requests and payments, and staff alerts by role (applications, products, prices and photos to review, photo failures, payout requests, tickets, disputes, failed payments, low VEYRA stock). Errors from Django and VEYRA's loggers become grouped system alerts; repeated failed sign-ins, suspended accounts signing in and payout numbers being revealed become security alerts. Email preferences per category (required ones can't be switched off); token links are emailed but never stored. Branded HTML and text emails. **Support:** tickets for customers (signed in or guests with a hashed private link) and sellers, kinds by audience, refund requests only for paid orders, disputes raised through the shipment-problem flow so the seller's settlement is held, and resolving the ticket resolves the problem (and the other way round). Staff queue with search, filters and counts, replies, internal notes, assignment, priority, resolve and close. **Content:** announcements, hero and banners with schedules, category tiles, FAQs, information and legal pages with version history, contact details, image uploads (checked by content, WebP at four widths, metadata stripped), newsletter with double opt-in; edited in the Django admin or the content API (`content.manage`), seeded from the storefront's existing copy. Storefront: header and seller bells, notifications page, email settings, support list, new message and conversation pages (account, seller area, guest link), order-page help links, contact form, info pages, announcement bar, hero, editorial banner, promotion strips, category tiles and newsletter all read the API, falling back to the shipped content. 284 backend tests, including notifications at each order and approval step and content edits reaching the site API; browser-tested an admin edit to the hero and a new promotion strip appearing on the homepage, a customer conversation with a staff reply (internal note hidden), a guest contact with the private link, the bells and email settings, and order notifications for the customer and the seller. |
| 13 | ☑ | see git log | **Seller dashboard** in the store area, with a grouped sidebar (a drawer on phones) that shows each role only what it may use. **Overview**: online orders (awaiting action, paid, units, earnings at supplier prices), in-store POS sales (sales, units, turnover collected by the seller) and money from VEYRA (available, pending, in a payout, paid, and refunds taken back after a payout) in separate groups, never added together; products by status, stock (on hand, held, damaged, low, sold out), average rating, latest orders and low-stock pieces. Managers see stock and orders but not money; cashiers see none of it. **My products**: the store's listings with supplier price asked or approved, VEYRA's customer price, price and review status, stock, and units sold online and in store, with no way to set the retail price. **Listing form** (Part 5, Sections A–G): name, category and subcategory, who it's for, brand (the store's own if empty), type, material, description and tags; supplier price (sent to Pricing) and a private cost price; photos per colour with drag-and-drop upload, drag-to-reorder, main photo, remove, processing status and rejected photos with the reason; colours with swatches; size presets per kind of product plus custom sizes; optional measurements per size in cm or inches (stored in cm); VEYRA's chart, an existing chart or a custom chart filled from the measurements; stock per colour and size; weight, package size, dispatch days and fulfilment notes. A new listing is a draft whose stock and price are committed to Inventory and Pricing on first submission; it goes on sale by itself once both the product and its price are approved. Editing a live product sends it back for review when the name, brand, category, department, type or colours change, or a low-risk change staff chose (`ListingRules` in the admin). Sizes with stock history can't be deleted; stock after submission moves only through Inventory. Archive, put back on sale and move to drafts. **Inventory**: add stock, adjust with a reason, record damaged stock and view each record's history. **Sales analytics**: online earnings and till turnover per day as two separate charts (hover, table view), and best sellers with cost from the cost price. **Earnings**: collected by VEYRA vs collected by the seller, awaiting settlement, paid, and refunds. **Customer reviews**, **Promotions** (VEYRA sales including the store's pieces) and **Store settings** (description, phone, city and address; name and business details through support, new owner-only `store.settings` capability). 292 backend tests, including the Part 21 seller journey end to end (register, apply, approved, create listing, upload photos, sizes and measurements, submit, photos, product and price approved, order, fulfil, earnings) and that sellers never see another store's products. Browser-tested creating, saving, photographing and submitting a listing, the overview, products, analytics, earnings and inventory history at phone, tablet and desktop widths. |
| 5 | ☑ | see git log | `pricing` app. A seller (or staff, for VEYRA's own stock) submits a supplier price only; staff choose a percentage or fixed markup (proposed from markup rules: category, then parent, then the default 30%), see the calculated retail price and margin, may override it with a reason, and approve or reject. Pricing approval is tracked apart from product review, and a product can only be published, and only appears in the shop, with an approved, unsuspended price. Approved prices can start on a future date (`apply_scheduled_prices`); a change request leaves the old price in force until approved; staff can suspend and reinstate sales. Decimal arithmetic rounded once to the cent, half up; floats refused. Price history is append-only (model and database trigger). `price_line()` gives the per-unit and line figures (supplier, retail, markup, seller payable) that order lines and POS sales will snapshot in Steps 7–8. `Product.price` is now written only by pricing (read-only in the admin and the staff catalogue API). Existing prices carried over by migration (seed products get sample supplier prices at 30% markup). Staff API at `/api/v1/manage/pricing/` (`pricing.manage`: Super Admin, Admin Staff, Finance) with unusual-margin filters; seller view and submission at `/api/v1/seller/products/{id}/pricing/` with no markup or margin data. 134 backend tests including Scenario D; browser-tested a price change and a suspension. Fees and commission are added in Step 9. |
| 4 | ☑ | see git log | `inventory` app: one stock record per variant and location (on hand, reserved, available, damaged, awaiting inspection, incoming, reorder threshold) shared by every channel. One default location per owner, more optional. Every change goes through `apps/inventory/services.py`, which locks the record (`SELECT … FOR UPDATE`) and writes a ledger line: initial stock, restock, adjustment with a required reason (damaged stock moves aside rather than vanishing), online reservation with expiry, completion and release, POS sale, and returns classified as sellable, damaged, unsuitable or awaiting inspection (only sellable ones go back on sale). The ledger is append-only, enforced by a database trigger as well as the model; a check constraint stops reserved exceeding on hand. Existing stock was carried into the ledger by migration, and `ProductVariant.stock` removed; the shop now shows available stock. Staff API at `/api/v1/manage/inventory/` (`inventory.view` to look, new `inventory.manage` to change; staff cannot change a seller's stock). `release_expired_reservations` command. 115 backend tests, including thread races where an online buyer and the till both go for the last unit and only one succeeds. Seller endpoints come with seller accounts in Step 10. |
| 3 | ☑ | see git log | `catalogue` app: category tree with attributes and default size charts, brands, products with colours, per-colour images, colour-and-size variants with their own stock, optional garment measurements (stored in cm, shown in cm or in), standard and custom size charts. Review workflow draft → pending → approved/rejected → published → archived, enforced in one service and used by the staff API and the Django admin. Public API: listing with server-side search (prefix, stemming, accent folding, weighted ranking), filters, facets, sorting and paging; product detail; recommendations; home rows; collections; categories. Staff API for categories, size charts and the review queue. `seed_catalogue` loads the 81 sample products as `is_seed` data and `--remove` deletes them. Storefront: shop, collections, search page and overlay, filters, product page (sizes follow the chosen colour), size guide, home, bag, wishlist, recently viewed and order history read the API; `data/products.ts` deleted. 93 backend tests; browser-tested at 320–1440px, including the API being down. Product create/edit forms for sellers come in Step 10, uploaded photography in Step 5, the staff dashboard in Step 14. |
