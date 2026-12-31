"""Runs inside the app container (see smoke-test.sh): database shape, then the main features."""
import sys
from datetime import datetime, timedelta, timezone

import requests
from sqlalchemy import inspect

import app.main  # noqa: F401  (loads every model)
from app.db import Base, engine

# 1. Do the tables match the code? create_all() never changes a table that already exists.
problems = []
inspector = inspect(engine)
for table in Base.metadata.tables.values():
    existing = {c["name"]: c for c in inspector.get_columns(table.name)}
    for column in table.columns:
        if column.name not in existing:
            problems.append(f"{table.name}.{column.name} is in the code but not in the existing table")
    for column_name, column in existing.items():
        if column_name not in table.columns and not column["nullable"] and column["default"] is None:
            problems.append(f"{table.name}.{column_name} is required by the existing table but not in the code")
if problems:
    sys.exit("Existing tables need an upgrade step at startup (see CLAUDE.md):\n  " + "\n  ".join(problems))

# 2. Do the main features work?
BASE = "http://127.0.0.1:8080"
http = requests.Session()


def call(method, path, **kwargs):
    r = http.request(method, BASE + path, timeout=20, **kwargs)
    if not r.ok:
        sys.exit(f"{method} {path} gave {r.status_code}: {r.text[:500]}")
    return r


page = call("GET", "/")
assert "<div id=" in page.text, "the web page is missing"
assert page.headers.get("cache-control") == "no-cache", "phones would keep an old copy of the page"
links = call("GET", "/.well-known/assetlinks.json").json()
assert links[0]["target"]["package_name"] == "com.fitnesssquad.app", "invite links would not open in the Android app"
assert http.get(BASE + "/.well-known/apple-app-site-association", timeout=20).status_code == 404, "without a team ID, iPhones must not get the web page as an answer"
login = call("POST", "/api/auth/dev", json={"email": "admin@example.com", "name": "Admin", "timezone": "UTC"}).json()
http.headers["Authorization"] = f"Bearer {login['token']}"
call("GET", "/api/me")
invite = call("GET", "/api/me/invite-link").json()["link"].rsplit("/invite/", 1)[1]
friend = call("POST", "/api/auth/dev", json={"email": "friend@example.com", "name": "Friend", "join_token": invite, "timezone": "UTC"}).json()
assert friend["user"]["role"] == "user", "the invite link did not let a friend in"
group = call("POST", "/api/groups", json={"name": "Smoke test"}).json()["id"]
call("GET", f"/api/groups/{group}")
assert [p["friend"] for p in call("GET", "/api/me/people").json()] == [True], "the invite link did not make them friends"
call("POST", f"/api/groups/{group}/members", json={"user_ids": [friend["user"]["id"]]})
assert len(call("GET", f"/api/groups/{group}").json()["members"]) == 2, "the friend was not added to the group"
hello = call("POST", f"/api/groups/{group}/chat", json={"text": "hello"}).json()
theirs = {"Authorization": f"Bearer {friend['token']}"}
call("PUT", f"/api/groups/{group}/chat/{hello['id']}/reaction", json={"emoji": "heart"}, headers=theirs)
call("GET", f"/api/groups/{group}/chat", headers=theirs)
chat = call("GET", f"/api/groups/{group}/chat").json()
assert chat["readers"][0]["read"] == hello["id"] and chat["reactions"][str(hello["id"])][0]["key"] == "heart", chat
private = call("POST", "/api/dm", json={"user_id": friend["user"]["id"]}).json()["id"]
first = call("POST", f"/api/dm/{private}", json={"text": "hi"}).json()
assert call("POST", f"/api/dm/{private}", json={"text": "you there?", "reply_to": first["id"]}).json()["quote"]["text"] == "hi"
assert call("GET", "/api/dm/unread", headers=theirs).json()["unread"] == 2, "unread messages were not counted"
assert len(call("GET", "/api/push").json()["key"]) == 87, "notifications have no key"
assert "showNotification" in call("GET", "/sw.js").text, "the notification script is missing"
soon = (datetime.now(timezone.utc).date() + timedelta(days=9)).isoformat()
final = {"title": "Final", "sport": "Kho kho", "focus": "agility", "day": soon}
match = call("POST", f"/api/groups/{group}/matches", json={**final, "note": "Meet at 7"}).json()["matches"][0]
assert match["days_left"] == 9 and match["kind_name"] == "Kho kho", match
call("PUT", f"/api/groups/{group}/matches/{match['id']}/answer", json={"answer": "in"}, headers=theirs)
call("PUT", "/api/me/big-day", json={**final, "title": "My race", "sport": "running race"}, headers=theirs)
people = call("GET", f"/api/groups/{group}/matches").json()["matches"][0]["people"]
assert {p["id"]: p["answer"] for p in people} == {login["user"]["id"]: None, friend["user"]["id"]: "in"}, people
assert call("GET", "/api/me/matches").json()["big_day"] is None, "someone else's big day showed up"
call("DELETE", f"/api/groups/{group}/members/{friend['user']['id']}")  # the crown checks below expect one person
today = datetime.now(timezone.utc).date().isoformat()
saved = call("PUT", f"/api/me/intake/{today}", json={"glasses": 3}).json()
assert saved["glasses"] == 3, saved
assert any(d["glasses"] == 3 for d in call("GET", "/api/me/week").json()["intake"]), "the glass was not saved"
call("PUT", "/api/me/health", json={"height_cm": 170, "weight_kg": 70, "age": 30})
call("PUT", f"/api/me/sleep/{today}", json={"minutes": 450})
vitamin = call("POST", "/api/me/supplements", json={"name": "Vitamin D"}).json()["id"]
call("PUT", f"/api/me/supplements/{vitamin}/day/{today}", json={"taken": True})
call("PUT", f"/api/me/measurements/{today}", json={"values": {"waist": 88, "weight": 69}})
met = {g["key"] for g in call("GET", f"/api/me/track/{today}").json()["goals"] if g["met"]}
assert met == {"sleep", "vitamins"}, met
assert call("GET", "/api/me/health").json()["profile"]["weight_kg"] == 69, "the new weight did not reach the profile"
streak = call("GET", "/api/me/streak").json()
assert streak["today"]["met"] == 2 and streak["current"] == 0, streak
call("PUT", f"/api/me/intake/{today}", json={"glasses": 40})
call("PUT", f"/api/me/activity/{today}", json={"steps": 50000})
streak = call("GET", "/api/me/streak").json()
assert streak["today"] == {"met": 4, "total": 6, "need": 4, "good": True} and streak["current"] == 1, streak
me = str(login["user"]["id"])
seen = call("GET", f"/api/groups/{group}/streak").json()
assert seen["members"][me] == 1 and seen["scores"][me] == {"met": 4, "total": 6, "good": True}, seen
assert seen["today"]["need_photos"] == 1, seen
assert http.get(BASE + "/api/me/food/barcode/123", timeout=20).status_code == 400, "a wrong barcode was looked up"
assert call("GET", f"/api/groups/{group}").json()["scores"], "the group has no scores for the crown"
assert call("GET", "/api/me/plan").json()["next"] is None
badges = {b["key"]: b for b in call("GET", "/api/me/badges").json()["badges"]}
assert badges["spark"]["earned_on"] == today and badges["sip"]["earned_on"] and not badges["crown"]["earned_on"], badges
call("PUT", "/api/me/badges/spark", json={"shown": True})
assert [b["key"] for b in call("GET", f"/api/groups/{group}").json()["members"][0]["badges"]] == ["spark"]
lift = {"name": "Back squat", "sets": 3, "reps": 5, "kg": 80}
for body in ({"kind": "gym", "workout_minutes": 40, "effort": 7, "exercises": [lift]}, {"kind": "cricket_batting", "workout_minutes": 20, "count": 60}):
    call("POST", "/api/me/workouts", json={"day": today, **body})
