from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from catalog.slugs import unique_slug
from reviews.models import Review

User = get_user_model()


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tees = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.shirts = Category.objects.create(name="Shirts", slug="shirts")
        cls.cheap = Product.objects.create(name="Cheap Tee", slug="cheap-tee", category=cls.tees, price=Decimal("300"), is_new_arrival=True)
        cls.pricey = Product.objects.create(name="Pricey Shirt", slug="pricey-shirt", category=cls.shirts, price=Decimal("900"))
        ProductSize.objects.create(product=cls.cheap, size="M", stock=4)
        cls.user = User.objects.create_user(username="r", email="r@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="r2", email="r2@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()

    def test_category_filter(self):
        r = self.client.get(reverse("catalog:list"), {"category": "shirts"})
        self.assertContains(r, "Pricey Shirt")
        self.assertNotContains(r, "Cheap Tee")

    def test_sort_price_low_first(self):
        r = self.client.get(reverse("catalog:list"), {"sort": "price_low"})
        content = r.content.decode()
        self.assertLess(content.index("Cheap Tee"), content.index("Pricey Shirt"))

    def test_search_by_sku_and_name(self):
        self.cheap.sku = "SKU-TEE-1"
        self.cheap.save(update_fields=["sku"])
        self.assertContains(self.client.get(reverse("catalog:list"), {"q": "SKU-TEE-1"}), "Cheap Tee")
        self.assertNotContains(self.client.get(reverse("catalog:list"), {"q": "SKU-TEE-1"}), "Pricey Shirt")

    def test_inactive_product_404_and_hidden_from_list(self):
        self.cheap.is_active = False
        self.cheap.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.cheap.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("catalog:list")), "Cheap Tee")

    def test_quick_view_json(self):
        r = self.client.get(reverse("catalog:quick_view", args=[self.pricey.pk]))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["name"], "Pricey Shirt")
        self.assertIn("Add to Cart", data["html"])

    def test_review_duplicate_blocked(self):
        self.client.force_login(self.user)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 4, "body": "Nice"})
        self.client.post(self.cheap.get_absolute_url(), {"rating": 5, "body": "Second attempt"})
        self.assertEqual(Review.objects.filter(product=self.cheap, user=self.user).count(), 1)

    def test_review_invalid_rating_rejected(self):
        self.client.force_login(self.user)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 9, "body": "Too high"})
        self.assertEqual(Review.objects.count(), 0)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 3, "body": ""})
        self.assertEqual(Review.objects.count(), 0)

    def test_pagination(self):
        for i in range(15):
            Product.objects.create(name=f"Extra {i}", slug=f"extra-{i}", category=self.tees, price=Decimal("100"))
        r = self.client.get(reverse("catalog:list"))
        self.assertTrue(r.context["page_obj"].has_next())
        r2 = self.client.get(reverse("catalog:list"), {"page": 2})
        self.assertEqual(r2.context["page_obj"].number, 2)


# -------------------- Product & Category Slug Tests (Requirement 4) --------------------


class ProductCategorySlugTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="sluguser", email="slug@example.com", password="TestPass123!")

    def test_product_auto_slug_generation(self):
        """Product created without a slug gets one auto-generated from its name."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Premium Oversized Black T-Shirt", category=cat, price=Decimal("1500"))
        self.assertEqual(p.slug, "premium-oversized-black-t-shirt")
        self.assertTrue(Product.objects.filter(slug="premium-oversized-black-t-shirt").exists())

    def test_category_auto_slug_generation(self):
        """Category created without a slug gets one auto-generated from its name."""
        c = Category.objects.create(name="Men's T-Shirts")
        self.assertEqual(c.slug, "mens-t-shirts")

    def test_product_slug_from_name_conversion(self):
        """Special characters and whitespace are normalized into a clean slug."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="  Premium   Oversized   Black   T-Shirt  !!!", category=cat, price=Decimal("1500"))
        self.assertEqual(p.slug, "premium-oversized-black-t-shirt")

    def test_category_slug_from_name_conversion(self):
        """Category names convert to clean, readable slugs."""
        c = Category.objects.create(name="Premium Punjabi Collection")
        self.assertEqual(c.slug, "premium-punjabi-collection")

    def test_duplicate_product_names_get_unique_slugs(self):
        """Duplicate product names get -2, -3, ... suffixes."""
        cat = Category.objects.create(name="Wear")
        p1 = Product.objects.create(name="Premium Tee", category=cat, price=Decimal("1000"))
        p2 = Product.objects.create(name="Premium Tee", category=cat, price=Decimal("1100"))
        p3 = Product.objects.create(name="Premium Tee", category=cat, price=Decimal("1200"))
        self.assertEqual(p1.slug, "premium-tee")
        self.assertEqual(p2.slug, "premium-tee-2")
        self.assertEqual(p3.slug, "premium-tee-3")

    def test_duplicate_category_names_get_unique_slugs(self):
        """Duplicate category names get -2, -3, ... suffixes."""
        c1 = Category.objects.create(name="Formal Shirts")
        c2 = Category.objects.create(name="Formal Shirts!")
        self.assertEqual(c1.slug, "formal-shirts")
        self.assertNotEqual(c2.slug, c1.slug)

    def test_existing_slug_preserved_on_unrelated_update(self):
        """Saving a product without changing its name preserves the existing slug."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Premium Tee", slug="custom-slug", category=cat, price=Decimal("1000"))
        slug_before = p.slug
        p.price = Decimal("2000")
        p.save()
        self.assertEqual(p.slug, slug_before)

    def test_product_name_change_preserves_slug(self):
        """Changing a product name does not overwrite an existing valid slug."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Old Name", slug="old-slug", category=cat, price=Decimal("1000"))
        p.name = "New Name"
        p.save()
        self.assertEqual(p.slug, "old-slug")

    def test_category_name_change_preserves_slug(self):
        """Changing a category name does not overwrite an existing valid slug."""
        c = Category.objects.create(name="Old Name", slug="old-slug")
        c.name = "New Name"
        c.save()
        self.assertEqual(c.slug, "old-slug")

    def test_empty_or_special_character_name_handled_safely(self):
        """Names that slugify to empty fall back to a safe default; special chars removed."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="@#$%", category=cat, price=Decimal("1000"))
        self.assertTrue(p.slug)
        self.assertNotEqual(p.slug, "")
        self.assertEqual(Product.objects.filter(slug=p.slug).count(), 1)

    def test_manual_slug_slugified_and_unique(self):
        """A manually supplied slug is slugified and de-duplicated against existing slugs."""
        cat = Category.objects.create(name="Wear")
        Product.objects.create(name="Other", slug="my-slug", category=cat, price=Decimal("1000"))
        p = Product.objects.create(name="My Slug!!", slug="My Slug!!", category=cat, price=Decimal("1100"))
        self.assertEqual(p.slug, "my-slug-2")

    def test_unicode_product_name_handled_safely(self):
        """Unicode / Bengali product names produce a usable ASCII slug."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="পাঞ্জাবি 컬렉শন", category=cat, price=Decimal("2000"))
        self.assertTrue(p.slug)
        self.assertTrue(all(ord(ch) < 128 for ch in p.slug))

    def test_valid_product_slug_resolves_to_correct_product(self):
        """A valid product slug resolves to the correct product detail page."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Unique Product", category=cat, price=Decimal("999"))
        r = self.client.get(reverse("catalog:detail", kwargs={"slug": p.slug}))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Unique Product")

    def test_valid_category_slug_filters_products(self):
        """A valid category slug filters the product list correctly."""
        cat = Category.objects.create(name="Kids Wear")
        Product.objects.create(name="Kids Tee", category=cat, price=Decimal("500"))
        other_cat = Category.objects.create(name="Mens Wear")
        Product.objects.create(name="Mens Tee", category=other_cat, price=Decimal("600"))
        r = self.client.get(reverse("catalog:list"), {"category": cat.slug})
        self.assertContains(r, "Kids Tee")
        self.assertNotContains(r, "Mens Tee")

    def test_invalid_slug_returns_404(self):
        """An invalid product slug returns a 404."""
        r = self.client.get(reverse("catalog:detail", kwargs={"slug": "does-not-exist"}))
        self.assertEqual(r.status_code, 404)

    def test_inactive_product_not_accessible_by_slug(self):
        """Inactive products return 404 even with a valid slug."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Inactive Tee", category=cat, price=Decimal("100"), is_active=False)
        r = self.client.get(reverse("catalog:detail", kwargs={"slug": p.slug}))
        self.assertEqual(r.status_code, 404)

    def test_seo_metadata_on_product_detail(self):
        """Product detail page renders SEO title, meta description, canonical URL, and structured data."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(
            name="SEO Tee", slug="seo-tee", category=cat, price=Decimal("1000"),
            meta_title="SEO Tee — Custom Title", meta_description="A custom meta description.",
            short_description="Short description here.",
        )
        r = self.client.get(reverse("catalog:detail", kwargs={"slug": p.slug}))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode(errors="ignore")
        self.assertIn("SEO Tee — Custom Title", html)
        self.assertIn("A custom meta description.", html)
        self.assertIn(f'href="http://testserver/shop/product/seo-tee/"', html)  # canonical
        self.assertIn('"@type":"Product"', html)

    def test_seo_metadata_falls_back_to_product_name(self):
        """When no custom SEO fields are set, title/description fall back to product name/short_description."""
        cat = Category.objects.create(name="Wear")
        p = Product.objects.create(name="Plain Tee", slug="plain-tee", category=cat, price=Decimal("1000"), short_description="Plain tee short desc.")
        r = self.client.get(reverse("catalog:detail", kwargs={"slug": p.slug}))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode(errors="ignore")
        self.assertIn("Plain Tee", html)
        self.assertIn("Plain tee short desc.", html)

    def test_sitemap_uses_canonical_slug_urls(self):
        """Sitemap includes product and category URLs built from slugs."""
        cat = Category.objects.create(name="Sitemap Cat")
        p = Product.objects.create(name="Sitemap Tee", category=cat, price=Decimal("1000"))
        r = self.client.get(reverse("core:sitemap"))
        self.assertEqual(r.status_code, 200)
        xml = r.content.decode(errors="ignore")
        self.assertIn(reverse("catalog:detail", kwargs={"slug": p.slug}), xml)
        self.assertIn(f"?category={cat.slug}", xml)

    def test_data_migration_is_idempotent(self):
        """Re-saving records with existing valid slugs does not change them (same logic as the backfill migration)."""
        cat = Category.objects.create(name="Mig Cat", slug="mig-cat")
        p = Product.objects.create(name="Mig Tee", slug="mig-tee", category=cat, price=Decimal("1000"))
        cat_slug_before = cat.slug
        prod_slug_before = p.slug
        # Simulate the migration's backfill logic: re-generate slug with provided_slug preserved.
        cat.slug = unique_slug(Category, cat.name, pk=cat.pk, provided_slug=cat.slug or "", max_length=120)
        cat.save(update_fields=["slug"])
        p.slug = unique_slug(Product, p.name, pk=p.pk, provided_slug=p.slug or "", max_length=220)
        p.save(update_fields=["slug"])
        cat.refresh_from_db()
        p.refresh_from_db()
        self.assertEqual(cat.slug, cat_slug_before)
        self.assertEqual(p.slug, prod_slug_before)

    def test_concurrent_duplicate_creation_protected_by_unique_constraint(self):
        """Database-level unique constraint prevents duplicate slugs."""
        cat = Category.objects.create(name="Wear")
        Product.objects.create(name="Concurrent Tee", slug="concurrent-tee", category=cat, price=Decimal("1000"))
        from django.db import IntegrityError, transaction
        try:
            with transaction.atomic():
                Product.objects.create(name="Concurrent Tee", slug="concurrent-tee", category=cat, price=Decimal("1100"))
        except IntegrityError:
            pass
        # The second product must not have the duplicate slug
        self.assertEqual(Product.objects.filter(slug="concurrent-tee").count(), 1)
