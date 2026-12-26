import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Config:
    control_url: str
    stage_origin: str
    token: str
    name: str
    capacity: int
    test_url: str
    recordings: Path
    recordings_max_bytes: int
    work: Path
    sync_seconds: float = 2.0

    @classmethod
    def from_environment(cls, env=os.environ) -> "Config":
        token = env.get("RUNNER_TOKEN", "")
        if len(token) < 32:
            raise SystemExit("RUNNER_TOKEN fehlt oder ist kürzer als 32 Zeichen.")
        return cls(
            control_url=env.get("CONTROL_URL", "http://web:8000").rstrip("/"),
            stage_origin=env.get("STAGE_ORIGIN", "http://stage:8080").rstrip("/"),
            token=token,
            name=env.get("RUNNER_NAME", "runner-1"),
            capacity=int(env.get("RUNNER_CAPACITY", "2")),
            test_url=env.get("RTMP_TEST_URL", "rtmp://rtmp-sink:1935/live"),
            recordings=Path(env.get("RECORDINGS_DIR", "/recordings")),
            recordings_max_bytes=int(float(env.get("RECORDINGS_MAX_GB", "10")) * 1e9),
            work=Path(env.get("WORK_DIR", "/tmp/runner")),  # noqa: S108 - eigener Container
        )
