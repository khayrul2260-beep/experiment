from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from catalog.models import Category, Product
from core.ratelimit import rate_limited

from core.safe_redirect import safe_referer

from .forms import ContactForm, NewsletterForm
from .models import FAQ, HeroSlide, PromoBanner


def home(request):
    hero_slides = list(HeroSlide.objects.filter(is_active=True))
    hero = hero_slides[0] if hero_slides else None
    categories = Category.objects.filter(is_active=True)[:6]
    base = Product.objects.filter(is_active=True).select_related("category", "brand").prefetch_related("images", "sizes")
    _recent_ids = [int(x) for x in request.session.get("recently_viewed", []) if str(x).isdigit()]
    _recent_map = {p.pk: p for p in Product.objects.filter(pk__in=_recent_ids, is_active=True).select_related("category", "brand").prefetch_related("images", "sizes")}
    recently_viewed = [_recent_map[pk] for pk in _recent_ids if pk in _recent_map][:8]
    return render(request, "core/home.html", {
        "hero": hero,
        "hero_slides": hero_slides,
        "categories": categories,
        "all_products": base.order_by("-created_at")[:10],
        "new_arrivals": base.filter(is_new_arrival=True)[:8],
        "featured": base.filter(is_featured=True)[:8],
        "best_sellers": base.filter(is_best_seller=True)[:8],
        "promo": PromoBanner.objects.filter(is_active=True).first(),
        "recently_viewed": recently_viewed,
        "compare_ids": [int(x) for x in request.session.get("compare_ids", []) if str(x).isdigit()],
        "newsletter_form": NewsletterForm(),
    })


def about(request):
    return render(request, "core/about.html", {})


def contact(request):
    if request.method == "POST":
        if rate_limited(f"contact:{request.META.get('REMOTE_ADDR','')}", 5, 600):
            messages.error(request, "Too many messages. Please try again later.")
            return redirect("core:contact")
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Thank you. Your message has been sent.")
            return redirect("core:contact")
    else:
        form = ContactForm()
    return render(request, "core/contact.html", {"form": form})


def faq(request):
    return render(request, "core/faq.html", {"faqs": FAQ.objects.filter(is_active=True)})


def policy(request, page):
    pages = {"privacy": "Privacy Policy", "terms": "Terms & Conditions", "shipping": "Shipping Policy", "returns": "Return & Exchange Policy"}
    if page not in pages:
        return redirect("core:home")
    return render(request, f"core/policy_{page}.html", {"title": pages[page]})


@require_POST
def newsletter_subscribe(request):
    form = NewsletterForm(request.POST)
    if form.is_valid():
        from .models import NewsletterSubscriber
        NewsletterSubscriber.objects.update_or_create(email=form.cleaned_data["email"].lower(), defaults={"is_active": True})
        messages.success(request, "Subscribed. Welcome to SAFALOOM.")
    else:
        messages.error(request, "Please enter a valid email address.")
    return redirect(safe_referer(request, "core:home"))


def robots_txt(request):
    lines = ["User-agent: *", "Allow: /"]
    lines.append(f"Sitemap: {request.build_absolute_uri(reverse('core:sitemap'))}")
    return HttpResponse("\n".join(lines), content_type="text/plain")


def sitemap_xml(request):
    from django.utils import timezone
    urls = [(reverse("core:home"), None), (reverse("catalog:list"), None), (reverse("core:contact"), None), (reverse("core:faq"), None),
            (reverse("orders:track"), None)]
    for c in Category.objects.filter(is_active=True):
        urls.append((reverse("catalog:list") + f"?category={c.slug}", c.created_at))
    for p in Product.objects.filter(is_active=True):
        urls.append((p.get_absolute_url(), p.updated_at))
    body = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lastmod in urls:
        abs_url = request.build_absolute_uri(loc)
        lm = f"<lastmod>{lastmod.date().isoformat()}</lastmod>" if lastmod else ""
        body.append(f"<url><loc>{abs_url}</loc>{lm}</url>")
    body.append("</urlset>")
    return HttpResponse("\n".join(body), content_type="application/xml")
