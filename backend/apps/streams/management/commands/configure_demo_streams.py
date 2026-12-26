from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ...models import StreamProfile
from ...services import configuration


class Command(BaseCommand):
    help = (
        "Richtet das zweite Startprofil auf ein fiktives Demo-Gewässer aus (nur DATA_MODE=demo). "
        "Bereits geänderte Profile bleiben unberührt."
    )

    def handle(self, *args, **options):
        if settings.DATA_MODE != "demo":
            raise CommandError("Nur mit DATA_MODE=demo erlaubt.")
        profile = StreamProfile.objects.filter(slug="pegel-rhein", revision=1).first()
        if profile is None:
            return
        overrides = configuration.overrides(profile)
        overrides["module"] = overrides["module"] | {"waters": ["Demofluss West"]}
        overrides["display"] = overrides["display"] | {"title": "Pegelmonitor Demofluss West"}
        configuration.save(
            profile, overrides, user=None, note="Demo: fiktives Gewässer statt Rhein"
        )
        self.stdout.write("Zweites Profil zeigt den fiktiven Demofluss West.")
