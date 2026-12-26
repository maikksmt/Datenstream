"""Produktion: bricht bei fehlender oder unsicherer Konfiguration beim Start ab."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import (
    ALLOWED_HOSTS,
    CONTROL_BASE_URL,
    CSRF_TRUSTED_ORIGINS,
    REST_FRAMEWORK,
    SECRET_KEY,
    STREAMING,
    YOUTUBE,
    env,
)

DEBUG = False
if env.boolean("DJANGO_DEBUG", False):
    raise ImproperlyConfigured("DJANGO_DEBUG darf in Produktion nicht aktiv sein.")
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY muss mindestens 50 Zeichen lang sein.")
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS muss konkrete Hosts nennen.")
if not CSRF_TRUSTED_ORIGINS or any(not o.startswith("https://") for o in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured("DJANGO_CSRF_TRUSTED_ORIGINS benötigt https-Origins.")

if YOUTUBE["TEST_PROVIDER"]:
    raise ImproperlyConfigured("YOUTUBE_PROVIDER=test ist in Produktion nicht erlaubt.")
if CONTROL_BASE_URL and not CONTROL_BASE_URL.startswith("https://"):
    raise ImproperlyConfigured("CONTROL_BASE_URL benötigt https.")
if len(STREAMING["RUNNER_TOKEN"]) not in (0, *range(32, 200)):
    raise ImproperlyConfigured("RUNNER_TOKEN muss mindestens 32 Zeichen lang sein.")

# Gunicorn ist nur über Caddy im internen Netz erreichbar; Caddy setzt den Header selbst.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
# Interne Dienste sprechen ohne TLS direkt mit Gunicorn; Caddy leitet /internal/ nie weiter.
SECURE_REDIRECT_EXEMPT = [r"^health/", r"^internal/", r"^api/v1/"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.integer("SECURE_HSTS_SECONDS", 3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.boolean("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": 1}
