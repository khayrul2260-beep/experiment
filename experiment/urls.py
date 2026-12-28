"""
URL configuration for experiment project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static



def owner_only_admin_permission(request):
    user = request.user

    return (
        user.is_authenticated
        and user.is_active
        and user.is_staff
        and user.is_superuser
    )

admin.site.has_permission = owner_only_admin_permission

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('experiment1.urls')),
    path('admin_dashboard/', include('admin_dashboard.urls')),
    path('auth/', include('social_django.urls', namespace='social')),
    path('account/', include('account.urls')),
]


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )

handler400 = "experiment.error_views.bad_request"
handler403 = "experiment.error_views.permission_denied"
handler404 = "experiment.error_views.page_not_found"
handler500 = "experiment.error_views.server_error"
