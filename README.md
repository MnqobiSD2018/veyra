# VEYRA

A multi-vendor fashion marketplace, built in 16 stages. The plan and progress are in [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md), and what the original storefront did is recorded in [docs/AUDIT.md](docs/AUDIT.md).

- **Deploying:** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers the servers, every external credential, the first Super Admin, backups and a launch checklist. VEYRA has not been deployed yet; it has only been run on a development machine.
- **What was accepted, and how:** [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) checks the final acceptance criteria, the journeys and scenarios, and the security review against tests.
- **API reference:** Swagger at `/api/v1/docs/` and the OpenAPI schema at `/api/v1/schema/` (staff-only in production).

| Folder | What it is |
| --- | --- |
| `frontend/` | Storefront: React 19, TypeScript, Vite, Tailwind CSS, React Router, Framer Motion |
| `backend/` | API: Python 3.12+, Django 6, Django REST Framework, PostgreSQL |

## Run it locally (Windows PowerShell)

### 1. Database (once)

Install PostgreSQL 16 or newer. Then, in `backend/`:

```powershell
Copy-Item .env.example .env
```

Edit `backend/.env`: set `DJANGO_SECRET_KEY` to a long random string and choose a password for `DATABASE_URL`. Then create the database, entering the `postgres` superuser's password when asked:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' -U postgres -h 127.0.0.1 -v db_password=THE_PASSWORD_FROM_ENV -f scripts/create_local_db.sql
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_catalogue
.venv\Scripts\python manage.py runserver 127.0.0.1:8000
```

If Windows reports "The filename or extension is too long" when Python loads a library, the project folder is too deeply nested. Create the virtual environment in a shorter folder instead, for example `python -m venv $HOME\.virtualenvs\veyra`, and use that folder's `Scripts\python` in place of `.venv\Scripts\python`.

Create the first Super Admin (staff roles are never available through public sign-up):

```powershell
.venv\Scripts\python manage.py createsuperuser
```

- Health check: http://127.0.0.1:8000/api/v1/health/
- API docs (Swagger): http://127.0.0.1:8000/api/v1/docs/
- Tests: `.venv\Scripts\python manage.py test --settings=config.settings.test`

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

The dev server forwards `/api` to Django on port 8000, so the two run as one site in the browser. In development the browser console reports whether the API is reachable.

## Configuration

- Backend settings come from `backend/.env`. Every option is listed in `backend/.env.example`. Settings files live in `backend/config/settings/`: `base`, `dev`, `test` and `prod`.
- Frontend options are listed in `frontend/.env.example`. Anything starting with `VITE_` is public, so never put secrets there.
- Real `.env` files are git-ignored. Never commit them.

## Accounts and sign-in

- Sign-in uses Django's server-side sessions in an HttpOnly cookie, with CSRF protection on every change, including login. Nothing about the session is kept in browser storage.
- Public sign-up creates **customer** accounts only. Staff roles (Super Admin, Admin Staff, Product Moderator, Finance Administrator, Order Manager, Customer Support Agent, Marketing Manager) are granted by a Super Admin in the admin dashboard (**Staff management**), by invitation. What each role may do is defined in `backend/apps/accounts/roles.py`.
- Passwords are hashed with Argon2. Login, sign-up and email endpoints are rate-limited per visitor.
- Email verification and password-reset links are signed, expire after 3 hours and work once. In development the emails are printed in the backend's console.
- **Google sign-in** is built but hidden until configured. Create an OAuth client ID of type *Web application* in Google Cloud Console, add your site under *Authorised JavaScript origins* (for example `http://localhost:5183`), and set `GOOGLE_OAUTH_CLIENT_ID` in `backend/.env`. No client secret is needed.

## Catalogue

