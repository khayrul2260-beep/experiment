"""Reusable unique-slug generation. Preserves an existing/manual slug."""
from django.utils.text import slugify


def unique_slug(model, name, *, pk=None, provided_slug="", max_length=120):
    """Return a URL-safe slug unique in `model` (excluding row `pk`).

    A non-empty `provided_slug` is slugified (manual editing) and de-duplicated;
    an empty one is derived from `name`. Duplicates get -2, -3, ... suffixes.
    """
    base = slugify(provided_slug or name)[:max_length].strip("-") or "item"
    slug = base
    n = 2
    qs = model.objects.all()
    if pk:
        qs = qs.exclude(pk=pk)
    while qs.filter(slug=slug).exists():
        suffix = f"-{n}"
        slug = base[: max_length - len(suffix)] + suffix
        n += 1
    return slug
