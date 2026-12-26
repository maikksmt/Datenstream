"""Gemeinsame Einstellungen. Umgebungsspezifisches steht in local/test/production."""

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.utils.dateparse import parse_datetime

from config import env

BASE_DIR = Path(__file__).resolve().parent.parent.parent
VERSION = "0.1.0"

SECRET_KEY = env.text("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env.words("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env.words("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.core",
    "apps.datasources",
    "apps.hydrology",
    "apps.dashboards",
]

MIDDLEWARE = [
    "apps.core.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env.text("POSTGRES_DB"),
        "USER": env.text("POSTGRES_USER"),
        "PASSWORD": env.text("POSTGRES_PASSWORD"),
        "HOST": env.text("POSTGRES_HOST", "db"),
        "PORT": env.text("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": 5},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

LANGUAGE_CODE = "de"
TIME_ZONE = env.text("APP_TIME_ZONE", "Europe/Berlin")  # nur Anzeige; gespeichert wird UTC
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Datenmodus -----------------------------------------------------------------
# "demo" zeigt ausschließlich die Quelle "demo"; Live-Importe sind dort gesperrt.
DATA_MODE = env.choice("DATA_MODE", "live", {"live", "demo"})
DEMO_FIXED_NOW = None
if _fixed := env.text("DEMO_FIXED_NOW", ""):
    DEMO_FIXED_NOW = parse_datetime(_fixed)
    if DEMO_FIXED_NOW is None or DEMO_FIXED_NOW.tzinfo is None:
        raise ImproperlyConfigured("DEMO_FIXED_NOW benötigt ISO-8601 mit Zeitzonenoffset.")
    if DATA_MODE != "demo":
        raise ImproperlyConfigured("DEMO_FIXED_NOW ist nur mit DATA_MODE=demo erlaubt.")

# --- PEGELONLINE ----------------------------------------------------------------
PEGELONLINE = {
    "BASE_URL": env.text(
        "PEGELONLINE_BASE_URL", "https://pegelonline.wsv.de/webservices/rest-api/v2"
    ),
    "ENABLED": env.boolean("PEGELONLINE_ENABLED", True),
    "CURRENT_INTERVAL": env.integer("PEGELONLINE_CURRENT_INTERVAL_SECONDS", 300, minimum=60),
    "METADATA_INTERVAL": env.integer("PEGELONLINE_METADATA_INTERVAL_SECONDS", 86400, minimum=3600),
    "RECONCILE_INTERVAL": env.integer("PEGELONLINE_RECONCILE_INTERVAL_SECONDS", 3600, minimum=600),
    "BOOTSTRAP_HOURS": env.integer("PEGELONLINE_BOOTSTRAP_HOURS", 48, minimum=1, maximum=720),
    "OVERLAP_HOURS": env.integer("PEGELONLINE_OVERLAP_HOURS", 24, minimum=24, maximum=168),
    "HISTORY_LIMIT_DAYS": env.integer("PEGELONLINE_HISTORY_LIMIT_DAYS", 30, minimum=1, maximum=30),
    "REQUESTS_PER_MINUTE": env.integer(
        "PEGELONLINE_REQUESTS_PER_MINUTE", 30, minimum=1, maximum=30
    ),
    "MAX_CONCURRENCY": env.integer("PEGELONLINE_MAX_CONCURRENCY", 2, minimum=1, maximum=2),
    "CONNECT_TIMEOUT": env.integer("PEGELONLINE_HTTP_CONNECT_TIMEOUT_SECONDS", 5, minimum=1),
    "READ_TIMEOUT": env.integer("PEGELONLINE_HTTP_READ_TIMEOUT_SECONDS", 30, minimum=1),
    "MAX_RETRIES": env.integer("PEGELONLINE_MAX_RETRIES", 3, maximum=3),
}
FRESHNESS_MINUTES_FALLBACK = env.integer("FRESHNESS_MINUTES_FALLBACK", 60, minimum=1)
FUTURE_TOLERANCE_MINUTES = 5
DASHBOARD_REFRESH_SECONDS = env.integer("DASHBOARD_REFRESH_SECONDS", 30, minimum=5)

# --- Cache und Jobs -------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "apps.core.cache.ResilientRedisCache",
        "LOCATION": env.text("CACHE_URL", "redis://redis:6379/1"),
        "KEY_PREFIX": f"datenstream:{DATA_MODE}",
        "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 1},
    }
}
CELERY_BROKER_URL = env.text("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_SOFT_TIME_LIMIT = 900
CELERY_TASK_TIME_LIMIT = 960
CELERY_TIMEZONE = "UTC"
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BEAT_SCHEDULE = {
    # Ein einziger Takt; welche Importe fällig sind, entscheidet der Datenbankzustand.
    "hydrology-tick": {
        "task": "apps.hydrology.tasks.tick",
        "schedule": 60.0,
        "options": {"expires": 55},
    }
}

# --- API ------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.ReadOnly"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": env.text("API_THROTTLE_RATE", "240/min")},
    "EXCEPTION_HANDLER": "apps.core.errors.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "NUM_PROXIES": 0,
    "COERCE_DECIMAL_TO_STRING": True,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Datenstream API",
    "DESCRIPTION": (
        "Lesende API für Wasserstände der Bundeswasserstraßen (Quelle: PEGELONLINE, WSV). "
        "Ungeprüfte Rohdaten. Keine amtliche Hochwasserwarnung."
    ),
    "VERSION": VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "ENUM_NAME_OVERRIDES": {},
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env.text("LOG_LEVEL", "INFO")},
    # httpx protokolliert sonst jede einzelne Quellabfrage auf INFO.
    "loggers": {"httpx": {"level": "WARNING"}},
}