- Categories (a tree, each with its own attributes and default size chart), brands, products, colours with their photographs, and size variants live in PostgreSQL. Stock is counted per colour and size.
- A product moves through **draft → pending review → approved or rejected → published → archived**. Only published products in active categories reach the shop, search, collections and recommendations. Reviewers (the `products.moderate` capability) can preview the rest.
- Size guides use VEYRA's standard charts, set per category, and a product can choose another chart. Products can also carry their own garment measurements per size, stored in centimetres and shown in centimetres or inches.
- Search, filters, sorting and paging run on the server. Search finds word beginnings, plurals and unaccented spellings ("cafe" finds "Café").
- **Seed data:** `manage.py seed_catalogue` loads 81 sample products from fictional brands with Unsplash photography and invented stock levels, all marked `is_seed`. Running it again updates them in place. `manage.py seed_catalogue --remove` deletes them and keeps categories and size charts. The command refuses to run with `DEBUG` off unless given `--allow-production`.
- Staff edit products, categories and size charts in the admin dashboard at `/admin`. Staff API endpoints for categories, size charts and the review queue are under `/api/v1/manage/catalogue/`.

## Inventory

- One stock record per variant and location is shared by the online shop, the POS (Step 8) and every dashboard. **Available = on hand − reserved.** Damaged, unsellable and returns awaiting inspection are kept apart and never sold.
- Every change (initial stock, restock, adjustment with a reason, online reservation, POS sale, return, inspection) goes through `apps/inventory/services.py`. It locks the record, so two buyers can never both take the last unit, and writes a line to the stock ledger.
- The ledger cannot be edited or deleted: the model refuses, and so does a database trigger. Mistakes are fixed with a correcting movement. The only exception is `seed_catalogue --remove`, which deletes the sample products' history.
- Online orders hold stock for `STOCK_RESERVATION_MINUTES` (default 30). Run `manage.py release_expired_reservations` every few minutes (for example from Task Scheduler or cron) to put unpaid holds back on sale.
- Staff endpoints are under `/api/v1/manage/inventory/`: records with `restock/`, `adjust/` and `returns/` actions, plus `movements/`, `returns/` (with `inspect/`) and `locations/`. Looking needs `inventory.view`; changing needs `inventory.manage` (Super Admin and Admin Staff). The Django admin shows inventory read-only.

## Pricing

- VEYRA sets every customer-facing price. A seller submits only a **supplier price** (what they receive per unit). Staff with `pricing.manage` (Super Admin, Admin Staff, Finance) choose a percentage or fixed markup, see the calculated retail price and margin, may override it with a written reason, and approve or reject. Example: $10 + 30% = $13.
- Pricing approval is separate from product review. A product is published, and shown in the shop, only with an approved price; suspending sales hides it at once.
- A new supplier price leaves the current one in force until it is approved. Approved prices can start later; run `manage.py apply_scheduled_prices` every few minutes to put them in force.
- Money is `Decimal`, rounded once to the cent, half up. Every price that has been in force is kept in price history, which cannot be edited or deleted.
- Markup rules (a default, plus optional per-category rules) only propose a markup; each price is still approved by a person. Settings: `PRICING_DEFAULT_MARKUP_PERCENT`, `PRICING_LOW_MARGIN_PERCENT`, `PRICING_HIGH_MARGIN_PERCENT`.
- Staff endpoints: `/api/v1/manage/pricing/` (`requests/` with `approve/`, `reject/` and `preview/`; `products/` with `supplier-price/`, `suspend/`, `reinstate/`, `history/` and `?margin=low|high`; `markup-rules/`). Sellers: `/api/v1/seller/products/{id}/pricing/` shows their supplier price, status, payable per unit and the retail price for reference, and takes a new supplier price.

## Bag and wishlist

- The bag and the wishlist are kept on the server (`/api/v1/cart/` and `/api/v1/wishlist/`). Guests have them too, tied to their browser session; signing in merges the guest's into the account's (quantities add up within stock). One bag can hold pieces from any number of sellers.
- The server decides stock and prices. Each time the bag is read it is checked again: pieces no longer on sale or sold out are taken out, quantities above what is left are lowered, and changed prices are pointed out. The shopper sees each change once, as a message. A line holds at most 20.
- In the app, taps update the screen at once (the add-to-bag animation never waits); the request follows and the server's answer replaces the estimate. Bags and wishlists saved in the browser before this step are moved to the server once.
- Changes to a bag need the CSRF token, for guests as well as signed-in shoppers.
- `manage.py clear_old_guest_bags` (default: untouched for 30 days) removes abandoned guest bags and wishlists; customers' own are kept. Run it daily.

