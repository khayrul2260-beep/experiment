from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django import forms
from django.views.decorators.http import require_POST

from .models import (
    HelpCenterSettings,
    HelpCategory,
    HelpArticle,
    HelpFAQ,
)

# =========================================================
# SUPPORT CENTER MANAGEMENT
# =========================================================

def support_center_dashboard(request):

    settings = HelpCenterSettings.get_settings()

    context = {
        "page_title": "Support Center",

        "settings": settings,

        "total_categories": HelpCategory.objects.count(),

        "total_articles": HelpArticle.objects.count(),

        "published_articles": HelpArticle.objects.filter(
            is_published=True
        ).count(),

        "total_faqs": HelpFAQ.objects.count(),

        "active_faqs": HelpFAQ.objects.filter(
            is_active=True
        ).count(),
    }

    return render(
        request,
        "admin_dashboard/support_dashboard.html",
        context
    )


# =========================================================
# HELP CATEGORY FORM
# =========================================================

class HelpCategoryForm(forms.ModelForm):

    class Meta:
        model = HelpCategory

        fields = [
            "title",
            "description",
            "display_order",
            "is_active",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "placeholder": "Enter category name",
            }),

            "description": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Write a short category description",
            }),

            "display_order": forms.NumberInput(attrs={
                "min": 0,
            }),
        }

class HelpArticleForm(forms.ModelForm):
    class Meta:
        model = HelpArticle
        fields = [
            "category",
            "title",
            "content",
            "display_order",
            "is_featured",
            "is_published",
        ]
        widgets = {
            "category": forms.Select(),
            "title": forms.TextInput(attrs={
                "placeholder": "Enter guide title"
            }),
            "content": forms.Textarea(attrs={
                "rows": 10,
                "placeholder": "Write the complete guide content..."
            }),
            "display_order": forms.NumberInput(attrs={
                "min": 0
            }),
        }


class HelpFAQForm(forms.ModelForm):
    class Meta:
        model = HelpFAQ
        fields = [
            "category",
            "question",
            "answer",
            "display_order",
            "is_active",
        ]
        widgets = {
            "category": forms.Select(),
            "question": forms.TextInput(attrs={
                "placeholder": "Enter FAQ question"
            }),
            "answer": forms.Textarea(attrs={
                "rows": 8,
                "placeholder": "Write the answer..."
            }),
            "display_order": forms.NumberInput(attrs={
                "min": 0
            }),
        }

# =========================================================
# HELP CATEGORY MANAGEMENT
# =========================================================

def support_categories_page(request):

    categories = HelpCategory.objects.all().order_by(
        "display_order",
        "id"
    )

    context = {
        "page_title": "Rules",
        "categories": categories,
    }

    return render(
        request,
        "admin_dashboard/support_categories.html",
        context
    )


def support_category_create(request):

    if request.method == "POST":

        form = HelpCategoryForm(request.POST)

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Help category created successfully."
            )

            return redirect("support_categories_page")

    else:

        form = HelpCategoryForm()

    context = {
        "page_title": "Add Help Category",
        "form": form,
    }

    return render(
        request,
        "admin_dashboard/support_category_form.html",
        context
    )

# =========================================================
# EDIT HELP CATEGORY
# =========================================================

def support_category_edit(request, pk):

    category = get_object_or_404(
        HelpCategory,
        pk=pk
    )

    if request.method == "POST":

        form = HelpCategoryForm(
            request.POST,
            instance=category
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Help category updated successfully."
            )

            return redirect("support_categories_page")

    else:

        form = HelpCategoryForm(
            instance=category
        )

    context = {
        "page_title": "Edit Help Category",
        "form": form,
        "category": category,
    }

    return render(
        request,
        "admin_dashboard/support_category_form.html",
        context
    )

# =========================================================
# TOGGLE HELP CATEGORY STATUS
# =========================================================

@require_POST
def support_category_toggle(request, pk):

    category = get_object_or_404(
        HelpCategory,
        pk=pk
    )

    category.is_active = not category.is_active
    category.save(update_fields=["is_active", "updated_at"])

    messages.success(
        request,
        f"'{category.title}' status updated successfully."
    )

    return redirect("support_categories_page")

# =========================================================
# DELETE HELP CATEGORY
# =========================================================

@require_POST
def support_category_delete(request, pk):

    category = get_object_or_404(
        HelpCategory,
        pk=pk
    )

    if category.articles.exists() or category.faqs.exists():

        messages.error(
            request,
            "This category cannot be deleted because it contains guides or FAQs."
        )

        return redirect("support_categories_page")

    category.delete()

    messages.success(
        request,
        "Help category deleted successfully."
    )

    return redirect("support_categories_page")

