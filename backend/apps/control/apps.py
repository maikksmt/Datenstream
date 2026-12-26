from django.apps import AppConfig
from django.db.models.signals import post_migrate


class ControlConfig(AppConfig):
    name = "apps.control"
    verbose_name = "Control Center"

    def ready(self):
        from . import signals  # noqa: F401
        from .roles import ensure_roles

        # Als letzte App in INSTALLED_APPS: Dann existieren alle Berechtigungen bereits.
        post_migrate.connect(ensure_roles, sender=self, dispatch_uid="control.roles")
