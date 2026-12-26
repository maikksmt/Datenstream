import json

from django.core.management.base import BaseCommand

from apps.retention.services import policy


class Command(BaseCommand):
    help = (
        "Verdichtet Messwerte. Löscht nur, wenn die Richtlinie im Control Center freigegeben ist."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="nur den Löschumfang anzeigen")

    def handle(self, *args, dry_run, **options):
        run = policy.dry_run(user=None) if dry_run else policy.execute()
        self.stdout.write(json.dumps(run.report, indent=2, ensure_ascii=False, default=str))
        self.stdout.write(f"{run.get_kind_display()}: {run.get_state_display()} {run.error}")
