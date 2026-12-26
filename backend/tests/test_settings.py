"""Produktionssettings brechen bei unsicherer Konfiguration ab."""

import os
import subprocess
import sys

import pytest

GOOD = {
    "DJANGO_SETTINGS_MODULE": "config.settings.production",
    "DJANGO_SECRET_KEY": "k9" * 16 + "Zx7-qW3_" * 4,
    "DJANGO_ALLOWED_HOSTS": "pegel.example",
    "DJANGO_CSRF_TRUSTED_ORIGINS": "https://pegel.example",
    "DJANGO_DEBUG": "false",
    "POSTGRES_DB": "x",
    "POSTGRES_USER": "x",
    "POSTGRES_PASSWORD": "x",
}


def check(**changes):
    env = {"PATH": os.environ["PATH"], **GOOD, **changes}
    return subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "ERROR"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_production_settings_pass():
    result = check()
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "changes",
    [
        {"DJANGO_SECRET_KEY": ""},
        {"DJANGO_SECRET_KEY": "kurz"},
        {"DJANGO_ALLOWED_HOSTS": "*"},
        {"DJANGO_CSRF_TRUSTED_ORIGINS": "http://pegel.example"},
        {"DJANGO_DEBUG": "true"},
        {"POSTGRES_PASSWORD": ""},
        {"DATA_MODE": "irgendwas"},
        {"DEMO_FIXED_NOW": "2026-01-01T00:00:00Z"},
    ],
)
def test_unsafe_production_settings_fail(changes):
    result = check(**changes)
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
