"""Anzeigedaten der Videoansicht, gemeinsam für Runner und Vorschau im Control Center."""

import re

from apps.core import clock

from ..models import StreamProfile
from .configuration import module_of

SNAPSHOT_ID = re.compile(r"[0-9A-Za-z:.+-]{1,40}")


def state(profile: StreamProfile, config: dict) -> dict:
    module = module_of(profile)
    return {
        "component": module.component,
        "display": config["display"],
        "module": config["module"],
        "maintenance": {**config["maintenance"], "active": profile.maintenance},
        "rotation_paused": profile.rotation_paused,
        "video": {"resolution": config["video"]["resolution"]},
        "is_test_module": module.is_test,
    }


def snapshot(profile: StreamProfile, config: dict) -> dict:
    module = module_of(profile)
    data = {**module.snapshot(config["module"]), "server_time": clock.now()}
    return module.snapshot_serializer(data).data


def features(profile: StreamProfile, config: dict, snapshot_id: str | None) -> dict:
    module = module_of(profile)
    if snapshot_id and not SNAPSHOT_ID.fullmatch(snapshot_id):
        snapshot_id = None
    return module.features_serializer(module.features(config["module"], snapshot_id)).data
