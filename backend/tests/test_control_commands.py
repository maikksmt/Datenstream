import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from apps.streams.models import StreamProfile
from apps.streams.services import configuration

pytestmark = pytest.mark.django_db
GOOD = "ein-langes-Kennwort-7431"


def test_account_command_sets_exactly_one_role(monkeypatch):
    monkeypatch.setenv("CONTROL_PASSWORD", GOOD)
    call_command("set_control_account", "leitung", role="Administrator")
    call_command("set_control_account", "leitung", role="Viewer")
    user = get_user_model().objects.get(username="leitung")
    assert [group.name for group in user.groups.all()] == ["Viewer"]
    assert user.check_password(GOOD)
    assert not user.is_staff and not user.is_superuser


def test_account_command_rejects_weak_password_and_superusers(monkeypatch):
    monkeypatch.setenv("CONTROL_PASSWORD", "1234")
    with pytest.raises(CommandError):
        call_command("set_control_account", "leitung")
    assert not get_user_model().objects.exists()
    monkeypatch.setenv("CONTROL_PASSWORD", GOOD)
    get_user_model().objects.create_superuser("root", password=GOOD)
    with pytest.raises(CommandError):
        call_command("set_control_account", "root")


def test_demo_profile_is_adjusted_once_and_only_in_demo(settings):
    settings.DATA_MODE = "live"
    with pytest.raises(CommandError):
        call_command("configure_demo_streams")
    settings.DATA_MODE = "demo"
    call_command("configure_demo_streams")
    call_command("configure_demo_streams")
    profile = StreamProfile.objects.get(slug="pegel-rhein")
    assert profile.revision == 2
    assert configuration.effective(profile)["module"]["waters"] == ["Demofluss West"]
