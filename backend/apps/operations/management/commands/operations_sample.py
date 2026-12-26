import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.control.services import telemetry
from apps.streams.models import StreamRun

from ...services import conditions


class Command(BaseCommand):
    help = "Aktuelle Betriebswerte als eine JSON-Zeile; Grundlage von scripts/soak_test.py."

    def handle(self, *args, **options):
        now = timezone.now()
        runs = StreamRun.objects.filter(state__in=StreamRun.ACTIVE).select_related("profile")
        self.stdout.write(
            json.dumps(
                {
                    "at": now.isoformat(),
                    "host": telemetry.host(),
                    "conditions": [item.key for item in conditions.current(now)],
                    "runs": [self._run(run) for run in runs],
                }
            )
        )

    def _run(self, run: StreamRun) -> dict:
        video = run.config["video"]
        external = getattr(run, "youtube", None)
        return {
            "id": str(run.pk),
            "profile": run.profile.slug,
            "kind": run.kind,
            "state": run.state,
            "paused": run.encoder_paused,
            "encoder_restarts": run.encoder_restarts,
            "resumes": run.resumes,
            "target_fps": video["fps"],
            "fps": run.metrics.get("fps"),
            "speed": run.metrics.get("speed"),
            "dropped_frames": run.metrics.get("dropped_frames"),
            "cpu_percent": run.metrics.get("cpu_percent"),
            "memory_bytes": run.metrics.get("memory_bytes"),
            "page_age_seconds": run.metrics.get("page_age_seconds"),
            "youtube": external
            and {
                "life_cycle": external.life_cycle,
                "stream_status": external.stream_status,
                "checked_at": external.checked_at and external.checked_at.isoformat(),
            },
        }
