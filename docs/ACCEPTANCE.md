# VEYRA 2.0 acceptance record (Step 16)

This file checks the Part 25 acceptance criteria and the Part 21 and Part 35 scenarios against evidence. It records
what was tested, how, and what still depends on an outside service. Tests live in `backend/apps/<app>/tests/`; run them
all with `python manage.py test --settings=config.settings.test`.

**Not deployed.** Everything below was run on a development machine, against PostgreSQL. Nothing here means VEYRA is
live (see `docs/DEPLOYMENT.md`).

Key: ✅ done and tested · ⚠️ built, but depends on an outside service that isn't set up yet · ❌ not done

## Part 21: journeys

| Journey | Test | Result |
| --- | --- | --- |
| Customer: register → browse → product → colour and size → bag → checkout → pay → order → track → review | `core/test_acceptance.py` `CustomerJourney` (through the public API, as the storefront calls it) | ✅ |
| Seller: apply → approval → dashboard → listing → photos → variants → measurements → pricing → stock → approval → order → fulfilment → payout | `sellers/tests/test_sellers.py` `test_apply_then_approved_opens_the_store`, `sellers/tests/test_dashboard.py` `test_seller_journey`, `imaging/tests/test_imaging.py` `test_upload_process_review_publish`, `settlements/tests/test_settlements.py` (payout path) | ✅ |
| Administrator: sign in → approve seller → moderate → images → orders → commission → payout → refund → analytics → export → audit | `backoffice/tests/test_admin.py` `test_administrator_journey`, `backoffice/tests/test_analytics.py` | ✅ |
| $2 Edit: submit → approve → public page → buy → order → seller sees it → settlement | `dollar_deals/tests/test_deals.py` `test_the_two_dollar_deals_journey` | ✅ |

## Part 35: scenarios

| Scenario | Test | Result |
| --- | --- | --- |
| A: physical (till) sale | `pos/tests/test_pos.py` `test_scenario_a_physical_sale` | ✅ |
| B: online sale | `orders/tests/test_checkout.py` `test_scenario_b_online_sale` | ✅ |
| C: online and till both want the last unit | `inventory/tests/test_services.py` `test_online_and_pos_cannot_both_take_the_last_unit` (real threads on PostgreSQL), `pos/tests/test_pos.py` `test_scenario_c_online_hold_blocks_the_till` | ✅ |
| D: supplier price and markup | `pricing/tests/test_pricing.py` `test_scenario_d` | ✅ |
| E: payment and who is owed what | `orders/tests/test_checkout.py` `test_scenario_e_payment_records_who_is_owed_what` | ✅ |
| F: several sellers, one payment | `orders/tests/test_checkout.py` `test_scenario_f_three_sellers_one_payment`, `settlements/tests/test_settlements.py` `test_three_sellers_settle_and_fulfil_independently` | ✅ |
| G: restocking | `pos/tests/test_pos.py` `test_scenario_g_restock`, `inventory/tests/test_api.py` `test_restock_adjust_return_and_ledger` | ✅ |
| H: till permissions | `pos/tests/test_pos.py` `test_scenario_h_cashier`, `test_owner_and_manager_rights` | ✅ |
| I: refund and return (stock, ledger, analytics) | `settlements/tests/test_settlements.py` `test_online_refund_and_return`, `pos/tests/test_pos.py` `test_reverse_and_restock`, `core/test_acceptance.py` `AnalyticsReflectReversals` | ✅ |

## Part 25: acceptance criteria

### Customer

| Criterion | Evidence | Result |
| --- | --- | --- |
| Can register | `accounts/tests/test_auth_api.py` `test_register_creates_signed_in_customer_and_sends_verification`; customer journey | ✅ |
| Can sign in with email and password | `test_login_and_logout`, `test_login_is_rate_limited` | ✅ |
| Can sign in with Google once configured | `test_new_google_user_becomes_verified_customer` and four more Google tests (token checking mocked) | ⚠️ Needs a Google OAuth client ID; not tried against Google itself |
| Can browse real backend products | `catalogue/tests/test_storefront_api.py`; customer journey | ✅ |
| Can search and filter | `test_storefront_api.py` (search, colour, size, department, facets); customer journey | ✅ |
| Can select colours and sizes | Customer journey; `cart/tests/test_cart.py` | ✅ |
| Can view measurements and size charts | `test_storefront_api.py` (size chart by category, measurements in cm and inches) | ✅ |
| Can add to bag | `cart/tests/test_cart.py` (15 tests, server-side prices and stock caps) | ✅ |
| Can manage wishlist | `test_save_list_remove`, `test_move_to_bag`, `test_guest_bag_and_wishlist_merge_at_sign_in` | ✅ |
| Can complete the configured checkout | `orders/tests/test_checkout.py` (bank transfer, collection, delivery, tampered totals refused) | ✅ Bank transfer only (see Payments) |
| Can view orders | `test_guests_see_their_own_orders_and_track_by_email`; customer journey | ✅ |
| Can track deliveries | `/orders/track/` timeline in the customer journey and settlement tests | ✅ |
| Can submit eligible reviews | `reviews/tests/test_reviews.py`; customer journey | ✅ |

