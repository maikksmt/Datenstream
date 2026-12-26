"""Anmeldung, Rollen, CSRF, Audit und Trennung der internen Schnittstellen."""

import re

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import RequestFactory
from django.urls import URLPattern, URLResolver, get_resolver

from apps.control import roles
from apps.control.models import AuditEvent, LoginAttempt
from apps.control.services import audit, login_guard
from apps.streams.models import ProfileGrant, StreamProfile

from .control_helpers import PASSWORD, Api, key, make_user

pytestmark = pytest.mark.django_db
SOME_ID = "00000000-0000-4000-8000-000000000001"


def control_paths():
    """Alle Pfade der geschützten API aus der tatsächlichen URL-Konfiguration."""

    def walk(patterns, prefix=""):
        for item in patterns:
            route = prefix + str(item.pattern)
            if isinstance(item, URLResolver):
                yield from walk(item.url_patterns, route)
            elif isinstance(item, URLPattern):
                yield route, getattr(item.callback, "cls", None)

    for route, view in walk(get_resolver().url_patterns):
        if route.startswith("api/control/"):
            path = re.sub(r"<uuid:\w+>", SOME_ID, route.removeprefix("api/control/"))
            yield re.sub(r"<slug:\w+>", "pegelonline", re.sub(r"<int:\w+>", "1", path)), view


PUBLIC = {"session/", "login/"}


def test_every_endpoint_requires_login():
    api, checked = Api(), 0
    for path, view in control_paths():
        if path in PUBLIC:
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            if not callable(getattr(view, method, None)):
                continue
            response = api.get(path) if method == "get" else api.send(method, path)
            assert response.status_code == 401, (method, path, response.status_code)
            checked += 1
    assert checked > 50


def test_viewer_cannot_change_anything(viewer, as_user):
    api, before = as_user(viewer), StreamProfile.objects.values()
    before = list(before)
    for path, view in control_paths():
        if path in PUBLIC or path in ("logout/", "confirm/"):
            continue
        for method in ("post", "put", "patch", "delete"):
            if callable(getattr(view, method, None)):
                body = {"kind": "local_test", "key": key()}
                assert api.send(method, path, body).status_code in (403, 404, 400), (method, path)
    assert list(StreamProfile.objects.values()) == before


def test_operator_lacks_administrative_rights(operator, as_user):
    api = as_user(operator)
    assert api.get("audit/").status_code == 403
    for method, path in (
        ("put", "retention/"),
        ("post", "retention/activate/"),
        ("post", "youtube/connect/"),
        ("post", "youtube/connections/1/writes/"),
        ("put", "system/parallel/"),
        ("put", "defaults/"),
    ):
        body = {"expected_revision": 0, "overrides": {}}
        assert api.send(method, path, body).status_code == 403, path


def test_no_role_grants_user_management():
    call_command("migrate", verbosity=0)
    for name in roles.ROLES:
        codes = Group.objects.get(name=name).permissions.values_list("codename", flat=True)
        assert not [code for code in codes if "user" in code or "group" in code]


def test_account_without_role_cannot_log_in():
    make_user(None, "fremd")
    assert Api().login("fremd").status_code == 403


def test_csrf_is_enforced_for_login_and_actions(operator, profile, as_user):
    api = Api()
    api.csrf = "falsch" * 11
    assert api.login("operator").status_code == 403
    api = as_user(operator)
    api.csrf = "falsch" * 11
    response = api.post(f"profiles/{profile.pk}/stop/", {"key": key()})
    assert response.status_code == 403
    assert not profile.operations.exists()


def test_login_rotates_session_and_logout_ends_it(operator):
    api = Api()
    api.client.session["x"] = 1
    api.client.session.save()
    before = api.client.session.session_key
    api.login("operator")
    assert api.client.session.session_key != before
    assert api.get("session/").json()["user"]["role"] == "Operator"
    assert api.post("logout/").status_code == 204
    assert api.get("overview/").status_code == 401


def test_repeated_failures_are_limited_even_with_right_password(operator):
    api = Api()
    for _ in range(5):
        assert api.login("operator", "falsch").status_code == 403
    assert api.login("operator").status_code == 429
    # Django-Admin teilt dieselbe Begrenzung.
    assert not api.client.login(username="x", password="y")
    LoginAttempt.objects.all().delete()
    assert api.login("operator").status_code == 200


def test_failed_login_does_not_store_the_typed_name(operator):
    Api().login("versehentlich-das-passwort", "x")
    event = AuditEvent.objects.get(action="anmeldung")
    assert event.result == "rejected"
    assert "versehentlich" not in str(vars(event))


