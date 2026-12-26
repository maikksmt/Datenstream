"""Zwei eigenständige Startprofile: das bisherige Dashboard und ein Rheinausschnitt."""

import uuid

from django.db import migrations

# Fest, damit Verweise auf die Startprofile in jeder Installation gleich lauten.
GERMANY = uuid.UUID("5d8f0a52-6c0b-4c55-9d5b-0b6c5a5d0001")
RHINE = uuid.UUID("5d8f0a52-6c0b-4c55-9d5b-0b6c5a5d0002")


def create(apps, schema_editor):
    Profile = apps.get_model("streams", "StreamProfile")
    Revision = apps.get_model("streams", "ConfigurationRevision")
    if Profile.objects.exists():
        return
    # Bisher im Django-Admin gepflegte Einstellungen gelten weiter.
    existing = apps.get_model("dashboards", "DashboardConfiguration").objects.filter(
        slug="pegel"
    ).first()
    module = {}
    if existing:
        module = {
            "focus_ids": existing.focus_external_ids,
            "focus_seconds": existing.focus_seconds,
            "ranking_size": existing.ranking_size,
        }
    rows = [
        (
            GERMANY, "pegel-deutschland", "Pegel Deutschland",
            "Alle PEGELONLINE-Wasserstände mit bundesweiter Karte.",
            {
                "module": module,
                "broadcast": {"title": "Pegelmonitor Deutschland live"},
            },
        ),
        (
            RHINE, "pegel-rhein", "Pegel Rhein",
            "Wasserstände am Rhein mit eigenem Kartenausschnitt.",
            {
                "display": {"title": "Pegelmonitor Rhein", "layout": "map_right"},
                "module": {"waters": ["RHEIN"], "bounds": [5.8, 47.4, 9.8, 52.0]},
                "broadcast": {"title": "Pegelmonitor Rhein live"},
            },
        ),
    ]
    for key, slug, name, description, overrides in rows:
        profile = Profile.objects.create(
            id=key, slug=slug, name=name, description=description, module="pegelonline"
        )
        Revision.objects.create(
            profile=profile, number=1, overrides=overrides, note="Startkonfiguration"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("streams", "0001_initial"),
        ("dashboards", "0002_seed_pegel"),
    ]

    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
