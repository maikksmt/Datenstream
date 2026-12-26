from django.db import migrations

# Externe PEGELONLINE-UUIDs, geprüft am 2026-12-26 gegen /stations.json.
FOCUS = [
    "a6ee8177-107b-47dd-bcfd-30960ccc6e9c",  # KÖLN, Rhein
    "70272185-b2b3-4178-96b8-43bea330dcae",  # DRESDEN, Elbe
    "9f12c405-35ac-4d90-9b7b-023be355867e",  # PASSAU DONAU, Donau
    "d488c5cc-4de9-4631-8ce1-0db0e700b546",  # HAMBURG ST. PAULI, Elbe
    "1d26e504-7f9e-480a-b52c-5932be6549ab",  # KAUB, Rhein
    "ccccb57f-a2f9-4183-ae88-5710d3afaefd",  # MAGDEBURG-STROMBRÜCKE, Elbe
    "66ff3eb4-513b-478b-abd2-2f5126ea66fd",  # FRANKFURT OSTHAFEN, Main
    "6b1b5c70-a23f-46de-954d-02bdc5bf2ecc",  # PORTA, Weser
    "8675aa70-cfbc-471a-8566-dcc851f201d3",  # EISENHÜTTENSTADT, Oder
    "220ff4c6-83da-4a1b-9c13-dfee5a2a8798",  # WARNEMÜNDE, Ostsee
]


def forwards(apps, schema_editor):
    DashboardConfiguration = apps.get_model("dashboards", "DashboardConfiguration")
    DashboardConfiguration.objects.get_or_create(
        slug="pegel",
        defaults={
            "title": "Pegelmonitor",
            "description": "Aktuelle Wasserstände an Bundeswasserstraßen",
            "path": "/dashboards/pegel/",
            "focus_external_ids": FOCUS,
        },
    )


class Migration(migrations.Migration):
    dependencies = [("dashboards", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
