from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from apps.core import clock

from ...services import status
from ...services.states import quality, water_level_series


class Command(BaseCommand):
    help = "Datenalter und Importzustand prüfen. Exitcode 1, wenn Handlungsbedarf besteht."

    def add_arguments(self, parser):
        parser.add_argument(
            "--min-fresh-percent",
            type=int,
            default=50,
            help="Mindestanteil frischer Reihen (Standard 50)",
        )

    def handle(self, *args, min_fresh_percent, **options):
        now = clock.now()
        rows = list(water_level_series(now))
        freshness = Counter(row.freshness for row in rows)
        disturbed = sum(quality(row) == "disturbed" for row in rows)
        jobs, coverage = status.job_states(now), status.history_coverage(now)
        self.stdout.write(
            f"W-Reihen: {len(rows)}, frisch {freshness['fresh']}, alt {freshness['stale']}, "
            f"unbekannt {freshness['unknown']}, gestört {disturbed}"
        )
        for name, job in jobs.items():
            self.stdout.write(f"{name}: {job['state']}, letzter Erfolg {job['last_success_at']}")
        self.stdout.write(f"Historie: {coverage['ready']} von {coverage['expected']} Reihen")

        problems = [name for name, job in jobs.items() if job["state"] != "ok"]
        if problems:
            raise CommandError(f"Importe nicht in Ordnung: {', '.join(problems)}")
        if not rows or freshness["fresh"] * 100 < min_fresh_percent * len(rows):
            raise CommandError("Zu wenige frische Messwerte.")
