"""The phone app: deleting your own account, notifications on phones, and steps and workouts from Health Connect."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import health_sync, main, phone, push, reminders
from app.db import SessionLocal
from app.main import app
from app.models import (AppDevice, ChallengeEvent, ChatMessage, Friendship, Goal, Invite, Membership, SyncedWorkout, User,
                        Workout)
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


def test_nothing_with_their_name_or_email_stays_behind(new_person, boss, group, today):
    gid = group[0]
    p, friend = new_person("Zorana Gone"), new_person("Ben")
    with SessionLocal() as db:
        email = db.get(User, p.id).email
        mine = ChatMessage(group_id=gid, user_id=p.id, kind="text", text="@coach is my lunch ok?")
        goal = Goal(user_id=p.id, program="75hard", title="Our 75", started_on=today, run_start=today,
                    settings_json=f'{{"group_id": {gid}}}')
        db.add_all([mine, goal, Invite(email=email, group_id=gid, invited_by=boss.id)])
        db.flush()
        db.add_all([
            ChallengeEvent(goal_id=goal.id, day=today),
            ChatMessage(group_id=gid, user_id=None, kind="coach", text="Lovely plate, Zorana!", reply_to=mine.id),
            ChatMessage(group_id=gid, user_id=None, kind="cheer", text="🔥 Zorana finished Day 1 of 75 in Our 75!"),
            ChatMessage(group_id=gid, user_id=None, kind="cheer", text="🔥 Ben finished Day 1 of 75 in Our 75!"),
            ChatMessage(group_id=gid, user_id=friend.id, kind="text", text="Well done"),
        ])
        db.commit()
    p.call("DELETE", "/me", {"confirm": "delete"})
    with SessionLocal() as db:
        assert db.scalars(select(Invite).where(Invite.email == email)).all() == []
        left = [m.text for m in db.scalars(select(ChatMessage).where(ChatMessage.group_id == gid))]
        assert sorted(left) == ["Well done", "🔥 Ben finished Day 1 of 75 in Our 75!"]
    r = p.client.post("/api/auth/dev", json={"email": email, "name": "Zorana"})
    assert r.status_code == 403  # they need a new invite, like anyone else


def test_deleting_an_owners_account_keeps_the_group(new_person):
    owner, other = new_person("Olga"), new_person("Omar")
    gid = owner.post("/groups", {"name": "Hers"})["id"]
    link = owner.get(f"/groups/{gid}")["group"]["share_link"].rsplit("/", 1)[1]
    other.post(f"/join/{link}")
    owner.call("DELETE", "/me", {"confirm": "delete"})
    with SessionLocal() as db:
        assert [(m.user_id, m.role) for m in db.scalars(select(Membership).where(Membership.group_id == gid))] == [
            (other.id, "owner")]
        assert db.scalar(select(Friendship).where((Friendship.user_a == owner.id) | (Friendship.user_b == owner.id))) is None


def test_every_table_about_a_person_is_emptied_when_they_go():
    """A new table that points at a person must let the database remove their rows with them."""
    from app.db import Base
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            if fk.column.table.name == "users":
                assert fk.ondelete in ("CASCADE", "SET NULL"), f"{table.name}.{fk.parent.name}"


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


def test_the_newest_phone_is_kept_and_the_oldest_forgotten(new_person):
    a, b = new_person("Asha"), new_person("Ben")
    a.post("/push/app", {"token": "shared" + "s" * 30})  # the oldest row of all
    for i in range(phone.MAX_DEVICES + 1):
        b.post("/push/app", {"token": f"ben-{i}-" + "x" * 30})
    b.post("/push/app", {"token": "shared" + "s" * 30, "platform": "ios"})
    with SessionLocal() as db:
        kept = [d.token.split("-x")[0] for d in db.scalars(select(AppDevice).where(AppDevice.user_id == b.id))]
    assert len(kept) == phone.MAX_DEVICES and "shared" + "s" * 30 in kept and "ben-0" not in kept


def test_what_firebase_is_asked_to_send(monkeypatch):
    sent = []

    class Answer:
        text = ""

        def __init__(self, code, text=""):
            self.status_code, self.text = code, text
    answers = [Answer(200), Answer(404, "UNREGISTERED"), Answer(503)]
    monkeypatch.setattr(phone.requests, "post", lambda url, json, **k: sent.append((url, json, k)) or answers.pop(0))
    device = {"id": 1, "token": "abc"}
    said = [phone.send(device, "Squad", "Hi", "/messages", "room-1", "secret") for _ in range(3)]
    assert said == ["ok", "gone", None]
    message = sent[0][1]["message"]
    assert message["data"] == {"url": "/messages"} and message["android"]["notification"]["tag"] == "room-1"
    assert message["apns"] == {"headers": {"apns-collapse-id": "room-1"}, "payload": {"aps": {"sound": "default"}}}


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
        assert reminders._remind(db, user, 2, fact, None) == "phone"
        assert emails == [] and "2 of" in phones[-1][2]
    monkeypatch.setattr(phone, "FCM_PROJECT_ID", "")  # Firebase switched off: back to email
    with SessionLocal() as db:
        assert reminders._remind(db, db.get(User, p.id), 2, {"q": "Q", "a": "A"}, None) == "email"
    assert len(emails) == 1


def test_a_test_reminder_says_where_it_went(new_person, phones, monkeypatch):
    monkeypatch.setattr(reminders.mailer, "send_reminder", lambda *a, **k: True)
    p = new_person()
    assert p.post("/me/test-reminder") == {"sent": True, "phone": False}
    p.post("/push/app", {"token": "k" * 40})
    assert p.post("/me/test-reminder") == {"sent": True, "phone": True}
    monkeypatch.setattr(phone, "send", lambda *a, **k: None)  # Firebase is down: it went by email after all
    assert p.post("/me/test-reminder") == {"sent": True, "phone": False}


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
    out = p.post("/me/health-sync", {"workouts": [hc("r1", today, 6), hc("g1", today, 18, 45, "strengthTraining")]})
    assert [w["kind"] for w in out["workouts"]] == ["gym"]  # a run was typed already; the gym session is new
    assert p.get(f"/me/track/{today}")["activity"]["workout_minutes"] == 75


def test_one_workout_saved_by_two_apps_counts_once(new_person, today):
    p = new_person()
    day = today - timedelta(days=1)
    watch = hc("watch-1", day, 7, 40, "running")
    strava = hc("strava-1", day, 7, 38, "cycling")  # the same session, even if the apps disagree on what it was
    later = hc("watch-2", day, 18, 30, "yoga")
    out = p.post("/me/health-sync", {"workouts": [watch, strava, later]})
    assert [w["kind"] for w in out["workouts"]] == ["run", "yoga"]
    assert p.get(f"/me/track/{day}")["activity"]["workout_minutes"] == 70
    # A copy that turns up later, and starts a little earlier, is still the same session
    early = hc("fit-1", day, 6, 95, "walking")
    early["start"] = datetime.fromisoformat(at(day, 7)).replace(hour=6, minute=59).isoformat()
    assert p.post("/me/health-sync", {"workouts": [early, watch, strava, later]})["workouts"] == []
    assert len(workouts_on(p, day)) == 2


def test_back_to_back_workouts_both_count(new_person, today):
    p = new_person()
    day = today - timedelta(days=1)
    out = p.post("/me/health-sync", {"workouts": [hc("a", day, 7, 60, "running"), hc("b", day, 8, 60, "running")]})
    assert [w["minutes"] for w in out["workouts"]] == [60, 60]


def test_times_without_a_zone_or_out_of_range_are_refused(new_person, today):
    p = new_person()
    good = hc("ok", today)
    for bad in (f"{today}T07:00:00", "0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00"):
        p.post("/me/health-sync", {"hours": [{"start": bad, "steps": 5}]}, status=422)
        p.post("/me/health-sync", {"workouts": [good, {**good, "id": "bad", "start": bad}]}, status=422)


def test_nobody_sees_or_changes_someone_elses_synced_data(new_person, group, today):
    p, other = new_person("Asha"), new_person("Ben")
    out = p.post("/me/health-sync", {"hours": [{"start": at(today, 0), "steps": 4321}], "workouts": [hc("w", today, 0)]})
    assert steps(other, today) == 0 and workouts_on(other, today) == []
    other.call("DELETE", f"/me/workouts/{out['workouts'][0]['id']}", status=404)
    seen = str(other.get(f"/groups/{group[0]}"))
    assert "4321" not in seen and "Health Connect" not in seen
    # The same record on a shared phone belongs to whoever synced it
    assert len(other.post("/me/health-sync", {"workouts": [hc("w", today, 0)]})["workouts"]) == 1


def test_a_synced_day_cant_go_past_the_daily_limits(new_person, today):
    p = new_person()
    day = today - timedelta(days=1)
    walk = hc("walk", day, 0, 600 + 120, "walking")
    out = p.post("/me/health-sync", {"workouts": [walk]})
    assert out["workouts"][0]["minutes"] == 600  # cut to 10 hours, like typing one in
    more = [walk, hc("ride", day, 12, 600, "cycling"), hc("swim", day, 22, 600, "swimming")]
    assert [w["kind"] for w in p.post("/me/health-sync", {"workouts": more})["workouts"]] == ["cycle"]  # no room for 10 more
    assert p.get(f"/me/track/{day}")["activity"]["workout_minutes"] == 1200


def test_a_distance_that_comes_later_is_filled_in_once(new_person, today):
    p, other = new_person(), new_person()
    day = today - timedelta(days=1)
    p.post("/me/health-sync", {"workouts": [hc("run", day), hc("yoga", day, 18, 40, "yoga")]})
    other.post("/me/health-sync", {"workouts": [hc("run", day)]})
    assert all("distance_km" not in w for w in workouts_on(p, day))
    out = p.post("/me/health-sync", {"workouts": [hc("run", day, distance_m=5200), hc("yoga", day, 18, 40, "yoga", distance_m=900)]})
    assert out["workouts"] == []  # nothing new, so nothing is counted twice
    p.post("/me/health-sync", {"workouts": [hc("run", day, distance_m=9900)]})  # what's there stays
    assert [w.get("distance_km") for w in workouts_on(p, day)] == [5.2, None]
    assert sum(w["minutes"] for w in workouts_on(p, day)) == 70
    assert "distance_km" not in workouts_on(other, day)[0]


def test_iphones_learn_which_app_opens_invite_links(monkeypatch):
    client = TestClient(app)
    where = "/.well-known/apple-app-site-association"
    for unset in ("", "not a team"):
        monkeypatch.setattr(main, "APPLE_TEAM_ID", unset)
        assert client.get(where).status_code == 404  # never the web page, which Apple can't read
    monkeypatch.setattr(main, "APPLE_TEAM_ID", "ABCDE12345")
    r = client.get(where)
    assert r.headers["content-type"] == "application/json"
    [detail] = r.json()["applinks"]["details"]
    assert detail == {"appIDs": ["ABCDE12345.com.fitnesssquad.app"], "components": [{"/": "/join/*"}, {"/": "/invite/*"}]}
