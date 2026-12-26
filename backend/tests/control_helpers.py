"""Hilfen für Tests der Streamsteuerung: Konten und ein vollständig simulierter Runner."""

import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client
from django.utils import timezone

PASSWORD = "ein-langes-Testpasswort-42"
TOKEN = "runner-token-nur-fuer-tests-0000001"


def key() -> str:
    return str(uuid.uuid4())


def make_user(role: str | None, name: str | None = None):
    user = get_user_model().objects.create_user(name or (role or "ohne").lower(), password=PASSWORD)
    if role:
        user.groups.add(Group.objects.get(name=role))
    return user


class Api:
    """Browserähnlicher Zugriff mit echter CSRF-Prüfung."""

    def __init__(self):
        self.client = Client(enforce_csrf_checks=True)
        self.csrf = self.get("session/").json()["csrf_token"]

    def get(self, path, **kwargs):
        return self.client.get(f"/api/control/{path}", **kwargs)

    def send(self, method, path, body=None):
        return getattr(self.client, method)(
            f"/api/control/{path}",
            body if body is not None else {},
            content_type="application/json",
            headers={"X-CSRFToken": self.csrf},
        )

    def post(self, path, body=None):
        return self.send("post", path, body)

    def login(self, username, password=PASSWORD):
        response = self.post("login/", {"username": username, "password": password})
        if response.status_code == 200:
            self.csrf = response.json()["csrf_token"]
        return response

    def expire_confirmation(self):
        session = self.client.session
        session["confirmed_at"] = 0
        session.save()


class FakeRunner:
    def __init__(self, name="runner-1", capacity=2):
        self.client = Client()
        self.name, self.capacity = name, capacity
        self.restart()

    def restart(self):
        self.instance, self.started_at = uuid.uuid4(), timezone.now()
        self.runs = {}

    def post(self, path, body=None, token=TOKEN, **headers):
        return self.client.post(
            f"/internal/runner/{path}",
            body or {},
            content_type="application/json",
            headers={"Authorization": f"Bearer {token}", **headers},
        )

    def sync(self, *reports, accepting=True, expect=200):
        response = self.post(
            "sync/",
            {
                "name": self.name,
                "instance": str(self.instance),
                "version": "test",
                "started_at": self.started_at.isoformat(),
                "capacity": self.capacity,
                "accepting": accepting,
                "metrics": {"cpu_percent": 12.5},
                "runs": list(reports),
            },
        )
        assert response.status_code == expect, response.content
        if expect == 200:
            self.runs = {row["id"]: row for row in response.json()["runs"]}
        return response.json()

    def report(self, run_id, phase, **extra):
        row = self.runs[str(run_id)]
        return {
            "id": row["id"],
            "lease": row["lease"],
            "epoch": row["epoch"],
            "phase": phase,
            "restarts": 0,
            **extra,
        }


def expire_lease(run):
    type(run).objects.filter(pk=run.pk).update(
        lease_expires_at=timezone.now() - timedelta(seconds=1)
    )
