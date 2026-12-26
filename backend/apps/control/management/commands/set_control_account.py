import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.control import roles


class Command(BaseCommand):
    help = (
        "Legt ein Konto für das Control Center mit genau einer Rolle an oder setzt Rolle und "
        "Passwort neu. Das Passwort wird abgefragt oder aus CONTROL_PASSWORD gelesen."
    )

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=list(roles.ROLES), default="Viewer")

    def handle(self, *args, username, role, **options):
        password = os.environ.get("CONTROL_PASSWORD") or getpass.getpass("Passwort: ")
        model = get_user_model()
        with transaction.atomic():
            user = model.objects.filter(username=username).first() or model(username=username)
            if user.is_superuser:
                raise CommandError("Superuser werden hier nicht verändert.")
            try:
                validate_password(password, user)
            except ValidationError as exc:
                raise CommandError(" ".join(exc.messages)) from exc
            user.set_password(password)
            user.is_active = True
            user.save()
            user.groups.set([*user.groups.exclude(name__in=roles.ROLES),
                             Group.objects.get(name=role)])  # fmt: skip
        self.stdout.write(f"{username}: Rolle {role}")