def test_password_confirmation_expires(administrator, as_user):
    api = as_user(administrator)
    assert api.get("session/").json()["confirmed_until"]
    api.expire_confirmation()
    assert api.get("session/").json()["confirmed_until"] is None
    response = api.post("youtube/connect/")
    assert response.status_code == 403
    assert response.json()["code"] == "confirmation_required"
    assert api.post("confirm/", {"password": "falsch"}).status_code == 403
    assert api.post("confirm/", {"password": PASSWORD}).status_code == 200
    assert api.post("youtube/connect/").status_code == 200


def test_restricted_profile_needs_grant(operator, administrator, profile, as_user):
    StreamProfile.objects.filter(pk=profile.pk).update(restricted=True)
    api = as_user(operator)
    path = f"profiles/{profile.pk}/"
    assert api.send("patch", path, {"name": "Neu"}).status_code == 403
    assert api.get(path).json()["allowed"] == {
        "configure": False,
        "operate": False,
        "broadcast": False,
    }
    ProfileGrant.objects.create(profile=profile, user=operator, configure=True)
    assert api.send("patch", path, {"name": "Neu"}).status_code == 200
    assert api.post(f"{path}stop/", {"key": key()}).status_code == 403
    # Selbst öffnen darf der Operator das Profil nicht.
    assert api.send("patch", path, {"restricted": False}).status_code == 403
    assert as_user(administrator).send("patch", path, {"restricted": False}).status_code == 200


def test_rejected_actions_are_audited(operator, profile, as_user):
    api = as_user(operator)
    api.post(f"profiles/{profile.pk}/restart/", {"key": key()})
    event = AuditEvent.objects.get(action="encoder_neustarten")
    assert (event.result, event.username) == ("rejected", "operator")


def test_audit_removes_secrets(administrator):
    event = audit.log(
        "test",
        user=administrator,
        changes={"refresh_token": "geheim", "a": [{"streamKey": "geheim", "titel": "ok"}]},
    )
    assert "geheim" not in str(event.changes)
    assert event.changes["a"][0]["titel"] == "ok"


def test_audit_is_readonly_in_admin(client):
    user = make_user(None, "chef")
    user.is_superuser = user.is_staff = True
    user.save()
    client.force_login(user)
    audit.log("test", user=user)
    event = AuditEvent.objects.get(action="test")
    assert client.get("/admin/control/auditevent/").status_code == 200
    assert client.post(f"/admin/control/auditevent/{event.pk}/delete/").status_code == 403


@pytest.mark.parametrize("token", ["", "falsch"])
def test_internal_interface_needs_token(runner, token):
    assert runner.post("sync/", token=token).status_code in (401, 403)


def test_control_responses_are_not_cached(viewer, as_user):
    assert as_user(viewer).get("overview/")["Cache-Control"] == "no-store"


def test_read_endpoints_work_for_viewer(viewer, profile, as_user, with_data):
    api = as_user(viewer)
    for path in (
        "overview/", "setup/", "options/", "options/stations/?search=TEST", "system/", "sources/",
        "sources/pegelonline/runs/?failed=true", "retention/", "youtube/", "defaults/", "profiles/",
        "profiles/?archived=true", f"profiles/{profile.pk}/", f"profiles/{profile.pk}/runs/",
        f"profiles/{profile.pk}/configuration/", f"profiles/{profile.pk}/revisions/",
        f"profiles/{profile.pk}/export/", f"profiles/{profile.pk}/schedules/",
        f"profiles/{profile.pk}/readiness/?kind=broadcast",
        f"profiles/{profile.pk}/preview/state/", f"profiles/{profile.pk}/preview/dashboard/",
        f"profiles/{profile.pk}/preview/features/",
    ):  # fmt: skip
        response = api.get(path)
        assert response.status_code == 200, (path, response.content)


def test_blocked_attempts_do_not_fill_the_audit_log(operator):
    api = Api()
    for _ in range(9):
        api.login("operator", "falsch")
    assert AuditEvent.objects.filter(action="anmeldung").count() == 5


def test_account_and_ipv6_network_are_limited():
    def request(address):
        return RequestFactory().post("/", REMOTE_ADDR=address)

    for number in range(login_guard.MAX_PER_ADDRESS):
        login_guard.note_failure(request(f"2001:db8::{number:x}"), f"konto-{number}")
    assert login_guard.blocked(request("2001:db8::ffff"), "anderes")
    assert not login_guard.blocked(request("2001:db8:0:1::1"), "anderes")
    for number in range(login_guard.MAX_PER_ACCOUNT):
        login_guard.note_failure(request(f"192.0.2.{number}"), "ziel")
    assert login_guard.blocked(request("198.51.100.1"), "ZIEL")
    assert not login_guard.blocked(request("198.51.100.1"), "anderes")