def support_articles_page(request):
    articles = HelpArticle.objects.select_related("category").all().order_by("display_order", "id")

    context = {
        "page_title": "Help Guides",
        "articles": articles,
    }

    return render(request, "admin_dashboard/support_articles.html", context)

def support_article_create(request):
    if request.method == "POST":
        form = HelpArticleForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Help guide created successfully.")
            return redirect("support_articles_page")
    else:
        form = HelpArticleForm()

    context = {
        "page_title": "Add Help Guide",
        "form": form,
    }

    return render(request, "admin_dashboard/support_article_form.html", context)

def support_article_edit(request, pk):
    article = get_object_or_404(HelpArticle, pk=pk)

    if request.method == "POST":
        form = HelpArticleForm(request.POST, instance=article)
        if form.is_valid():
            form.save()
            messages.success(request, "Help guide updated successfully.")
            return redirect("support_articles_page")
    else:
        form = HelpArticleForm(instance=article)

    context = {
        "page_title": "Edit Help Guide",
        "form": form,
        "article": article,
    }

    return render(request, "admin_dashboard/support_article_form.html", context)

@require_POST
def support_article_toggle(request, pk):
    article = get_object_or_404(HelpArticle, pk=pk)
    article.is_published = not article.is_published
    article.save(update_fields=["is_published", "updated_at"])

    messages.success(
        request,
        f"'{article.title}' publication status updated successfully."
    )

    return redirect("support_articles_page")

@require_POST
def support_article_delete(request, pk):
    article = get_object_or_404(HelpArticle, pk=pk)
    article.delete()

    messages.success(request, "Help guide deleted successfully.")

    return redirect("support_articles_page")
# =========================================================
# SUPPORT CENTER SETTINGS FORM
# =========================================================

class SupportSettingsForm(forms.ModelForm):

    class Meta:
        model = HelpCenterSettings

        fields = [
            "whatsapp_is_active",
            "whatsapp_number",
            "messenger_is_active",
            "messenger_url",
            "phone_is_active",
            "support_phone",
            "email_is_active",
            "support_email",
            "support_hours",
            "response_time",
            "is_published",
        ]


# =========================================================
# SUPPORT SETTINGS MANAGEMENT
# =========================================================

def support_settings_page(request):

    settings = HelpCenterSettings.get_settings()

    if request.method == "POST":

        form = SupportSettingsForm(
            request.POST,
            instance=settings
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Support settings updated successfully."
            )

            return redirect("support_settings_page")

    else:

        form = SupportSettingsForm(
            instance=settings
        )

    context = {
        "page_title": "Support Settings",
        "settings": settings,
        "form": form,
    }

    return render(
        request,
        "admin_dashboard/support_settings.html",
        context
    )


# ==========================================
# SUPPORT FAQ MANAGEMENT
# ==========================================

def support_faqs_page(request):
    faqs = HelpFAQ.objects.select_related("category").all().order_by("display_order", "id")

    context = {
        "page_title": "Support FAQs",
        "faqs": faqs,
    }

    return render(request, "admin_dashboard/support_faqs.html", context)


def support_faq_create(request):
    if request.method == "POST":
        form = HelpFAQForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, "FAQ added successfully.")
            return redirect("support_faqs_page")
    else:
        form = HelpFAQForm()

    context = {
        "page_title": "Add FAQ",
        "form": form,
    }

    return render(request, "admin_dashboard/support_faq_form.html", context)


def support_faq_edit(request, pk):
    faq = get_object_or_404(HelpFAQ, pk=pk)

    if request.method == "POST":
        form = HelpFAQForm(request.POST, instance=faq)

        if form.is_valid():
            form.save()
            messages.success(request, "FAQ updated successfully.")
            return redirect("support_faqs_page")
    else:
        form = HelpFAQForm(instance=faq)

    context = {
        "page_title": "Edit FAQ",
        "form": form,
        "faq": faq,
    }

    return render(request, "admin_dashboard/support_faq_form.html", context)


@require_POST
def support_faq_toggle(request, pk):
    faq = get_object_or_404(HelpFAQ, pk=pk)
    faq.is_active = not faq.is_active
    faq.save(update_fields=["is_active", "updated_at"])

    messages.success(request, "FAQ status updated successfully.")
    return redirect("support_faqs_page")


@require_POST
def support_faq_delete(request, pk):
    faq = get_object_or_404(HelpFAQ, pk=pk)
    faq.delete()

    messages.success(request, "FAQ deleted successfully.")
    return redirect("support_faqs_page")
