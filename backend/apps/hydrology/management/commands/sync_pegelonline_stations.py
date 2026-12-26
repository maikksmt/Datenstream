from ...services import jobs
from ..import_command import ImportCommand


class Command(ImportCommand):
    help = "Stationskatalog, Zeitreihen und Referenzwerte von PEGELONLINE übernehmen."

    def handle(self, *args, **options):
        self.execute_import(jobs.sync_catalog)
