from django.db import migrations

SOURCES = [
    {
        "slug": "pegelonline",
        "name": "PEGELONLINE",
        "base_url": "https://pegelonline.wsv.de/webservices/rest-api/v2",
        "documentation_url": "https://pegelonline.wsv.de/webservice/dokuRestapi",
        "license_name": "DL-DE-Zero-2.0",
        "license_url": "https://www.govdata.de/dl-de/zero-2-0",
        "attribution": "Wasserstraßen- und Schifffahrtsverwaltung des Bundes (WSV), PEGELONLINE",
        "is_demo": False,
    },
    {
        "slug": "demo",
        "name": "Demo-Daten (fiktiv)",
        "attribution": "Fiktive Beispieldaten, keine Messungen",
        "enabled": False,
        "is_demo": True,
    },
]


def forwards(apps, schema_editor):
    DataSource = apps.get_model("datasources", "DataSource")
    for values in SOURCES:
        DataSource.objects.get_or_create(slug=values["slug"], defaults=values)


class Migration(migrations.Migration):
    dependencies = [("datasources", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
