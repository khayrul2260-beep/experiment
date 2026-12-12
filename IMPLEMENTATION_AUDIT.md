# SAFALOOM Master Upgrade — Phase 1 Audit (2026-12-12)

Branch: existing session branch (no reset, no rebuild). Prior work preserved: audit fixes (100→103 tests), legacy UI replication (customer + dashboard, UI_MAPPING.md).

## Existing functionality confirmed
- Apps: core, accounts, catalog, cart, orders, promotions, inventory, reviews, returns, store_settings, dashboard. Custom email user + roles (owner/manager/support/warehouse), dashboard permission matrix server-enforced.
- Catalog: flat Category (name/slug required manually), Product (price/compare/sku/featured/new/best/meta), ProductImage, ProductSize (size only, unique product+size), SizeGuideRow. List filters: category/q/sort(newest/price/popular), pagination.
- Orders: transactional create_order with row locks, coupon lock, idempotency savepoint, stock decrement + movements; guest tracking requires order#+mobile (signed token), rate-limited failed POSTs only; checkout district ChoiceField from hardcoded list in store_settings/districts.py (buggy dedupe: Comilla+Cumilla both present → 65 entries).
- Delivery: DeliveryZone(name=district, charge, is_default) via charge_for(); free-shipping threshold on SiteSettings. No division/upazila/locality models.
- Returns: types return/exchange, reasons, statuses pending/approved/rejected/completed/cancelled only; no images, refund amount, lifecycle validation, restock-on-inspection; order cancellation did NOT restore stock.
- Reports: simple dashboard:reports (non-cancelled totals, top products by name, 30-day daily) — no date-range presets, no previous-period comparison, no profit, current-state only.
- Promotions: coupons (percent/fixed/min/max/usage/per-customer/dates) + campaigns; no category/product-scoped coupons.
- Tests: 103 passing (verified previous phase). Timezone already Asia/Dhaka.

## Gaps vs master prompt (to implement additively)
1. No Brand model; no category parent/featured/SEO/updated_at; slugs manual, no auto-unique service.
2. Product lacks brand/barcode/cost/tags/low-stock threshold; variants are size-only.
3. No Division/District/Upazila/DhakaLocality/DeliveryRate models; checkout is district-only free choice, no dependent validation, no locality concept, no rule priority/snapshot beyond DeliveryZone FK.
4. Analytics: no presets (prev day/week/month/year/custom), no comparisons, no profit/COGS snapshot, no category/customer-growth series.
5. Returns: no extended lifecycle/transitions, refund/exchange tracking fields, supporting images, restock gating; cancellation stock restoration missing.
6. Filters: no brand/price-range/size/color/availability/subcategory-descendant filtering, no search suggestions, no recently-viewed/compare, no best-seller sort by real sold qty.
7. Coupon scoping (category/product) absent; cost price absent so profit impossible.

## Bangladesh dataset
Source: bdapis.com v1.2 (`/division/{name}`), fetched 2026-12-12 into `store_settings/data/bangladesh_locations.json`: **8 divisions, 64 districts, 491 upazilas**. Not independently verified against BBS/govt gazette in this sandbox — documented as source limitation, admin-editable in DB after seeding. Dhaka district upazilas correctly list only rural upazilas (Dhamrai, Dohar, Keraniganj, Nawabganj, Savar); city areas handled as separate DhakaLocality rows (prompt list), never as upazilas.

## Migration safety
All changes additive: new models, nullable fields, expanded choices (max_length widened), one constraint change on ProductSize (product+size → product+size+color+volume). No field drops/renames, no data resets. Existing orders/slugs/prices untouched.
