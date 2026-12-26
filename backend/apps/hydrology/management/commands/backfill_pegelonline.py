from django.conf import settings
from django.core.management.base import CommandError

from apps.dashboards.models import DashboardConfiguration

from ...services import jobs
from ..import_command import ImportCommand


class Command(ImportCommand):
    help = "Historische Wasserstände für ein festes Zeitfenster nachladen."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=settings.PEGELONLINE["BOOTSTRAP_HOURS"])
        parser.add_argument("--limit", type=int, help="höchstens so viele Zeitreihen")
        target = parser.add_mutually_exclusive_group()
        target.add_argument(
            "--station", action="append", metavar="UUID", help="externe Stations-ID"
        )
        target.add_argument("--focus", action="store_true", help="nur konfigurierte Fokusstationen")

    def handle(self, *args, hours, limit, station, focus, **options):
        maximum = settings.PEGELONLINE["HISTORY_LIMIT_DAYS"] * 24
        if not 1 <= hours <= maximum:
            raise CommandError(f"--hours muss zwischen 1 und {maximum} liegen.")
        if limit is not None and limit < 1:
            raise CommandError("--limit muss positiv sein.")
        if focus:
            station = []
            for ids in DashboardConfiguration.objects.filter(active=True).values_list(
                "focus_external_ids", flat=True
            ):
                station.extend(ids)
        if station is not None:
            self.execute_import(jobs.reconcile_stations, station[:limit], hours=hours)
        else:
            self.execute_import(jobs.reconcile, limit=limit, hours=hours, only_due=False)
