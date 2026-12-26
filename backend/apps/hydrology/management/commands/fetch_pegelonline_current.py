from ...services import jobs
from ..import_command import ImportCommand


class Command(ImportCommand):
    help = "Aktuelle Wasserstände aller Stationen mit einer Sammelanfrage abrufen."

    def handle(self, *args, **options):
        self.execute_import(jobs.fetch_current)
