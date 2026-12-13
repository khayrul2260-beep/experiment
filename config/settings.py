"""SAFALOOM settings. Secrets only from environment (see .env.example)."""
import os
from pathlib import Path

from decouple import config as env_config
from dj_database_url import parse as db_parse

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = env_config("SECRET_KEY", default="dev-only-change-me-in-production")
DEBUG = env_config("DEBUG", default=True, cast=bool)
ALLOWED_HOSTS = [h.strip() for h in env_config("ALLOWED_HOSTS", default="localhost,127.0.0.1,safaloom.com,.safaloom.com").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env_config("CSRF_TRUSTED_ORIGINS", default="https://safaloom.com").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "core", "accounts", "catalog", "cart", "orders", "promotions", "inventory",
    "reviews", "returns", "store_settings", "dashboard",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "core.context_processors.site_settings",
        "core.context_processors.cart_counts",
        "core.context_processors.nav_categories",
        "core.context_processors.notification_count",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

_DEV_SECRET_KEY = "dev-only-change-me-in-production"
if not DEBUG and (not SECRET_KEY or SECRET_KEY == _DEV_SECRET_KEY):
    raise RuntimeError(
        "SECRET_KEY must be set to a strong value via the environment when DEBUG=False. "
        "Refusing to start with the development default secret."
    )

DATABASES = {"default": db_parse(env_config("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"), conn_max_age=60)}
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "core:home"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    # Behind an HTTPS-terminating reverse proxy / load balancer:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

EMAIL_BACKEND = env_config("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env_config("EMAIL_HOST", default="")
DEFAULT_FROM_EMAIL = env_config("DEFAULT_FROM_EMAIL", default="SAFALOOM <no-reply@safaloom.com>")
EMAIL_VERIFICATION = env_config("EMAIL_VERIFICATION", default=False, cast=bool)

# Optional Google OAuth — unset by default, never hardcode credentials.
GOOGLE_CLIENT_ID = env_config("GOOGLE_CLIENT_ID", default="")
GOOGLE_CLIENT_SECRET = env_config("GOOGLE_CLIENT_SECRET", default="")
GOOGLE_OAUTH_REDIRECT_URI = env_config("GOOGLE_OAUTH_REDIRECT_URI", default="http://127.0.0.1:8000/accounts/google/callback/")

# Rate limiting relies on this cache. Production MUST use a shared backend:
#  - REDIS_URL=redis://...          -> Redis (recommended, install `redis`)
#  - DEBUG=False without REDIS_URL  -> database cache (run `manage.py createcachetable`)
#  - DEBUG=True (local dev only)    -> per-process LocMem
_REDIS_URL = env_config("REDIS_URL", default="")
if _REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": _REDIS_URL}}
elif not DEBUG:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "safaloom_cache"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
