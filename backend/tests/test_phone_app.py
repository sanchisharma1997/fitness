"""The phone app: deleting your own account, notifications on phones, and steps and workouts from Health Connect."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import health_sync, phone, push, reminders
from app.db import SessionLocal
from app.models import AppDevice, SyncedWorkout, User, Workout
from app.workout_library import KINDS


def at(day, hour, zone="+00:00"):
    return f"{day}T{hour:02d}:00:00{zone}"


def hc(id, day, hour=7, minutes=30, type="running", **more):
    start = datetime.fromisoformat(at(day, hour))
    return {"id": id, "type": type, "start": start.isoformat(), "end": (start + timedelta(minutes=minutes)).isoformat(),
            **more}


def steps(p, day):
    return p.get(f"/me/track/{day}")["activity"]["steps"]


def workouts_on(p, day):
    return p.get(f"/me/train/day/{day}")["workouts"]


# ---------- deleting my account ----------

def test_anyone_can_delete_their_own_account(new_person, group, today):
    p = new_person("Gone")
    p.put(f"/me/activity/{today}", {"steps": 4000})
    p.post("/me/workouts", {"day": str(today), "kind": "run", "workout_minutes": 20})
    p.post("/push/app", {"token": "t" * 40})
    p.post("/me/health-sync", {"workouts": [hc("x1", today, type="yoga")]})
    p.call("DELETE", "/me", {"confirm": "nope"}, status=400)
    p.call("DELETE", "/me", {"confirm": "Delete"})
    with SessionLocal() as db:
        assert db.get(User, p.id) is None
        for table in (Workout, AppDevice, SyncedWorkout):
            assert db.scalar(select(table).where(table.user_id == p.id)) is None
    p.get("/me", status=401)


# ---------- notifications on phones ----------

@pytest.fixture()
def phones(monkeypatch):
    out = []
    monkeypatch.setattr(phone, "FCM_PROJECT_ID", "test-project")
    monkeypatch.setattr(phone, "_access_token", lambda: "token")

    def fake(device, title, body, url, tag, auth=None):
        out.append((device["token"], title, body, url))
        return "gone" if device["token"].startswith("old") else "ok"
    monkeypatch.setattr(phone, "send", fake)
    monkeypatch.setattr(push, "_send", lambda d, payload: 201)
    return out


def test_phones_get_notifications_and_dead_ones_are_forgotten(new_person, phones):
    a, b = new_person("Asha"), new_person("Ben")
    b.post("/push/app", {"token": "b" * 40})
    b.post("/push/app", {"token": "old" + "b" * 40})
    with SessionLocal() as db:
        assert push.notify(db, [b.id], "Squad", "Hi Ben", "/messages") == 1
    assert sorted(t for t, *_ in phones) == ["b" * 40, "old" + "b" * 40]
    with SessionLocal() as db:
        assert [d.token for d in db.scalars(select(AppDevice).where(AppDevice.user_id == b.id))] == ["b" * 40]
    a.post("/push/app", {"token": "b" * 40})  # a shared phone: the last person to sign in gets them
    with SessionLocal() as db:
        assert db.scalar(select(AppDevice.user_id).where(AppDevice.token == "b" * 40)) == a.id
    a.call("DELETE", "/push/app", {"token": "b" * 40})
    with SessionLocal() as db:
        assert db.scalar(select(AppDevice).where(AppDevice.token == "b" * 40)) is None


def test_nothing_goes_to_phones_until_firebase_is_set_up(new_person, monkeypatch):
    monkeypatch.setattr(phone, "FCM_PROJECT_ID", "")
    p = new_person()
    assert p.post("/push/app", {"token": "c" * 40})["sending"] is False
    with SessionLocal() as db:
        assert phone.devices(db, [p.id]) == []


def test_reminders_go_to_the_phone_instead_of_email(new_person, phones, monkeypatch):
    emails = []
    monkeypatch.setattr(reminders.mailer, "send_reminder", lambda *a, **k: emails.append(a) or True)
    p = new_person()
    p.post("/push/app", {"token": "r" * 40})
    with SessionLocal() as db:
        user = db.get(User, p.id)
        fact = {"q": "Question?", "a": "Answer."}
        assert reminders._remind(db, user, 2, fact, None)
        assert emails == [] and "2 of" in phones[-1][2]
    monkeypatch.setattr(phone, "FCM_PROJECT_ID", "")  # Firebase switched off: back to email
    with SessionLocal() as db:
        assert reminders._remind(db, db.get(User, p.id), 2, {"q": "Q", "a": "A"}, None)
    assert len(emails) == 1


# ---------- steps and workouts from Health Connect ----------

def test_every_phone_workout_maps_to_a_real_workout():
    assert all(k in KINDS for k in health_sync.FROM_PHONE.values()) and health_sync.OTHER in KINDS
    assert health_sync.kind_for("somethingNew") == "home"


def test_steps_take_the_larger_number_never_the_sum(new_person, today):
    p = new_person()
    p.put(f"/me/activity/{today}", {"steps": 5000})
    out = p.post("/me/health-sync", {"hours": [{"start": at(today, 0), "steps": 3000}, {"start": at(today, 1), "steps": 1000}]})
    assert out["steps"] == {str(today): 4000} and out["updated_days"] == []
    assert steps(p, today) == 5000  # they typed more
    p.post("/me/health-sync", {"hours": [{"start": at(today, 0), "steps": 7000}]})
    assert steps(p, today) == 7000
    p.post("/me/health-sync", {"hours": [{"start": at(today, 0), "steps": 7000}]})
    assert steps(p, today) == 7000  # the same sync again changes nothing
    p.post("/me/health-sync", {"hours": [{"start": at(today, h), "steps": 9000} for h in range(20)]})
    assert steps(p, today) == 150000  # capped like typed steps


def test_steps_land_on_the_persons_own_day(new_person, today):
    p = new_person()
    p.call("PATCH", "/me", {"timezone": "Asia/Kolkata"})
    with SessionLocal() as db:
        local_today = reminders.user_today(db.get(User, p.id))
    # 20:00 UTC yesterday is 01:30 today in India
    yesterday_utc = local_today - timedelta(days=1)
    p.post("/me/health-sync", {"hours": [{"start": at(yesterday_utc, 20), "steps": 1234}]})
    assert steps(p, local_today) == 1234


def test_old_and_future_days_are_left_alone(new_person, today):
    p = new_person()
    old = today - timedelta(days=10)
    out = p.post("/me/health-sync", {"hours": [{"start": at(old, 12), "steps": 8000}],
                                     "workouts": [hc("old1", old)]})
    assert out == {"steps": {}, "updated_days": [], "workouts": []}


def test_workouts_are_added_once_and_deleted_ones_stay_gone(new_person, today):
    p = new_person()
    day = today - timedelta(days=1)
    first = p.post("/me/health-sync", {"workouts": [hc("w1", day, distance_m=5200), hc("w2", day, 18, 3, "yoga")]})
    assert [w["kind"] for w in first["workouts"]] == ["run"]  # 3 minutes is too short to count
    assert first["workouts"][0]["distance_km"] == 5.2
    assert first["workouts"][0]["note"] == "Added from Health Connect"
    again = p.post("/me/health-sync", {"workouts": [hc("w1", day, distance_m=5200)]})
    assert again["workouts"] == [] and len(workouts_on(p, day)) == 1
    p.call("DELETE", f"/me/workouts/{first['workouts'][0]['id']}")
    p.post("/me/health-sync", {"workouts": [hc("w1", day)]})
    assert workouts_on(p, day) == []


def test_a_workout_they_typed_is_not_counted_twice(new_person, today):
    p = new_person()
    p.post("/me/workouts", {"day": str(today), "kind": "tempo_run", "workout_minutes": 30})
    out = p.post("/me/health-sync", {"workouts": [hc("r1", today, 6), hc("g1", today, 6, 45, "strengthTraining")]})
    assert [w["kind"] for w in out["workouts"]] == ["gym"]  # a run was typed already; the gym session is new
    assert p.get(f"/me/track/{today}")["activity"]["workout_minutes"] == 75


def test_a_synced_day_cant_go_past_the_daily_limits(new_person, today):
    p = new_person()
    long = [hc(f"l{i}", today, 0, 600 + 120, "walking") for i in range(1)]
    out = p.post("/me/health-sync", {"workouts": long})
    assert out["workouts"][0]["minutes"] == 600  # cut to 10 hours, like typing one in
    more = [hc(f"m{i}", today, 0, 500, t) for i, t in enumerate(["cycling", "swimming", "yoga"])]
    p.post("/me/health-sync", {"workouts": more})
    assert p.get(f"/me/track/{today}")["activity"]["workout_minutes"] <= 1440
