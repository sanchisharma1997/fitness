"""Tests run against TEST_DATABASE_URL (use Postgres 16, like production) or a throwaway SQLite file.

DATABASE_URL is ignored on purpose, so a test run can never touch a real database.
"""
import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ.update(DEV_LOGIN="1", ADMIN_EMAILS="boss@example.com", SECRET_KEY="test-only-secret-0123456789abcdef0123",
                  SMTP_HOST="", ANTHROPIC_API_KEY="")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from sqlalchemy import event  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402

if engine.dialect.name == "sqlite":  # delete what belongs to a deleted row, as Postgres and MySQL do
    @event.listens_for(engine, "connect")
    def _enforce_links(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")


class Person:
    def __init__(self, client, email, name, join=None):
        r = client.post("/api/auth/dev", json={"email": email, "name": name, "join_token": join, "timezone": "UTC"})
        assert r.status_code == 200, r.text
        self.client, self.id = client, r.json()["user"]["id"]
        self.headers = {"Authorization": "Bearer " + r.json()["token"]}

    def call(self, method, path, body=None, status=200):
        r = self.client.request(method, "/api" + path, json=body, headers=self.headers)
        assert r.status_code == status, f"{method} {path}: {r.status_code} {r.text}"
        return r.json()

    def get(self, path, status=200):
        return self.call("GET", path, status=status)

    def put(self, path, body, status=200):
        return self.call("PUT", path, body, status)

    def post(self, path, body=None, status=200):
        return self.call("POST", path, body, status)

    def goals(self, day):
        return {g["key"]: g for g in self.get(f"/me/track/{day}")["goals"]}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def boss(client):
    return Person(client, "boss@example.com", "Boss")


@pytest.fixture()
def group(boss):
    gid = boss.post("/groups", {"name": "Test squad"})["id"]
    return gid, boss.get(f"/groups/{gid}")["group"]["share_link"].rsplit("/", 1)[1]


@pytest.fixture()
def new_person(client, group):
    def make(name="Raj", adult=True):
        p = Person(client, f"{uuid.uuid4().hex}@example.com", name, group[1])
        p.post(f"/join/{group[1]}")
        if adult:
            p.put("/me/health", {"height_cm": 170, "weight_kg": 70, "age": 30, "workout_days": 3})
        return p
    return make


@pytest.fixture()
def today():
    return datetime.now(timezone.utc).date()


@pytest.fixture()
def ago(today):
    return lambda n: (today - timedelta(days=n)).isoformat()
