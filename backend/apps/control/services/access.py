"""Berechtigungen je Profil."""

from apps.streams.models import ProfileGrant, StreamProfile

from .. import roles

GRANT_FIELDS = {
    roles.CONFIGURE: "configure",
    roles.OPERATE: "operate",
    roles.BROADCAST: "broadcast",
}


def may(user, profile: StreamProfile, permission: str) -> bool:
    """Rolle und, bei eingeschränkten Profilen, zusätzlich die Freigabe je Profil."""
    if not user.has_perm(permission):
        return False
    if not profile.restricted or roles.role_of(user) == "Administrator":
        return True
    return ProfileGrant.objects.filter(
        profile=profile, user=user, **{GRANT_FIELDS[permission]: True}
    ).exists()
