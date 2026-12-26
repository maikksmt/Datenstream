from django.core.management.base import BaseCommand, CommandError

from apps.core import clock

from ...services import demo
from ...services.sources import ImportsDisabled


class Command(BaseCommand):
    help = "Fiktive Demo-Daten laden (nur mit DATA_MODE=demo); ersetzt frühere Demo-Daten."

    def handle(self, *args, **options):
        try:
            count = demo.load(clock.now())
        except ImportsDisabled as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"{count} fiktive Stationen geladen.")
