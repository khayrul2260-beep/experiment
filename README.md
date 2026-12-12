# SAFALOOM — Premium Men's Fashion E-commerce

**Modesty Is True Elegance** · https://safaloom.com · Currency: BDT (৳) · Market: Bangladesh

A complete, from-scratch Django e-commerce application (Python + Django + HTML/CSS/Vanilla JS only — no React/Node/frameworks). Built fresh; the previous project was preserved untouched under `legacy_old_project/` (and in git history) and was **not** copied.

## Features

- **Storefront**: announcement bar, responsive nav + mobile menu, editorial hero, featured categories, New Arrivals / Featured / Best Sellers, brand story, promo banner, philosophy, newsletter, social section, footer. Product cards (hover image, discount badge, stock, wishlist, quick view), product pages (gallery, size guide, size-specific stock, related, moderated reviews), search/filter/sort/pagination.
- **Accounts**: register/login/logout (email-based, hashed passwords), password reset, optional email verification (`EMAIL_VERIFICATION`), profile + addresses, account dashboard, order history, wishlist, optional Google OAuth (only when `GOOGLE_CLIENT_ID/SECRET` are set; never auto-links without a Google-verified email).
- **Cart**: guest session cart + authenticated cart, size-aware, server-side pricing, coupons, **cart merge on login** with stock re-validation.
- **Checkout**: guest + registered + Buy Now, BD district delivery charges from admin-configured zones, order summary, idempotency key against duplicate submits, transactions + `select_for_update` stock locking, stock movements.
- **Guest order tracking (critical)**: order number + checkout mobile number, rate-limited, generic errors, signed session token, timeline; My Orders stays login-only; public IDs are random `SL-YYYYMMDD-XXXXXXXX`, never DB ids.
- **Orders**: statuses Pending→Confirmed→Processing→Shipped→Delivered/Cancelled, payment Pending/Paid/Failed/Refunded, snapshots, status history.
- **Coupons/promotions**: %/fixed, min order, max discount, dates, usage + per-customer limits; configurable campaigns (seeded FIRST100 = 15% for first 100 registrants).
- **Reviews** (moderated, verified-purchase), **returns/exchanges** (window-configurable, audited events), **contact/FAQ/policies**, newsletter.
- **Custom dashboard** at `/dashboard/` (Django admin remains at `/admin/`): real stats, product/category CRUD with images+sizes, orders, customers, inventory adjustments + history, coupons/campaigns, review moderation, returns, messages, homepage/hero management, delivery zones, store settings, reports, staff roles, activity logs.
- **Roles (server-enforced)**: Owner (all) · Manager · Support · Warehouse · Customer. Deleting products soft-deactivates; settings/staff are Owner-only.
- **SEO/security**: meta/OG/JSON-LD, sitemap.xml, robots.txt, CSRF, ORM-only queries, upload validation via Pillow forms, secure cookies/HTTPS/HSTS when `DEBUG=False`, secrets via env only, login/tracking rate limits.

## Quick start (local SQLite)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # defaults work as-is for local dev
python manage.py migrate
python manage.py seed_demo      # demo catalog, delivery zones, coupons, users (idempotent)
python manage.py runserver
```

- Store: http://127.0.0.1:8000/
- Dashboard: http://127.0.0.1:8000/dashboard/ — owner `admin@safaloom.com` / `admin12345` (**change immediately**)
- Demo customer: `customer@example.com` / `demo12345`
- Django admin: http://127.0.0.1:8000/admin/ (same owner credentials; superuser)

## Tests

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test           # 24 tests
python manage.py collectstatic --noinput
```

Last verified run: check clean, migrations in sync, **24 tests OK**, collectstatic OK, live smoke test 200 on all public pages (see final report).

## Production (PostgreSQL)

1. Set env: `DEBUG=False`, strong `SECRET_KEY`, `ALLOWED_HOSTS=safaloom.com,www.safaloom.com`, `CSRF_TRUSTED_ORIGINS=https://safaloom.com`, `DATABASE_URL=postgres://...`, `SECURE_SSL_REDIRECT=True`, real SMTP `EMAIL_BACKEND`.
2. `pip install -r requirements.txt`, `python manage.py migrate`, `python manage.py collectstatic --noinput`, `python manage.py seed_demo` (or create owner via `createsuperuser` + set role Owner in `/dashboard/staff/`).
3. Serve with gunicorn/whitenoise behind HTTPS reverse proxy. Media: local `media/` volume or configure a Django storage backend (Cloudinary optional — not required; no credentials in code).
4. Timezone `Asia/Dhaka` is configured. Delivery charges, announcement, hero, promos, FAQs, store contact info are all editable in the dashboard — contacts are blank until officially supplied (nothing invented).

## Architecture

Apps: `core` (home/contact/policies/SEO) · `accounts` (custom email User, profile, addresses, wishlist, Google OAuth) · `catalog` (categories/products/images/sizes/size guide) · `cart` (guest+user carts, merge service) · `orders` (orders, snapshots, checkout service, tracking) · `promotions` (coupons/campaigns) · `inventory` (stock movements) · `reviews` · `returns` · `store_settings` (singleton settings, delivery zones, BD districts) · `dashboard` (role-based admin + activity logs). Money is `DecimalField` BDT throughout. All prices/stock/totals are recomputed server-side.

## Known limitations

- Google OAuth/payment gateways are integration-ready but inactive without merchant credentials (by design — no secrets in repo). COD/bKash/Nagad/bank are recorded as payment methods; no live gateway charge is taken in this build.
- Product imagery in `seed_demo` is generated locally (Pillow line-art placeholders per product) so the demo never hotlinks or breaks; replace via dashboard uploads.
- `legacy_old_project/` preserves the previous project for reference only; it is not part of the running app.
