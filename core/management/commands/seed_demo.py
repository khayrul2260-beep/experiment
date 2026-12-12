"""Seed demo catalog/settings/users. Idempotent. Dev only."""
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from catalog.models import Category, Product, ProductImage, ProductSize, SizeGuideRow
from core.models import FAQ, HeroSlide, PromoBanner
from inventory.models import StockMovement
from promotions.models import Coupon, PromotionCampaign
from store_settings.models import DeliveryZone, SiteSettings

User = get_user_model()


def make_image(path, label, sub):
    from PIL import Image, ImageDraw
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path
    img = Image.new("RGB", (900, 1125), (242, 240, 235))
    d = ImageDraw.Draw(img)
    # shirt/panjabi silhouette-ish rectangle with collar
    d.rectangle([300, 220, 600, 920], outline=(17, 17, 17), width=6)
    d.polygon([(300, 220), (450, 330), (600, 220)], outline=(17, 17, 17), width=6)
    d.line([(450, 330), (450, 920)], fill=(120, 120, 120), width=3)
    d.text((450, 520), "SAFALOOM", fill=(17, 17, 17), anchor="mm")
    d.text((450, 565), label, fill=(90, 90, 90), anchor="mm")
    d.text((450, 600), sub, fill=(120, 120, 120), anchor="mm")
    img.save(path)
    return path


