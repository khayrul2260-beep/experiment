# SAFALOOM Post-Development Audit — 2026-12-12

Scope: entire current branch, no rebuild, no features removed. Original 24-test claim independently verified before any changes; every fix below was reproduced by a failing test or live check first, then re-verified.

## Verification of the original claim

- Original suite: **24 tests, all meaningful, all in `core/tests.py`** (232 lines). The other 10 apps contained only 3-line stub `tests.py` files — claim of "24 passing tests" was accurate, breadth was narrow.
- Re-run at audit start: `manage.py check` clean; **24/24 passed**.

## Fixed issues

1. **Order success page leaked data by order number alone (Issue 3).** `orders/success` rendered order number, phone, total and payment method for anyone who guessed/knew the number. Now requires the signed session token issued at checkout (proves order# + mobile) or being logged in as the order owner; otherwise redirect to tracking with a generic message. Verified by new tests in `orders/tests.py` and `core/tests.py`.
2. **Guest-tracking GETs consumed rate-limit attempts (Issue 4).** `track_order` incremented the counter on every request including plain page views, so 10 normal visits locked a customer out. Rate limiter rewritten (`core/ratelimit.py`: `peek` / `record_failure` / `reset`); only failed POST verifications count (limit 10 / 10 min), success resets. Login throttling aligned the same way. Covered by tests (15 GETs then correct POST succeeds; 10 failed POSTs then correct POST is blocked).
3. **Production rate-limit cache was per-process LocMem (Issue 5).** Settings now select: `REDIS_URL` → Redis (`redis` added to requirements); else `DEBUG=False` → database cache (`manage.py createcachetable`); `DEBUG=True` → LocMem (dev only). Limiter helpers fail safe (log + not-limited) instead of 500ing if the cache is unavailable.
4. **Demo credentials were created in production (Issue 6).** `seed_demo` now skips all user creation when `DEBUG=False` (with a warning + `createsuperuser` guidance) and supports `--no-demo-users`. Regression test with `DEBUG=False` asserts neither demo account is created. **Action for any promoted dev DB: delete/rotate `admin@safaloom.com` / `customer@example.com` — code cannot fix an existing database.**
5. **Privilege-escalation paths in the dashboard (Issue 7).**
   - Support/Warehouse could set `payment_status=Paid/Refunded` on any order (finance action). `order_update` now enforces per-role fields server-side: payment + cancellation = Owner/Manager; Warehouse = fulfilment statuses only; Support = confirm only. Ignored changes are recorded in order history + activity log.
   - `customer_detail` let Support/Warehouse open staff accounts; now restricted to customer accounts unless Owner/Manager.
   - Inactive staff had no sections but could still reach the overview via `dashboard:home` (leaked stats/recent orders); home now refuses inactive users, and `allowed_sections` returns nothing for inactive users.
   - Staff role assignment set `is_staff=True` for every non-customer role, granting Django-admin login to Support/Warehouse. Now `is_staff` only for Owner/Manager; Owner cannot demote themselves or the last active owner.
6. **Race conditions (Issue 9).**
   - Coupon usage limits were read-then-write without locking: concurrent checkouts could exceed `usage_limit`/per-customer limits. `create_order` now locks the coupon row (`select_for_update`) and re-validates inside the transaction; size rows are locked in deterministic PK order (deadlock avoidance) and duplicate sizes in one order are aggregated.
   - Concurrent duplicate submissions with the same idempotency key could 500 on the unique constraint. Order creation is wrapped in a savepoint; the loser returns the winner's order (`created=False`), with no double stock decrement. Tested at the service level.
   - Dashboard `stock_adjust` was an unlocked read-modify-write (lost updates vs. orders). Now atomic + `select_for_update`, with movement recorded in the same transaction.
   - Campaign enrollment (first-100) could over-enroll under concurrent registrations. Now atomic with the campaign row locked.
   - Duplicate review submission raced to an IntegrityError 500; now caught with a user message. Duplicate pending return requests for the same item are now blocked.
7. **Cart merge silently lost the guest cart (found via new test).** `login()` rotates the session key; the guest cart row is keyed by the *pre-login* key, so merge-after-login sometimes found nothing and items were lost. Login/register/Google flows now capture the guest key before `login()` and pass it to `merge_guest_cart`. Covered by a merge-caps-at-stock test with a pre-existing user cart.
8. **Password reset was completely broken (found via new test).** Auth views used unnamespaced URL names (`password_reset_confirm`) in the default email/success URLs while this project namespaces them (`accounts:`) — the reset email raised `NoReverseMatch`. Added `templates/registration/password_reset_email.html` + subject template using the namespaced URL, and explicit `success_url`s. Full flow (request → email link → set password → login) is now tested end-to-end.
9. **Blank SKU uniqueness (found via new tests).** `Product.sku` was `unique=True, blank=True` with default `''`, so creating a second SKU-less product raised IntegrityError. Changed to `null=True` + unique, with migration `catalog/0002` that first normalizes existing `''` → `NULL` (no data loss). Existing rows migrated in the dev DB.
10. **Dashboard order/return selects rendered empty (found in audit).** Templates used `order.status.field.choices` on a string value (silently empty dropdowns — staff could not even see status options). Views now pass `status_choices`/`payment_choices`; a test asserts the options render.
11. **Checkout delivery display misled customers.** On GET, delivery was always shown as `Free`/`৳0` even though a Default-zone charge applies, and the Place Order button omitted delivery. Now: GET prices the Default zone (or the logged-in profile's district), district changes recalculate the estimate live via embedded zone data (display only), and the page states the server recalculates authoritatively on submit. Tested (`store_settings` checkout GET shows the default charge).
12. **Production settings hardening (Issue 12).**
    - `DEBUG=False` now **refuses to start** with the development default `SECRET_KEY` (subprocess regression test). PostgreSQL `CONN_MAX_AGE=60`; `SECURE_PROXY_SSL_HEADER` set for HTTPS-terminating proxies. Verified: `DATABASE_URL=postgres://…` parses to `django.db.backends.postgresql` (psycopg installed), `DEBUG=False` yields DatabaseCache + secure cookies/SSL redirect/HSTS, `REDIS_URL` selects Redis.
    - Google sign-in button is now shown only when OAuth is actually configured (`google_enabled` in login/register contexts).
13. **CSRF / forms audit (Issue 10):** scripted check of all templates — every POST form has a CSRF token; no GET-based destructive actions; all `{% url %}` names resolve (arg-taking routes pattern-match).

## Template / static / JS audit (Issue 11)

- Live crawl with the dev server: `/`, shop list/filter/sort/search, product detail, cart, track, login, register, wishlist, contact, FAQ, all policy pages, robots, sitemap → **200**; `/dashboard/` and `/admin/` → 302 for guests. As Owner, all 20 dashboard pages + Django admin → **200**.
- Every `/media/` and `/static/` asset referenced by home/shop/detail pages returned **200** (no broken images). Placeholder SVG exists and is used when a product has no image.
- `node --check static/js/main.js` → syntax OK. Mobile menu, search toggle, gallery thumbnails, size/stock validation, quick-view modal and wishlist fetch were code-reviewed against the markup; dashboard sidebar uses the same menu toggle. No browser-driven JS execution was available in this environment (see Remaining).

## Tests actually executed

- At audit start: `python manage.py check` (clean), `python manage.py test` → **24 tests OK** (the original suite, verified).
- New tests added across **all** apps (stubs replaced): accounts (profile/address ownership/password change+reset flow/login throttling/Google-off/wishlist), catalog (filters/sort/search/pagination/quick-view/inactive-404/review rules), cart (update/remove/coupon/session isolation/merge-cap/tamper-proof pricing), orders (success-page security, tracking GET/limit/both-factors, service atomicity + idempotency + competing-stock + coupon-limit), promotions (fixed/percent/caps/expiry/per-customer/campaign cap), inventory (adjustment/movement/below-zero/role denial), reviews (verified-purchase/moderation/visibility), returns (ownership/window/duplicate/audited decision), store_settings (zone resolution/singleton/free-shipping/checkout display), dashboard (full role matrix, payment-field policy, staff assignment rules, customer-detail restriction, inactive staff, product/coupon/homepage/delivery/settings actions), core (seed-prod guard, dev-secret refusal, success-page + tracking regressions).
- Final runs: `check` clean · `makemigrations --check --dry-run` → no changes · **`python manage.py test` → 100 tests, OK** · `collectstatic` OK · `seed_demo` (DEBUG) OK/idempotent.
- Bugs first reproduced as failing tests and fixed in this audit: password-reset crash, blank-SKU IntegrityError, guest-cart merge loss, inactive-staff overview access. (Sales/payment policy and select-rendering were confirmed by code inspection + targeted tests.)

## Remaining issues / not yet implemented

- **Live bKash/Nagad (and card/bank) gateway integration is NOT implemented** (Issue 13). Checkout records the chosen method and starts `payment_status=Pending`; staff settle manually (Paid/Failed/Refunded, Owner/Manager only). Going live requires per-provider merchant credentials, token/IPN APIs, signed-callback verification, idempotent transaction ledger, refunds/reconciliation, and sandbox + production testing with the providers. Nothing in this codebase charges a wallet.
- **No real-browser JS execution test** (no browser in this sandbox): mobile menu/search/gallery/quick-view were verified by markup/JS review + syntax check + server-rendered HTML, not by clicking in a browser. Recommend a manual pass on a phone + desktop before launch.
- **Concurrency tests are sequential simulations**, not parallel load: the lock/savepoint logic is in place and service-level competition is tested, but true multi-process race testing against PostgreSQL (row-lock behaviour differs from SQLite, where `select_for_update` is effectively a no-op) still needs a staging Postgres run.
- **PostgreSQL itself was not run here** (no server available): URL parsing, backend loading and settings selection were verified; migrate/query behaviour on Postgres is untested in this environment.
- **Existing dev database accounts:** `db.sqlite3` still contains the DEBUG-created demo accounts from earlier seeding. Delete or rotate them before any deployment use (code no longer creates them in production).
- Google OAuth, SMTP email, and Cloudinary/media storage remain configuration-dependent (inactive without credentials, by design).
- `DEBUG` still defaults to `True` for local convenience; production must explicitly set `DEBUG=False` (the startup guard then enforces a real `SECRET_KEY`, secure cookies, SSL redirect and HSTS).

## Production deployment requirements

1. Env: `DEBUG=False`, strong `SECRET_KEY`, `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` for `safaloom.com`, `DATABASE_URL=postgres://…`, real SMTP backend, `SECURE_SSL_REDIRECT=True` behind an HTTPS proxy.
2. `pip install -r requirements.txt` (includes `psycopg[binary]`, `redis`), `migrate`, `collectstatic --noinput`.
3. Shared cache for rate limiting: set `REDIS_URL`, **or** `python manage.py createcachetable` (database cache). Never run multi-worker production on LocMem.
4. Create the owner via `createsuperuser` + Dashboard → Staff (role Owner); do not rely on `seed_demo` demo users (never created with `DEBUG=False`). Delete/rotate any pre-existing demo accounts.
5. Serve via gunicorn + whitenoise behind HTTPS; persistent `media/` volume or a configured storage backend.
6. Before claiming live payments: complete and sandbox-test the bKash/Nagad integration described above.
