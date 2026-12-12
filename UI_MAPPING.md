# Legacy UI → New Project Mapping (Phase 1)

Source of truth: `legacy_old_project/` (original `khayrul2260-beep/experiment` main). No safaloom.com reference used.

| Legacy component | Legacy file | New template | Notes |
|---|---|---|---|
| Customer topbar+navbar+drawer | `templates/customer/master/nav.html`, `static/customer/css/navbar.css` :root `--nafi-*`, topbar 38px bg #010025, navbar 78px sticky black, nav-link 12px/600 cyan underline, dropdown #000000e9 210px, cart-count red | `templates/base.html` | Inline SVG icons instead of Bootstrap Icons; SHOP dropdown from `nav_categories`; logos `logo_brand.png`+`nafi_title.png` |
| Footer | `templates/customer/master/footer.html`, `footer.css` bg rgb(1,0,26), 5-col grid | `templates/base.html` footer | Social only if configured in SiteSettings; newsletter wired to `core:newsletter` |
| Homepage hero slider | `mobile_home.html` slider + `hero.css` (Black Ops One 80px, gradient, white btn) | `templates/core/home.html` | All `hero_slides` passed from `core.views.home`; auto-advance vanilla JS |
| 2nd hero / feature cards | `mobile_home.html` PREMIUM QUALITY/TIMELESS DESIGN/BUILT TO LAST | home.html feature strip | Real copy from legacy, inline SVG |
| Categories/Featured/All/New | `featured_products.css` grid 5col gap10px1px, img 3/4 bg #f5f5f5, name 18px | home.html + `includes/product_card.html` | Order: hero, 2nd hero, features, categories, featured, all, new arrivals |
| Product detail | `product_detail.css` container 1400, grid 1.15/0.85 gap70, thumbs 82x95 column, size-btn 58x48 | `catalog/detail.html` (hooks kept) | Restyled via CSS; JS thumbs/size/qty preserved |
| Catalog/list, cart, checkout, accounts, orders, contact | legacy css files per page | existing templates, restyled | Hooks kept: `product-card,size-option,form-card,cart-layout,summary` |
| About (legacy ABOUT nav target) | `about.css` | NEW `core:about` + `templates/core/about.html` reusing SiteSettings story | Additive only |
| Admin base/sidebar/topbar | `admin_dashboard/master/base|sidebar|navbar.html`, `admin_panel/css/base.css` :root Poppins, sidebar 200px, header 269px, navbar 75px | `templates/dashboard/base.html` | Permission groups kept (`sections`); collapse + mobile drawer JS |
| Admin dashboard cards/tables | `dashboard.css` surface #0d0d0d border #202020 r7, value22/600 label9 | `dashboard/home.html` etc via scoped CSS | Real DB stats only, no fake chart data |
| Logos | `customer/images/logo_brand.png,logo_title.png,nafi_title.png,nafi.png`; `admin_panel/images/logo.png,brand_title.png,brand.png` | copied to `static/images/` | Official assets, not distorted |

Not copied: legacy Bootstrap/FA CDNs, decorative dark-mode/fullscreen/fake notification controls, `href="#"` dead links.
