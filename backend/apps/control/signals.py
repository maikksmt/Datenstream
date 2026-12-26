from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import AuditEvent
from .services import audit, login_guard


@receiver(user_login_failed)
def failed(sender, credentials, request=None, **kwargs):
    username = str(credentials.get("username", ""))
    if request is None:
        return
    if login_guard.blocked(request, username):
        return  # Die Sperre ist schon protokolliert; Wiederholungen sollen nichts füllen.
    login_guard.note_failure(request, username)
    # Der eingegebene Name kann ein versehentlich getipptes Passwort sein.
    audit.log("anmeldung", request=request, result=AuditEvent.Result.REJECTED)


@receiver(user_logged_in)
def succeeded(sender, request, user, **kwargs):
    login_guard.note_success(request, user.get_username())
    audit.log("anmeldung", request=request, user=user)


@receiver(user_logged_out)
def ended(sender, request, user, **kwargs):
    if user is not None:
        audit.log("abmeldung", request=request, user=user)
