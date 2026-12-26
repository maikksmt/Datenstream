from django.core.management.base import BaseCommand, CommandError

from apps.datasources.models import ImportRun
from apps.datasources.services.locks import LockHeld

from ..services.sources import ImportsDisabled


class ImportCommand(BaseCommand):
    """Exitcodes: 0 erfolgreich oder teilweise, 1 fehlgeschlagen/gesperrt, 3 läuft bereits."""

    def execute_import(self, function, *args, **kwargs):
        try:
            run = function(*args, **kwargs)
        except LockHeld as exc:
            raise CommandError("Dieser Import läuft bereits.", returncode=3) from exc
        except ImportsDisabled as exc:
            raise CommandError(str(exc)) from exc
        counts = ", ".join(f"{key}={value}" for key, value in run.counts.items()) or "keine"
        self.stdout.write(f"{run.get_job_display()}: {run.get_status_display()} ({counts})")
        for error in run.errors[:10]:
            self.stderr.write(f"  {error['subject']}: {error['message']}")
        if run.error_count > 10:
            self.stderr.write(f"  … insgesamt {run.error_count} Fehler, siehe Admin.")
        if run.status == ImportRun.Status.FAILED:
            raise CommandError("Import fehlgeschlagen.")
