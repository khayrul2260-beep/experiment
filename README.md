# SAFALOOM — Premium Men's Fashion E-commerce

**Modesty Is True Elegance** · https://safaloom.com · Currency: BDT (৳) · Market: Bangladesh

A complete, from-scratch Django e-commerce application (Python + Django + HTML/CSS/Vanilla JS only — no React/Node/frameworks). Built fresh; the previous project was preserved untouched under `legacy_old_project/` (and in git history) and was **not** copied.

## Features

- **Storefront**: announcement bar, responsive nav + mobile menu, editorial hero, featured categories, New Arrivals / Featured / Best Sellers, brand story, promo banner, philosophy, newsletter, social section, footer. Product cards (hover image, discount badge, stock, wishlist, quick view), product pages (gallery, size guide, size-specific stock, related, moderated reviews), search/filter/sort/pagination.
- **Accounts**: register/login/logout (email-based, hashed passwords), password reset, optional email verification (`EMAIL_VERIFICATION`), profile + addresses, account dashboard, order history, wishlist, optional Google OAuth (only when `GOOGLE_CLIENT_ID/SECRET` are set; never auto-links without a Google-verified email).
- **Cart**: guest session cart + authenticated cart, size-aware, server-side pricing, coupons, **cart merge on login** with stock re-validation.
- **Checkout**: guest + registered + Buy Now; fixed Bangladesh country with dependent Division→District→Upazila selects plus a separate Dhaka delivery-area select (Dhaka city neighbourhoods are localities, never upazilas); all combinations validated server-side. Delivery charge priority: locality → upazila → district → inside/outside-Dhaka default → legacy zone (`store_settings/delivery.py`), snapshotted on the order so later rate changes never rewrite history. Idempotency key, transactions + `select_for_update` stock locking, stock movements.
- **Guest order tracking (critical)**: order number + checkout mobile number, rate-limited, generic errors, signed session token, timeline; My Orders stays login-only; public IDs are random `SL-YYYYMMDD-XXXXXXXX`, never DB ids.
- **Orders**: statuses Pending→Confirmed→Processing→Shipped→Delivered/Cancelled, payment Pending/Paid/Failed/Refunded, snapshots, status history.
- **Coupons/promotions**: %/fixed, min order, max discount, dates, usage + per-customer limits; configurable campaigns (seeded FIRST100 = 15% for first 100 registrants).
- **Reviews** (moderated, verified-purchase), **returns/exchanges** (window-configurable, audited events), **contact/FAQ/policies**, newsletter.
- **Custom dashboard** at `/dashboard/` (Django admin remains at `/admin/`): real stats, **Analytics** (Asia/Dhaka presets — previous day/week/month/year/custom — vs preceding period; revenue excludes cancelled orders; profit only from order-time cost snapshots; Owner/Manager only), product/category/brand CRUD (hierarchical categories with cycle protection, reusable auto-slug service, flexible variants: size/color/material/volume/SKU/price), orders (cancellation restores stock once), customers, inventory, coupons/campaigns, review moderation, **returns lifecycle** (Requested→Under Review→Approved→Pickup→Received→Inspection→Refund/Exchange→Completed; restock only on inspected completion with explicit checkbox), messages, homepage management, delivery zones+rates+Dhaka localities, store settings, reports, staff roles, activity logs.
- **Shopping experience**: brand/price/size/color/availability filters, subcategory-descendant category filtering, best-seller sort by real sold quantity, search suggestions, recently viewed (session), product comparison (session, max 4).
- **Roles (server-enforced)**: Owner (all) · Manager · Support · Warehouse · Customer. Deleting products soft-deactivates; settings/staff are Owner-only.
- **SEO/security**: meta/OG/JSON-LD, sitemap.xml, robots.txt, CSRF, ORM-only queries, upload validation via Pillow forms, secure cookies/HTTPS/HSTS when `DEBUG=False`, secrets via env only, login/tracking rate limits.