### Seller

| Criterion | Evidence | Result |
| --- | --- | --- |
| Register and apply | `sellers/tests/test_sellers.py` `test_apply_then_approved_opens_the_store`, `test_registered_business_needs_its_details_and_certificate` | ✅ |
| Approved by an administrator | same; `test_rejected_with_reason_then_fixed_and_sent_again` | ✅ |
| Independent seller dashboard | `sellers/tests/test_dashboard.py` `test_sellers_only_see_their_own`; `core/test_security.py` (42 seller routes closed to others) | ✅ |
| Manage their store | `test_store_settings`, `test_roles` | ✅ |
| List products | `test_seller_journey`, `test_editing_a_draft_and_a_live_product` | ✅ |
| Upload photographs | `imaging/tests/test_imaging.py` `test_upload_process_review_publish` | ✅ |
| Image-enhancement pipeline | Local processing (crop to 3:4, resize, WebP, checks for blur, size, duplicates and location data): 15 imaging tests | ⚠️ Background removal (Photoroom) not integrated; `test_photoroom_is_not_pretended` |
| Colour and size variants | `test_seller_journey`; catalogue workflow tests | ✅ |
| Optional measurements | `test_seller_journey`, storefront measurement tests | ✅ |
| Manage inventory | `inventory/tests/test_api.py`, `pos/tests/test_pos.py` `test_scenario_g_restock` | ✅ |
| Manage orders | `settlements/tests/test_settlements.py` (confirm stock, accept, ready, dispatch, deliver) | ✅ |
| Sales analytics | `test_online_and_in_store_figures_are_separate` | ✅ |
| Earnings and payouts | `settlements/tests/test_settlements.py` (14 tests) | ✅ |
| Submit to the $2 Edit | `dollar_deals/tests/test_deals.py` | ✅ |

### Super Admin

| Criterion | Evidence | Result |
| --- | --- | --- |
| Complete administration dashboard | `backoffice/tests/test_admin.py` `test_administrator_journey`, `test_each_role_reaches_only_its_sections` | ✅ |
| Approve and manage sellers | `test_apply_then_approved_opens_the_store`, `test_suspended_store_is_off_sale_and_closed_until_reinstated` | ✅ |
| Moderate products | `catalogue/tests/test_workflow_seed.py` | ✅ |
| Moderate images | `imaging/tests/test_imaging.py` (review, reject with reason, flags) | ✅ |
| Manage customers | `test_search_profile_restrict_and_restore` | ✅ |
| Monitor orders | `test_administrator_journey`; fulfilment and issue tests | ✅ |
| Payments and commissions | `payments/tests/test_webhooks.py`, `pricing/tests/test_pricing.py`, ledger tests | ✅ Bank transfer verified by finance staff |
| Payouts | `settlements/tests/test_settlements.py` | ✅ |
| Manage the $2 Edit | `dollar_deals/tests/test_deals.py` | ✅ |
| Promotions | `promotions/tests/test_promotions.py` | ✅ |
| Categories | `catalogue` admin and workflow tests | ✅ |
| Website content | `content/tests/test_content.py` | ✅ |
| Staff permissions | `test_invite_assign_suspend_and_reactivate`, `test_safeguards_around_privileged_accounts` | ✅ |
| Interactive analytics | `backoffice/tests/test_analytics.py` (figures match the database) | ✅ |
| Export reports | 12 reports × CSV, Excel, PDF in `test_analytics.py` | ✅ |
| Audit logs | `test_entries_are_append_only`, `test_secrets_are_never_written`, `test_failed_sign_ins_and_django_admin_changes_are_recorded` | ✅ |
| System settings | settlement policy, listing rules, deal settings, markup rules, delivery zones: admin and pricing tests | ✅ |

### Overall application

| Criterion | Evidence | Result |
| --- | --- | --- |
| Existing storefront preserved and improved | Same design (black, white, ivory, beige, champagne); now served by real data | ✅ |
| Django backend operational | `manage.py check`, `check --deploy` under production settings (`core/test_deploy.py`) | ✅ |
| PostgreSQL operational | Every test runs on PostgreSQL, including row-locking concurrency tests | ✅ |
| Frontend and backend communicating | Customer journey through the API; browser checks in every step | ✅ |
| Authentication | 32 auth tests: CSRF, rate limits, sessions, suspension | ✅ |
| Role permissions enforced | `core/test_security.py` (every one of 205 staff and seller routes refuses the public and customers); per-role tests | ✅ |
| Image pipeline when configured | Local pipeline works; Photoroom not integrated | ⚠️ |
| Seller and customer journeys | Part 21 table above | ✅ |
| Multi-vendor checkout | Scenario F | ✅ |
| Payment integration accurately represented | Bank transfer works end to end; Paynow is listed as "not available" and changes nothing when keys are set (`payments/tests/test_webhooks.py`) | ✅ Honest. ⚠️ Paynow needs merchant keys and documentation |
| $2 Edit | `dollar_deals/tests/test_deals.py` (journey, last unit, refunds) | ✅ |
| Dashboards use real data | Analytics totals checked against the database; no invented figures | ✅ |
| Major tests passing | Full suite (see below) | ✅ |
| Responsive layouts | 325 checks at five widths, see below | ✅ |
| Documentation | `README.md`, `docs/DEPLOYMENT.md`, this file, API docs at `/api/v1/docs/` | ✅ |

