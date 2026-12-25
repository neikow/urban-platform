from .base import *
import os
from dotenv import load_dotenv
from .base import INSTALLED_APPS as INSTALLED_APPS_BASE, MIDDLEWARE as MIDDLEWARE_BASE

load_dotenv()

DEBUG = True

INSTALLED_APPS = INSTALLED_APPS_BASE + [
    "django_browser_reload",
]

MIDDLEWARE = MIDDLEWARE_BASE + [
    "django_browser_reload.middleware.BrowserReloadMiddleware",
]

SECRET_KEY = os.environ["SECRET_KEY"]

ALLOWED_HOSTS = ["*"]

# Behind an HTTPS proxy, forms fail the CSRF origin check unless Django knows the
# request was HTTPS.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# "or": .env.example sets it to an empty string.
REDIS_URL = os.environ.get("REDIS_URL") or "redis://localhost:6379/0"

# Separate Redis DB for the content fragment cache: it is flushed wholesale on
# every page publish, so it must not share a DB with sessions (the default).
CONTENT_CACHE_URL = os.environ.get("CONTENT_CACHE_URL") or REDIS_URL.rsplit("/", 1)[0] + "/1"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    },
    "content": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": CONTENT_CACHE_URL,
    },
}

SESSION_ENGINE = "django.contrib.sessions.backends.cache"
SESSION_CACHE_ALIAS = "default"

# Set by `scripts/dev.py --no-redis`.
if os.environ.get("DEV_WITHOUT_REDIS"):
    CACHES = {
        alias: {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": alias}
        for alias in ("default", "content")
    }
    # In memory, every reload of the server would log you out.
    SESSION_ENGINE = "django.contrib.sessions.backends.db"

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", REDIS_URL)
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Use console email service in development
EMAIL_SERVICE_BACKEND = "console"
