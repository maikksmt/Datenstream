from django.core.cache import cache
from django.db import transaction

SNAPSHOT_KEY = "hydrology:snapshot"


def invalidate() -> None:
    """Erst nach Commit, damit kein alter Stand erneut zwischengespeichert wird."""
    transaction.on_commit(lambda: cache.delete(SNAPSHOT_KEY))
