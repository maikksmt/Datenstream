from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.youtube.models import YouTubeConnection, YouTubeStream
from apps.youtube.services import crypto


class Command(BaseCommand):
    help = "Verschlüsselt gespeicherte Zugangsdaten neu mit dem ersten Schlüssel der Liste."

    @transaction.atomic
    def handle(self, *args, **options):
        count = 0
        try:
            for row in YouTubeConnection.objects.select_for_update():
                row.refresh_token = crypto.rotate(row.refresh_token)
                if row.access_token:
                    row.access_token = crypto.rotate(row.access_token)
                row.save(update_fields=["refresh_token", "access_token"])
                count += 1
            for row in YouTubeStream.objects.select_for_update():
                row.stream_key = crypto.rotate(row.stream_key)
                row.save(update_fields=["stream_key"])
                count += 1
        except (crypto.CannotDecrypt, crypto.KeyMissing) as exc:
            raise CommandError(f"Nichts geändert: {exc}") from exc
        self.stdout.write(f"{count} Einträge neu verschlüsselt. Der alte Schlüssel kann entfallen.")