trained = call("GET", f"/api/me/train/day/{today}").json()
assert trained["total_minutes"] == 60 and [w["kind"] for w in trained["workouts"]] == ["gym", "cricket_batting"], trained
call("DELETE", f"/api/me/workouts/{trained['workouts'][1]['id']}")
assert call("GET", f"/api/me/track/{today}").json()["activity"]["workout_minutes"] == 40, "removing a workout kept its minutes"
call("PUT", "/api/me/train/settings", json={"level": "hardcore", "favourites": ["cricket_batting"]})
train = call("GET", "/api/me/train").json()
assert train["level"] == "hardcore" and train["records"][0]["text"] == "80 kg × 5" and train["load"]["weeks"][-1] == 280, train
call("PUT", f"/api/me/train/rest/{today}", json={"on": True})
assert next(d for d in call("GET", f"/api/me/train/week/{today}").json()["days"] if d["day"] == today)["rest"]
call("PUT", "/api/me/train/pause", json={"on": True})
assert "move" not in {g["key"] for g in call("GET", f"/api/me/track/{today}").json()["goals"]}, "movement is still a goal while paused"
call("PUT", "/api/me/train/pause", json={"on": False})
# The Android app: a phone for notifications, steps and a workout from Health Connect, deleting an account
call("POST", "/api/push/app", json={"token": "smoke-test-phone-token-0123456789"})
hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
synced = call("POST", "/api/me/health-sync", json={
    "hours": [{"start": hour.isoformat(), "steps": 1200}],
    "workouts": [{"id": "smoke-1", "type": "yoga", "start": (hour - timedelta(hours=1)).isoformat(), "end": hour.isoformat()}],
}).json()
assert [w["kind"] for w in synced["workouts"]] == ["yoga"], synced
assert call("GET", f"/api/me/track/{today}").json()["activity"]["steps"] == 50000, "synced steps were added to typed ones"
call("POST", "/api/tasks/reminders", headers={"X-Task-Key": "smoke"})
call("DELETE", "/api/me", json={"confirm": "delete"}, headers=theirs)
assert http.get(BASE + "/api/me", headers=theirs, timeout=20).status_code == 401, "a deleted account can still sign in"
print("All checks passed")
