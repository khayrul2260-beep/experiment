from django.contrib import admin
from .models import ContactMessage, FAQ, HeroSlide, NewsletterSubscriber, PromoBanner
admin.site.register(HeroSlide)
admin.site.register(PromoBanner)
admin.site.register(FAQ)
admin.site.register(ContactMessage)
admin.site.register(NewsletterSubscriber)
