"""Profile: unabhängige, versionierte Konfiguration und gemeinsame Anzeigelogik."""

import pytest

from apps.streams import config as schema
from apps.streams.models import ConfigurationRevision, StreamProfile
from apps.streams.services import configuration

from .control_helpers import key

pytestmark = pytest.mark.django_db


def save(api, profile, overrides, revision=None):
    if revision is None:
        revision = api.get(f"profiles/{profile.pk}/configuration/").json()["revision"]
    return api.send(
        "put",
        f"profiles/{profile.pk}/configuration/",
        {"expected_revision": revision, "overrides": overrides},
    )


def test_two_initial_profiles_are_independent(operator, profile, second_profile, as_user):
    api = as_user(operator)
    before = configuration.effective(second_profile)
    assert save(api, profile, {"display": {"title": "Geändert"}}).status_code == 200
    profile.refresh_from_db()
    assert configuration.effective(profile)["display"]["title"] == "Geändert"
    assert configuration.effective(second_profile) == before
    assert before["module"]["waters"] == ["RHEIN"]


def test_former_dashboard_settings_are_kept(profile):
    from apps.dashboards.models import DashboardConfiguration

    row = DashboardConfiguration.objects.get(slug="pegel")
    assert configuration.effective(profile)["module"]["focus_ids"] == row.focus_external_ids


@pytest.mark.parametrize(
    "overrides",
    [
        {"unbekannt": {}},
        {"video": {"ffmpeg_args": "-i /etc/passwd"}},
        {"video": {"fps": 60}},
        {"video": {"bitrate_kbps": 4000}},
        {"display": {"title": "a\nb"}},
        {"broadcast": {"title": "<script>"}},
        {"module": {"bounds": [15, 47, 5, 55]}},
        {"module": {"station_ids": ["keine-uuid"]}},
        {"module": "text"},
    ],
)
def test_invalid_configuration_is_rejected(operator, profile, as_user, overrides):
    assert save(as_user(operator), profile, overrides).status_code == 400
    assert profile.revisions.count() == 1


def test_stale_revision_conflicts(operator, profile, as_user):
    api = as_user(operator)
    save(api, profile, {"display": {"title": "A"}}, revision=1)
    response = save(api, profile, {"display": {"title": "B"}}, revision=1)
    assert response.status_code == 409
    profile.refresh_from_db()
    assert profile.revision == 2


def test_restore_creates_new_revision(operator, profile, as_user):
    api, original = as_user(operator), configuration.overrides(profile)
    save(api, profile, {"display": {"title": "A"}})
    assert api.post(f"profiles/{profile.pk}/revisions/1/restore/").status_code == 200
    profile.refresh_from_db()
    assert profile.revision == 3
    assert configuration.overrides(profile) == original
    results = api.get(f"profiles/{profile.pk}/revisions/").json()["results"]
    assert results[0]["changes"]["display.title"] == {"alt": "A", "neu": None}


def test_defaults_apply_below_overrides(administrator, profile, second_profile, as_user):
    api = as_user(administrator)
    body = {"expected_revision": 0, "overrides": {"display": {"title": "Vorgabe", "subtitle": "x"}}}
    assert api.send("put", "defaults/", body).status_code == 200
    assert configuration.effective(profile)["display"]["title"] == "Vorgabe"
    rhine = configuration.effective(second_profile)["display"]
    assert (rhine["title"], rhine["subtitle"]) == ("Pegelmonitor Rhein", "x")


def test_defaults_must_not_break_profiles(administrator, operator, profile, as_user):
    save(as_user(operator), profile, {"video": {"resolution": "1280x720", "bitrate_kbps": 3000}})
    api = as_user(administrator)
    assert api.send("put", "defaults/", {
        "expected_revision": 0, "overrides": {"video": {"resolution": "1280x720"}},
    }).status_code == 200  # fmt: skip
    # Zweites Profil mit 1080p und eigener niedriger Rate wäre ungültig.
    save(as_user(operator), profile, {"video": {"bitrate_kbps": 3000}})
    response = api.send("put", "defaults/", {
        "expected_revision": 1, "overrides": {"video": {"resolution": "1920x1080"}},
    })  # fmt: skip
    assert response.status_code == 400
    assert ConfigurationRevision.objects.filter(profile=None).count() == 1


def test_duplicate_export_and_import(operator, profile, as_user):
    api = as_user(operator)
    copy = api.post(f"profiles/{profile.pk}/duplicate/", {"name": "Kopie", "slug": "kopie"})
    assert copy.status_code == 201
    row = StreamProfile.objects.get(slug="kopie")
    assert configuration.overrides(row) == configuration.overrides(profile)
    save(api, row, {"display": {"title": "Nur Kopie"}})
    assert configuration.effective(profile)["display"]["title"] == "Pegelmonitor"

    exported = api.get(f"profiles/{profile.pk}/export/").json()
    assert "target" not in exported
    assert api.post("profiles/import/", exported).status_code == 400  # Kennung vergeben
    assert api.post("profiles/import/", {**exported, "slug": "importiert"}).status_code == 201
    broken = {**exported, "slug": "kaputt", "overrides": {"video": {"extra": 1}}}
    assert api.post("profiles/import/", broken).status_code == 400
    assert not StreamProfile.objects.filter(slug="kaputt").exists()


def test_archive_keeps_history_and_blocks_start(operator, profile, as_user, with_data):
    api = as_user(operator)
    assert api.post(f"profiles/{profile.pk}/archive/", {"archived": True}).status_code == 200
    response = api.post(f"profiles/{profile.pk}/start/", {"kind": "local_test", "key": key()})
    assert response.status_code == 409
    assert profile.revisions.exists()
    names = [row["slug"] for row in api.get("profiles/").json()["results"]]
    assert names == ["pegel-rhein"]
    assert api.post(f"profiles/{profile.pk}/archive/", {"archived": False}).status_code == 200


def test_preview_uses_profile_scope(operator, profile, second_profile, as_user, with_data):
    api = as_user(operator)
    everything = api.get(f"profiles/{profile.pk}/preview/dashboard/").json()
    rhine = api.get(f"profiles/{second_profile.pk}/preview/dashboard/").json()
    assert everything["counts"]["total"] == 2
    assert rhine["counts"]["total"] == 1
    features = api.get(
        f"profiles/{second_profile.pk}/preview/features/?snapshot={rhine['snapshot_id']}"
    ).json()
    assert [f["properties"]["name"] for f in features["features"]] == ["TESTPEGEL B"]
    # Die öffentliche Ansicht bleibt unverändert vollständig.
    assert api.client.get("/api/v1/hydrology/dashboard/").json()["counts"]["total"] == 2


def test_unknown_module_is_reported_not_hidden(viewer, profile, as_user):
    StreamProfile.objects.filter(pk=profile.pk).update(module="entfernt")
    row = as_user(viewer).get(f"profiles/{profile.pk}/").json()
    assert (row["status"], row["module_title"]) == ("failed", "nicht installiert")
    assert as_user(viewer).get("overview/").status_code == 200


def test_every_group_has_an_effect():
    assert set(schema.EFFECTS) == {*schema.GROUPS, "module"}