## Checkout, orders and payments

- Checkout happens on the server in one transaction (`POST /api/v1/checkout/`). The server re-checks the bag, prices every line from the approved price, holds the stock and works out delivery for each seller. If anything changed since the shopper last looked, including the total they were shown (`expected_total`), nothing is ordered and they are asked to check their bag. `GET /checkout/options/` and `POST /checkout/quote/` give the choices and totals.
- One order has a shipment (suborder) per seller, each with its own delivery fee, status and tracking. Every line keeps a permanent copy of the prices and product details at the time of purchase.
- Payment: **bank transfer** works today. The customer gets a payment reference; finance staff confirm the money once it has arrived (`/api/v1/manage/payments/{id}/confirm/`, exact amount, date and bank reference). Set `BANK_TRANSFER_BANK`, `BANK_TRANSFER_ACCOUNT_NAME`, `BANK_TRANSFER_ACCOUNT_NUMBER` and `BANK_TRANSFER_BRANCH` to show VEYRA's account; while they are empty customers are told the details will be emailed. `BANK_TRANSFER_HOURS` (default 48) is how long stock is held.
- **Paynow (cards, EcoCash, OneMoney) is not integrated.** It is registered as a provider but switched off until VEYRA has merchant keys and it has been built and tested in Paynow's test mode. Checkout only offers methods that work.
- Payment notifications arrive at `/api/v1/payments/webhooks/{provider}/`. Each is authenticated by its provider, recorded once (a repeat is ignored) and checked with the provider before an order counts as paid.
- An order is paid only when its payment is verified. Then the held stock leaves for good, the sellers' shipments open, and the ledger records the money: cash in, owed to each seller, VEYRA's markup and delivery fees. The ledger can't be edited; corrections are reversing entries. Staff: `/api/v1/manage/ledger/` and `ledger/balances/`.
- Unpaid orders can be cancelled by the customer, and expire when the payment time runs out: run `manage.py expire_unpaid_orders` every few minutes (with `release_expired_reservations`).
- Customers see their orders at `/api/v1/orders/`; anyone can track one with its number and email (`/orders/track/`, rate-limited). Staff manage orders at `/api/v1/manage/orders/` (accept, dispatch with tracking, deliver, per shipment) and delivery settings at `/api/v1/manage/delivery/`. Sellers see only their own shipments at `/api/v1/seller/orders/`.

## Seller till (POS)

- Sellers (and the staff they add) sell in their own shops at `/seller/pos`, from the same stock and at the same approved prices as the online shop. The server prices every sale and checks the stock; the till can't change a price.
- A sale is recorded once, even if the till retries after a dropped connection. Every sale has a receipt (`R-YYMMDD-XXXXX`) that can be printed or downloaded as a PDF.
- Completed sales can't be edited or deleted. A manager or the owner can reverse one, with a reason, and say what happened to the pieces (back on sale, damaged, not returned).
- Takings at the till are the store's own money. They are not added to VEYRA's ledger or the seller's online balance, and VEYRA does not verify cash, card or mobile money taken in a shop.
- Store staff roles: owner (the seller), manager, cashier and inventory assistant. Owners and managers add staff by email; each person sets their own password from the emailed link. A person can only belong to one store.
- APIs: `/api/v1/seller/pos/` (setup, products, transactions, summary) and `/api/v1/seller/store/` (staff, inventory).
- Not available yet: selling offline, discounts at the till and till shifts.
- To test as two people at once, open the site at `http://localhost:5183` in one tab and `http://pos.localhost:5183` in another: they keep separate sign-ins.

## Fulfilment, settlements and payouts

