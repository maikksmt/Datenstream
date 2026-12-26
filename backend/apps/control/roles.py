"""Drei Rollen als Django-Gruppen. Eine Gruppe wird nur beim Anlegen befüllt."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

VIEW = "control.access_control"
AUDIT = "control.read_audit"
CONFIGURE = "streams.configure_profile"
OPERATE = "streams.operate_local"
BROADCAST = "streams.broadcast"
SOURCES = "datasources.operate_source"
RETENTION = "retention.manage_retention"
YOUTUBE = "youtube.manage_youtube"

VIEWER = [VIEW]
OPERATOR = [*VIEWER, CONFIGURE, OPERATE, BROADCAST, SOURCES]
ADMINISTRATOR = [*OPERATOR, AUDIT, RETENTION, YOUTUBE]
ROLES = {"Viewer": VIEWER, "Operator": OPERATOR, "Administrator": ADMINISTRATOR}
ALL = ADMINISTRATOR
# Bewusst ohne diese Rechte in einer Rolle: Wer Benutzer ändern darf, kann sich selbst zum
# Superuser machen. Konten verwaltet deshalb nur ein Superuser.


def ensure_roles(**_kwargs):
    for name, codes in ROLES.items():
        group, created = Group.objects.get_or_create(name=name)
        if not created:
            continue
        for code in codes:
            app, codename = code.split(".")
            group.permissions.add(
                Permission.objects.get(content_type__app_label=app, codename=codename)
            )


def role_of(user) -> str:
    if user.is_superuser:
        return "Administrator"
    names = set(user.groups.values_list("name", flat=True))
    return next((name for name in ("Administrator", "Operator", "Viewer") if name in names), "–")


def administrators_exist() -> bool:
    users = get_user_model().objects.filter(is_active=True)
    return (
        users.filter(is_superuser=True).exists()
        or users.filter(groups__name="Administrator").exists()
    )