## Security review (Part 15)

| Area | Finding | Action |
| --- | --- | --- |
| Permissions | Every endpoint needs sign-in unless it opts out; staff areas check capabilities, sellers see only their own store | New route sweep in `core/test_security.py` covers every route, so new ones are checked automatically |
| Privilege escalation | Profile edits and sign-up ignore role fields | Tests for both |
| Object isolation | Sellers, customers and guests see only their own listings, orders, addresses and bags | Existing tests plus a cross-seller listing test |
| CSRF | Session auth with CSRF on every write; only the payment webhook is exempt, and it authenticates and re-confirms with the provider | No change |
| CORS | Off unless `CORS_ALLOWED_ORIGINS` is set; credentials only for listed origins | Documented |
| Rate limiting | Sign-in, sign-up, password reset, verification, checkout, order tracking, contact and newsletter | **Fixed:** production now uses a shared database cache; the default per-process cache would have given each gunicorn worker its own allowance |
| Uploads | Real type read from the file's bytes, size limits (photos 20 MB, site images 15 MB, documents 10 MB), location data stripped, originals and documents kept private | No change |
| Cookies and HTTPS | Secure, HttpOnly session cookie; HSTS; SSL redirect; `check --deploy` clean | Test added |
| Secrets in the frontend | Only the API and media addresses are build-time values; the built bundle was searched for secret names: none | No change |
| SQL | ORM throughout; the three raw statements take no user input | No change |
| Audit | Append-only, secrets never written | No change |
| Backups | Strategy written in `docs/DEPLOYMENT.md` | Documented |
| API docs | Staff-only in production | Test added |
| Schema generation | Building the API docs touched the database through the stock-locations view | **Fixed:** guarded |

## Test and build results

Run on 18 December 2026, on Windows with PostgreSQL 18 and Python 3.14.

| Check | Result |
| --- | --- |
| Backend tests (`manage.py test`) | 333 tests, all pass |
| `manage.py check` and `makemigrations --check` | No issues, no missing migrations |
| `manage.py check --deploy` with production settings | No issues (also run by `core/test_deploy.py`) |
| OpenAPI schema (`spectacular --validate --fail-on-warn`) | Valid, no warnings |
| `collectstatic` with production storage | 157 files, hashed and compressed |
| Frontend `tsc -b` and `npm run build` | Pass |
| Built bundle searched for secret setting names | None found |

**Responsive pass** at 320, 375, 768, 1024 and 1440px: 325 page-and-width checks, each looking for horizontal overflow
and whether a signed-in page was sent back to sign-in.

| Area | Pages | Checks | Result |
| --- | --- | --- | --- |
| Storefront (signed out) | home, department, shop, product, search, bag, checkout, sign in, register, sell, $2 Edit, track, new arrivals, wishlist, forgot password, info page | 80 | ✅ |
| Customer account | overview, profile, addresses, orders, an order, wishlist, settings, notifications, support, new message | 50 | ✅ after a fix |
| Seller dashboard | overview, listings, new listing, analytics, earnings, orders, payouts, till, till sales, till stock, $2 Edit, settings, support | 65 | ✅ |
| Admin (Admin Staff) | 18 sections | 90 | ✅ |
| Finance (Finance Admin) | finance summary, payments, settlements, payouts, payout details, refunds, ledger, POS report | 40 | ✅ |

**Fixed:** at exactly 1024px a signed-in customer's header (which adds the notifications bell) was 24px too wide, so
every page scrolled sideways. Between 1024 and 1279px the menu spacing is now slightly tighter. It was rechecked
signed in at 1024, 1060, 1120, 1200, 1279, 1280 and 1320px. From 1280px up the spacing is unchanged.

## Still depends on outside services

- **Paynow** (card and mobile money): not integrated. Needs merchant keys and Paynow's current documentation.
- **Photoroom** (background removal): not integrated. Needs an API key.
- **Google sign-in**: built and tested with mocked token checks. Needs a client ID to work.
- **Email**: works with any SMTP server. None is set up.
- **Object storage**: wired up and tested against the settings. No live bucket was used.
- **Newsletter sending**: sign-ups only.