- Sellers and their managers handle online orders at `/seller/orders`: confirm the stock, accept, prepare, send with a tracking reference and mark delivered (with who received it). The customer is emailed at each step and sees each seller's shipment separately.
- Customers can report a problem with a shipment from their order or from the tracking page. Problems go to operations (`OPERATIONS_EMAIL`) and hold the seller's payment until resolved (`/api/v1/manage/issues/`).
- Each seller shipment has a settlement. Admins choose when a seller's share is released (`/api/v1/manage/settlement-policy/`: after stock is confirmed, accepted, dispatched or delivered). Finance approves, holds or rejects settlements and pays them in payouts (`/api/v1/manage/settlements/`, `/manage/payouts/`).
- A payout is marked paid only with the exact amount, method, reference and date. Paid payouts can't be changed.
- Sellers add bank or mobile money details at `/seller/payouts`. Details are encrypted with `PAYOUT_DETAILS_KEY` (required in production; generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`), shown only as the last four digits and must be verified by finance (`/api/v1/manage/payout-accounts/`) before money is sent.
- Refunds are for a whole shipment (`/api/v1/manage/orders/{n}/shipments/{s}/refund/`), then recorded as paid when the money is sent (`/manage/refunds/{id}/pay/`). If the seller had already been paid, the amount is recovered from their next payout.
- Till takings are separate and never appear in payouts.

## Selling on VEYRA

- Anyone with a VEYRA account (email and password, or Google) can apply at `/sell`: store name and description, phone, business type (individual or registered business with its name and number), location, and documents (national ID or passport; certificate of incorporation for registered businesses; optionally tax clearance and proof of address). The email address must be verified before sending.
- Applicants stay customers until VEYRA approves them. Staff with seller rights decide at `/api/v1/manage/sellers/` (approve, reject with a reason, suspend with a reason, reinstate); the applicant is emailed each time and can fix and resend a rejected application. Staff do this in the admin dashboard under **Seller management**.
- Documents are checked by their content (PDF, JPEG or PNG, up to 10 MB), stored outside the public media folder (`PRIVATE_MEDIA_ROOT`) and opened only by the applicant or staff with seller rights; every staff opening is recorded.
- A suspended store's products leave the shop, its till, orders and payouts close, and settlements can't be paid until it is reinstated.

## Product photos

- Sellers (and their managers) upload photos per colour at `/seller/products`. Each upload is checked with Pillow: file type by content, size, resolution (at least 800 px on the short side; 1200 recommended), shape, focus, lighting, heavy JPEG compression and likely duplicates. Unusable photos are kept as rejected with the reason; softer problems are flagged for the reviewer.
- Accepted photos are processed in the background into 3:4 WebP at 480, 828, 1080 and 1440 px wide, without camera or location data. Clothing fills the frame; shoes, bags, watches, jewellery and accessories are placed whole on their own background colour with room around them. If cropping would cut the piece off, it is padded instead. The product is never recoloured or retouched, and nothing is generated.
- The original is kept untouched in private storage. Staff can reprocess from it; the current shop image stays until the new version is approved.
- Every seller photo is reviewed by a person (`/api/v1/manage/photos/`: approve, reject with a reason, reprocess, open the original, usage per provider). Photos that can't be processed go to the review queue instead of hanging. VEYRA staff with image rights skip review unless the checks flag something.
- Processing runs through a small task queue in the database. In development it runs straight after each request; in production set `TASKS_RUN_INLINE=False` and run `python manage.py run_tasks` (or `run_tasks --once` from a scheduler).
- **Photoroom is not integrated.** It is registered as a provider but switched off until it can be built and tested with a key. `IMAGE_PROVIDER=local` is the default.

## The $2 Edit, promotions and reviews

- **The $2 Edit** (`/the-2-edit`): pieces at exactly $2, a few of each, limited per order. Store owners offer a piece from `/seller/deals` and see, before sending, the discount, who pays it and what they earn per unit. VEYRA approves, rejects or removes deals at `/api/v1/manage/deals/` and sets who funds the discount (VEYRA, the seller or shared) at `/api/v1/manage/deal-settings/`. The price, units left and per-order limit are checked on the server in the bag and at checkout.
- **Campaigns and flash sales** (`/api/v1/manage/campaigns/`) and **coupons** (`/api/v1/manage/coupons/`) are funded by VEYRA. Coupons don't apply to $2 Edit or flash-sale pieces.
- Every order line records its regular price, the offer and who paid for the discount; the ledger posts discounts as a cost, never hidden in the margin.
- Deals and campaigns end on time through the `promotions.expire` task, so production needs `run_tasks` running (see Product photos).
- **Reviews**: only customers whose piece was delivered (and not refunded) can review it, once. Every review is read by staff (`/api/v1/manage/reviews/`) before it is published.
- Staff manage all of this in the admin dashboard (**Promotions and campaigns**, **$2 Edit**, and **Product management → Customer reviews**).

## Notifications, support and site content

- **Notifications**: customers, sellers and staff get an in-app notification and an email at each step that concerns them: account, orders (placed, paid, cancelled, dispatched, delivered, refunded, payment failed), seller decisions (application, products, prices, photos, $2 deals), new orders, low stock, reviews, payouts, support replies, and staff alerts (applications, items to review, photo failures, payout requests, disputes, failed payments, system errors and security alerts). The bell in the header and in the seller area shows unread ones; the list is at `/account/notifications` and `/seller/notifications`.
- Emails are sent by the task queue after the change is saved, with retries, so production needs `run_tasks` running. People choose which optional emails they get under **Settings → Emails**; account, order, payment, payout and support emails always go. Links that carry a secret (email confirmation, password reset, guest conversations, newsletter confirmation) are emailed but never stored in the inbox.
- Errors logged by Django or VEYRA become one staff alert per kind of error every 15 minutes; repeated wrong passwords, suspended accounts trying to sign in and revealed payout numbers raise security alerts for super admins. Set `OPERATIONS_EMAIL` to send a copy of support, payment, system and security alerts to a shared inbox.
- **Support**: customers write from `/account/support` (questions, order help, refund requests for paid orders, complaints) and from the order page; a problem with a delivery is a dispute, which holds the seller's payment for that shipment until support resolves it. Sellers write from `/seller/support`. The contact form works without an account: the guest is emailed a private link to the conversation. Staff work the queue at `/api/v1/manage/support/tickets/` (reply, internal notes, assign, priority, resolve, close); the same queue is the admin dashboard's **Support and disputes** section.
- **Site content** is edited in the admin dashboard under **Website content** (or the Django admin's *Site content*) without touching React: announcement bar, homepage hero, banners (the editorial banner and promotion strips), the seven "Shop by category" tiles, FAQs, the information and legal pages (each save keeps a numbered copy), contact details and newsletter sign-ups. Hero, banners and announcements can be scheduled. Photos are uploaded in the same forms (JPEG, PNG or WebP, at least 1200 pixels wide) and saved as WebP at four widths. The site shows the content it shipped with if the API can't be reached. Product collections are managed in the catalogue.
- The site's content is cached for a minute per server process, so an edit can take up to a minute to reach every visitor.
- **Newsletter**: sign-ups are confirmed by email before they count (double opt-in) and can be withdrawn. VEYRA has no newsletter sender yet; the confirmed list is in the admin.

## Seller dashboard

- Approved sellers and their staff work at `/seller`: a sidebar groups the store (overview, sales analytics, earnings, settlements and payouts), products (my products, photos, inventory, reviews, promotions, $2 Edit), selling (online orders, the POS till and its transactions, takings) and team and settings. Each role sees only what it may use; money is the owner's.
- **Online and in-store figures are always separate.** Online customers pay VEYRA, which owes the seller the supplier price; in-store customers pay the seller at the till. Totals of units say how many were online and in store.
- **Listings** (`/seller/listings`): a seller creates a product in one form (basic information, pricing, photos, colours, sizes and measurements, stock per colour and size, shipping). New listings are drafts; on first submission their stock goes into Inventory and their supplier price into Pricing. A product goes on sale by itself once staff approve both it and its price. Sellers never set the customer's price.
- Editing a live product sends it back for review when its name, brand, category, department, type or colours change. Which smaller changes (description, tags, shipping, measurements, new sizes) also need review is set in the admin dashboard under **System settings → Listing review**.
- API: `/api/v1/seller/overview/`, `analytics/?period=7d|30d|90d|365d`, `earnings/`, `reviews/`, `promotions/`, `settings/`, and `listings/` (list, create, read, update, `options/`, and `submit`, `archive`, `publish`, `return_to_draft`).

## Admin dashboard

- Staff work at `/admin` (also linked from their account menu). The sidebar has the 17 sections of the specification; each person sees only what their roles allow, and the server checks every call. Pricing approvals sit under Product management and the fulfilment monitor under Order management.
- Permissions come from roles (`backend/apps/accounts/roles.py`), not from settings per person. A Super Admin invites staff by email (they set their own password from the link), changes roles, suspends and reactivates. Nobody can change their own roles or suspend themselves, and the last active Super Admin can't be removed.
- Online and in-store (POS) figures are kept apart everywhere.
- **Audit log** (Security and audit logs): every successful staff change through `/api/v1/manage/` and the Django admin, sensitive reads (seller documents, original photos, full payout numbers), refused attempts, staff sign-ins and password changes, and failed or suspended sign-ins. Passwords, tokens and account numbers are blanked before saving. Entries can't be changed or deleted, even with database access through Django: a PostgreSQL trigger refuses it.
- API: `/api/v1/manage/overview/`, `fulfilment/`, `pos-overview/?period=…`, `inventory-overview/`, `finance-summary/`, `seller-summary/<id>/`, `customers/`, `staff/`, `roles/`, `audit/`, `listing-rules/`, plus the earlier `/api/v1/manage/…` endpoints.

## Reports and analytics

- `/admin/reports` has charts for the summary, sales, customers, sellers, products, orders and inventory, for staff with reports access (Super Admin, Admin Staff, Finance Administrator). Choose a date range, daily to yearly, and filter by seller, category or product; each figure is compared with the previous period of the same length, and every chart can be shown as a table. The range and filters are kept in the address, so a view can be bookmarked.
- Online sales are paid to VEYRA and in-store (POS) takings to the seller, so they are always shown apart: online in navy, in store in bronze. Only "total marketplace volume" adds them.
- Money comes from the ledger (markup revenue net of reversals, discounts, fees, what sellers earned and were paid) and from order and till lines; nothing is estimated. Staff without finance access get the same pages without amounts.
- `/admin/reports/exports` previews any of the 12 reports of Part 13 and downloads it as CSV, Excel or PDF. Each download is recorded in the audit log. Text that a spreadsheet would run as a formula is quoted.
- "Most viewed" counts shoppers' product page visits from Step 15 on (staff and the product's own seller aren't counted).
- API: `/api/v1/manage/analytics/<summary|sales|customers|sellers|products|orders|inventory>/`, `/api/v1/manage/analytics/options/`, and `/api/v1/manage/reports/<key>/` (add `file=csv|xlsx|pdf` to download), all with `period=7d|30d|90d|365d|mtd|ytd|custom`, `start`, `end`, `interval=day|week|month|year`, `seller`, `category`, `product`, `order_status`, `payment_status`.

## What is still simulated

These parts still need an outside service before they do anything real.

| Feature | Today | Real version in |
| --- | --- | --- |
| Card and mobile money (Paynow) | Not offered; bank transfer only | When merchant keys are available |
| Newsletter campaigns | Sign-ups are confirmed and listed; nothing sends a newsletter yet | When a newsletter service is chosen |
| Google sign-in | Built and tested; hidden until a client ID is set | When `GOOGLE_OAUTH_CLIENT_ID` is set |
| Background removal (Photoroom) | Photos are cropped, resized and optimised locally | When an API key is available |
| Email | Printed to the console in development | When SMTP details are set (see the deployment guide) |

## Before launch

Follow the checklist at the end of [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Also:

- The sample catalogue's photographs load directly from Unsplash. Replace them with your own product photography.
- Brands, prices, stock and policy pages are sample content. Have the policies reviewed.
- Serve `index.html` for unknown paths, because routing happens in the browser.
