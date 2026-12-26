"""Berechtigungen je Profil; gilt für die Oberfläche ebenso wie für geplante Starts."""

from ..models import ProfileGrant, StreamProfile, StreamRun

CONFIGURE = "streams.configure_profile"
OPERATE = "streams.operate_local"
BROADCAST = "streams.broadcast"
GRANT_FIELDS = {CONFIGURE: "configure", OPERATE: "operate", BROADCAST: "broadcast"}


def may(user, profile: StreamProfile, permission: str) -> bool:
    """Rolle und, bei eingeschränkten Profilen, zusätzlich die Freigabe je Profil."""
    if not user.has_perm(permission):
        return False
    if (
        not profile.restricted
        or user.is_superuser
        or user.groups.filter(name="Administrator").exists()
    ):
        return True
    return ProfileGrant.objects.filter(
        profile=profile, user=user, **{GRANT_FIELDS[permission]: True}
    ).exists()


def may_start(user, profile: StreamProfile, kind: str) -> bool:
    """Für Starts ohne Rückfrage: Das Konto muss auch jetzt noch berechtigt sein."""
    needed = BROADCAST if kind == StreamRun.Kind.BROADCAST else OPERATE
    # Inaktive Konten haben bei Django grundsätzlich keine Rechte.
    return user is not None and may(user, profile, needed)
