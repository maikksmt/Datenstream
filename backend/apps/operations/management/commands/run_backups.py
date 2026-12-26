import signal
import threading
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, close_old_connections

from ...models import BackupRun
from ...services import backup


class Command(BaseCommand):
    help = "Tägliche und angeforderte Sicherungen ausführen. Dienst des Containers backup."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="sofort eine Sicherung, dann Ende")
        parser.add_argument(
            "--verify", action="store_true", help="mit --once: Restore-Probe in jedem Fall"
        )

    def handle(self, *args, once, verify, **options):
        if once:
            row = backup.run_now(verify=verify)
            if row.state != BackupRun.State.SUCCEEDED:
                raise CommandError(row.error)
            self.stdout.write(
                f"{row.file}, {row.size_bytes} Byte, extern: {bool(row.external_at)}, "
                f"Restore geprüft: {bool(row.verified_at)}"
            )
            return
        stop = threading.Event()
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, lambda *_: stop.set())
        alive = Path("/tmp/backup-alive")  # noqa: S108 - Lebenszeichen im eigenen Container
        self.stdout.write(f"Sicherung täglich um {settings.BACKUP['TIME']} Uhr")
        while not stop.is_set():
            alive.touch()
            close_old_connections()
            try:
                backup.step()
            except OperationalError:
                self.stderr.write("Datenbank nicht erreichbar, neuer Versuch folgt.")
            stop.wait(20)