class Command(BaseCommand):
    help = "Seed SAFALOOM demo/catalog data (idempotent). Demo users are created ONLY in DEBUG mode."

    def add_arguments(self, parser):
        parser.add_argument("--no-demo-users", action="store_true",
                            help="Do not create demo users even in DEBUG mode.")

    def handle(self, *args, **opts):
        site = SiteSettings.load()
        site.support_email = site.support_email or "support@safaloom.com"
        site.save()
        media = Path(settings.MEDIA_ROOT) / "seed"
        hero_path = make_image(media / "hero.jpg", "Modesty Is True Elegance", "New Collection")
        HeroSlide.objects.get_or_create(title="Modesty Is True Elegance", defaults={
            "subtitle": "Premium men's essentials — calm design, honest fabrics, delivered across Bangladesh.",
            "button_text": "Shop New Arrivals", "button_url": "/shop/?sort=newest", "is_active": True})
        hs = HeroSlide.objects.filter(title="Modesty Is True Elegance").first()
        if hs and not hs.image:
            with open(hero_path, "rb") as f:
                hs.image.save("seed/hero.jpg", File(f), save=True)
        PromoBanner.objects.get_or_create(title="First-order welcome", defaults={
            "text": "Early SAFALOOM customers receive a welcome offer — see your account after registering.", "is_active": False})

        cats_data = [
            ("T-Shirts", "t-shirts", "Soft everyday tees in breathable cotton."),
            ("Shirts", "shirts", "Crisp formal and casual shirts."),
            ("Punjabi", "punjabi", "Elegant modest punjabis for every occasion."),
            ("Essentials", "essentials", "Polos and core wardrobe essentials."),
        ]
        cats = {}
        for name, slug, desc in cats_data:
            c, _ = Category.objects.get_or_create(slug=slug, defaults={"name": name, "description": desc, "sort_order": cats_data.index((name, slug, desc))})
            cats[slug] = c

        products = [
            # name, slug, cat, price, compare, featured flags, sizes(stock)
            ("Classic Cotton T-Shirt — White", "classic-cotton-tshirt-white", "t-shirts", 850, 1200, (True, True, False), [("S", 12), ("M", 20), ("L", 3), ("XL", 0)]),
            ("Essential Crew Tee — Charcoal", "essential-crew-tee-charcoal", "essentials", 790, None, (True, False, True), [("M", 25), ("L", 18), ("XL", 9)]),
            ("Oxford Formal Shirt — White", "oxford-formal-shirt-white", "shirts", 1650, 2100, (True, False, True), [("39", 8), ("40", 14), ("41", 6), ("42", 10)]),
            ("Slim Casual Shirt — Grey", "slim-casual-shirt-grey", "shirts", 1450, None, (False, True, False), [("S", 10), ("M", 15), ("L", 12)]),
            ("Premium Punjabi — Off-White", "premium-punjabi-offwhite", "punjabi", 2850, 3400, (True, True, True), [("38", 6), ("40", 11), ("42", 4), ("44", 7)]),
            ("Festive Punjabi — Charcoal", "festive-punjabi-charcoal", "punjabi", 3200, None, (False, False, True), [("40", 9), ("42", 13)]),
            ("Everyday Polo — Black", "everyday-polo-black", "essentials", 1250, 1600, (False, True, False), [("M", 16), ("L", 16), ("XL", 5)]),
            ("Breathable Henley Tee", "breathable-henley-tee", "t-shirts", 950, None, (True, False, False), [("S", 14), ("M", 14), ("L", 14)]),
        ]
        for name, slug, cat_slug, price, compare, flags, sizes in products:
            p, created = Product.objects.get_or_create(slug=slug, defaults={
                "name": name, "category": cats[cat_slug], "price": Decimal(price),
                "compare_at_price": Decimal(compare) if compare else None,
                "short_description": name.split("—")[0].strip() + " — premium SAFALOOM everyday wear.",
                "description": "Carefully made with breathable fabric, a clean modest cut and SAFALOOM finishing. Wash cold, dry shade.",
                "sku": f"SL-{slug[:12].upper()}", "is_featured": flags[0], "is_new_arrival": flags[1], "is_best_seller": flags[2]})
            for i, (size_label, stock) in enumerate(sizes):
                s, sc = ProductSize.objects.get_or_create(product=p, size=size_label, defaults={"stock": stock, "sort_order": i})
                if sc and stock:
                    StockMovement.objects.create(product_size=s, product_name=p.name, size_label=size_label,
                                                 reason=StockMovement.Reason.INITIAL, quantity_delta=stock, stock_after=stock)
            if not p.images.exists():
                img_path = make_image(media / f"{slug}.jpg", p.category.name, name)
                with open(img_path, "rb") as f:
                    ProductImage.objects.create(product=p, image=File(f, name=f"seed/{slug}.jpg"), alt_text=name, is_primary=True, sort_order=0)
                img2 = make_image(media / f"{slug}-2.jpg", "SAFALOOM", "Detail view")
                with open(img2, "rb") as f:
                    ProductImage.objects.create(product=p, image=File(f, name=f"seed/{slug}-2.jpg"), alt_text=name + " detail", sort_order=1)

        for row in [("S", "38", "27", "17", "24"), ("M", "40", "28", "18", "25"), ("L", "42", "29", "19", "26"), ("XL", "44", "30", "20", "27")]:
            SizeGuideRow.objects.get_or_create(size=row[0], defaults={"chest": row[1], "length": row[2], "shoulder": row[3], "sleeve": row[4]})
        for q, a in [("How do I track my order?", "Use Track Order with your order number (SL-...) and the mobile number used at checkout."),
                     ("Do you offer cash on delivery?", "Yes — cash on delivery is available across Bangladesh, along with bKash/Nagad/bank options at checkout."),
                     ("Can I return or exchange?", "Logged-in customers can request a return/exchange within the window shown on our Returns policy page.")]:
            FAQ.objects.get_or_create(question=q, defaults={"answer": a})

        for name, charge, days, is_def, sort in [("Dhaka", 60, "1–2 working days", False, 1), ("Chattogram", 110, "2–4 working days", False, 2),
                                                 ("Khulna", 110, "2–4 working days", False, 3), ("Sylhet", 120, "3–5 working days", False, 4),
                                                 ("Default", 120, "3–5 working days", True, 99)]:
            DeliveryZone.objects.get_or_create(name=name, defaults={"charge": Decimal(charge), "estimated_days": days, "is_default": is_def, "sort_order": sort})

        now = timezone.now()
        Coupon.objects.get_or_create(code="WELCOME10", defaults={"coupon_type": Coupon.Type.PERCENT, "value": Decimal(10),
            "min_order_amount": Decimal(1000), "max_discount": Decimal(500), "expires_at": now + timedelta(days=90), "per_customer_limit": 1})
        PromotionCampaign.objects.get_or_create(name="FIRST100", defaults={"description": "First 100 registered customers: 15% welcome coupon + gift eligibility.",
            "discount_percent": Decimal(15), "max_discount": Decimal(1000), "max_customers": 100,
            "gift_description": "Complimentary SAFALOOM gift with first eligible order", "is_active": True, "expires_at": now + timedelta(days=180)})

        if not settings.DEBUG:
            # NEVER create known-credential accounts in production.
            self.stdout.write(self.style.WARNING(
                "DEBUG=False: skipping demo user creation. Create the owner with "
                "`python manage.py createsuperuser`, then set role=owner in Dashboard > Staff."))
        elif opts.get("no_demo_users"):
            self.stdout.write("Skipping demo users (--no-demo-users).")
        else:
            owner, created = User.objects.get_or_create(email="admin@safaloom.com", defaults={"username": "admin", "role": User.Role.OWNER})
            if created:
                owner.set_password("admin12345"); owner.is_staff = True; owner.is_superuser = True; owner.save()
                self.stdout.write(self.style.WARNING("Created owner admin@safaloom.com / admin12345 (DEBUG only) — change immediately."))
            from accounts.models import Profile
            Profile.objects.get_or_create(user=owner, defaults={"full_name": "SAFALOOM Owner"})
            cust, created = User.objects.get_or_create(email="customer@example.com", defaults={"username": "demo_customer", "role": User.Role.CUSTOMER})
            if created:
                cust.set_password("demo12345"); cust.save()
                Profile.objects.get_or_create(user=cust, defaults={"full_name": "Demo Customer", "phone": "01700000000", "district": "Dhaka"})
                self.stdout.write(self.style.WARNING("Created customer@example.com / demo12345 (DEBUG only)"))
        self.stdout.write(self.style.SUCCESS("Seed complete."))
