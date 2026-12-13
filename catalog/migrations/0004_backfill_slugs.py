# Backfill product and category slugs for any existing records that lack one.
# Additive and reversible: generates slugs from names using the project's
# unique_slug() utility, preserves existing non-empty slugs, and de-duplicates
# with -2, -3, ... suffixes. Reverse is a no-op (cannot know prior empty state).

from django.db import migrations

from catalog.slugs import unique_slug


def backfill_slugs(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    Product = apps.get_model("catalog", "Product")

    # Backfill categories: preserve existing non-empty slugs, generate for blanks.
    for cat in Category.objects.all():
        if not cat.slug:
            cat.slug = unique_slug(Category, cat.name, pk=cat.pk, provided_slug="", max_length=120)
            cat.save(update_fields=["slug"])

    # Backfill products: preserve existing non-empty slugs, generate for blanks.
    for prod in Product.objects.all():
        if not prod.slug:
            prod.slug = unique_slug(Product, prod.name, pk=prod.pk, provided_slug="", max_length=220)
            prod.save(update_fields=["slug"])


def noop_reverse(apps, schema_editor):
    # Cannot restore an unknown prior empty-slug state without data loss.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0003_brand_remove_productsize_uniq_product_size_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_slugs, noop_reverse),
    ]
