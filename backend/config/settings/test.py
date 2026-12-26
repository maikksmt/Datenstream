"""Testeinstellungen: echte PostgreSQL/PostGIS-Datenbank, aber kein Redis und kein Netz."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "only-for-tests")
os.environ.setdefault("POSTGRES_DB", "datenstream")
os.environ.setdefault("POSTGRES_USER", "datenstream")
os.environ["DATA_MODE"] = "live"
os.environ["DEMO_FIXED_NOW"] = ""

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK

ALLOWED_HOSTS = ["testserver"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_BROKER_URL = "memory://"
CELERY_TASK_ALWAYS_EAGER = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"anon": "10000/min"}}