## Quick start (local SQLite)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # defaults work as-is for local dev
python manage.py migrate
python manage.py seed_demo      # demo catalog/zones/coupons; demo USERS only when DEBUG=True
python manage.py seed_locations # BD locations (8/64/491) + Dhaka delivery areas; safe to re-run
python manage.py runserver
```

- Store: http://127.0.0.1:8000/
- Dashboard: http://127.0.0.1:8000/dashboard/ — dev-only owner `admin@safaloom.com` / `admin12345` (**change immediately; never created when `DEBUG=False`**)
- Dev-only demo customer: `customer@example.com` / `demo12345`
- Django admin: http://127.0.0.1:8000/admin/ (same owner credentials; superuser)

## Tests

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test           # 124 tests (see AUDIT.md, UI_MAPPING.md, IMPLEMENTATION_AUDIT.md)
python manage.py seed_locations   # BD divisions/districts/upazilas + Dhaka areas (idempotent)
python manage.py collectstatic --noinput
```

Post-development audit: see **AUDIT.md** (fixed issues, remaining issues, production requirements).

## Production (PostgreSQL)

1. Set env: `DEBUG=False`, strong `SECRET_KEY`, `ALLOWED_HOSTS=safaloom.com,www.safaloom.com`, `CSRF_TRUSTED_ORIGINS=https://safaloom.com`, `DATABASE_URL=postgres://...`, `SECURE_SSL_REDIRECT=True`, real SMTP `EMAIL_BACKEND`.
2. `pip install -r requirements.txt`, `python manage.py migrate`, `python manage.py collectstatic --noinput`, then create the cache table for rate limiting: `python manage.py createcachetable` (database-cache mode) **or** set `REDIS_URL` (recommended). Create the owner with `python manage.py createsuperuser`, then set role=Owner in Dashboard > Staff. `seed_demo` in production seeds catalog/zones/coupons only — it never creates demo users when `DEBUG=False`. If a development database is ever promoted, delete/rotate the `admin@safaloom.com` and `customer@example.com` demo accounts first.
3. Serve with gunicorn/whitenoise behind HTTPS reverse proxy. Media: local `media/` volume or configure a Django storage backend (Cloudinary optional — not required; no credentials in code).
4. Timezone `Asia/Dhaka` is configured. Delivery charges, announcement, hero, promos, FAQs, store contact info are all editable in the dashboard — contacts are blank until officially supplied (nothing invented).

## Architecture

Apps: `core` (home/contact/policies/SEO) · `accounts` (custom email User, profile, addresses, wishlist, Google OAuth) · `catalog` (hierarchical categories, brands, products/images/flexible variants, slug service) · `cart` (guest+user carts, merge service) · `orders` (orders, location/cost snapshots, checkout service, tracking) · `promotions` (coupons/campaigns) · `inventory` (stock movements) · `reviews` · `returns` (lifecycle + audit events) · `store_settings` (settings, delivery zones/rates, Division/District/Upazila/DhakaLocality, JSON location endpoints) · `dashboard` (role-based admin + analytics + activity logs). Money is `DecimalField` BDT throughout. All prices/stock/totals are recomputed server-side. `cost_price`/`unit_cost` are staff-only (product form + analytics profit) and never rendered to customers.

Bangladesh dataset: `store_settings/data/bangladesh_locations.json` (bdapis.com v1.2, fetched 2026-12-12; 8 divisions, 64 districts, 491 upazilas) — see IMPLEMENTATION_AUDIT.md for provenance and the not-yet-officially-verified limitation.

## Payments — bKash / Nagad are NOT integrated

Checkout lets the customer *choose* COD, bKash, Nagad or Bank Transfer and records that choice on the order (`payment_method`, `payment_status=Pending`). **No live gateway charge, callback, or webhook is implemented or tested in this build.** Live bKash/Nagad integration requires: merchant account + credentials from the provider, their API/SDK token flow, server-side payment initiation with the authoritative server-computed amount, signed callback/IPN verification, idempotent transaction recording, and reconciliation/refund handling — then end-to-end testing in each provider's sandbox. Do not represent bKash/Nagad checkout as live until that work is done. Staff mark payment Paid/Failed/Refunded manually in the dashboard (Owner/Manager only).

## Known limitations

- Google OAuth is inactive without `GOOGLE_CLIENT_ID/SECRET` (by design — no secrets in repo).
- Product imagery in `seed_demo` is generated locally (Pillow line-art placeholders per product) so the demo never hotlinks or breaks; replace via dashboard uploads.
- `legacy_old_project/` preserves the previous project for reference only; it is not part of the running app.
