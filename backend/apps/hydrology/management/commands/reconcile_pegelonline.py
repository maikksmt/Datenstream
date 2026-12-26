from django.core.management.base import CommandError

from ...services import jobs
from ..import_command import ImportCommand


class Command(ImportCommand):
    help = "Fällige Zeitreihen ab ihrem Abgleichcursor mit Überlappung nachladen."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, help="höchstens so viele Zeitreihen")
        parser.add_argument(
            "--station", action="append", metavar="UUID", help="externe Stations-ID"
        )

    def handle(self, *args, limit, station, **options):
        if limit is not None and limit < 1:
            raise CommandError("--limit muss positiv sein.")
        if station:
            self.execute_import(jobs.reconcile_stations, station[:limit])
        else:
            self.execute_import(jobs.reconcile, limit=limit)
