from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("faq/", views.faq, name="faq"),
    path("privacy/", lambda r: views.policy(r, "privacy"), name="privacy"),
    path("terms/", lambda r: views.policy(r, "terms"), name="terms"),
    path("shipping-policy/", lambda r: views.policy(r, "shipping"), name="shipping"),
    path("returns-policy/", lambda r: views.policy(r, "returns"), name="returns_policy"),
    path("newsletter/", views.newsletter_subscribe, name="newsletter"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("sitemap.xml", views.sitemap_xml, name="sitemap"),
]
