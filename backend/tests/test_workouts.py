"""Single workouts, rest days, time off, levels, records and the nudge to ease off."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import training, workouts
from app.coach import _day_text, _training_text, todays_move
from app.db import SessionLocal
from app.health import WORKOUTS
from app.models import Activity, HealthProfile, Plan, RestDay, TrainingPause, TrainingSettings, User, Workout
from app.workout_library import GROUPS, KINDS


def log(p, day, kind="run", minutes=30, **more):
    return p.post("/me/workouts", {"day": str(day), "kind": kind, "workout_minutes": minutes, **more})


def add(*rows):
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()


def total(p, day):
    return p.get(f"/me/track/{day}")["activity"]["workout_minutes"]


def test_the_library_is_sound():
    assert len(KINDS) == sum(len(g[3]) for g in GROUPS) >= 60
    assert set(WORKOUTS) <= set(KINDS)  # the ten original types are still there
    for k in KINDS.values():
        assert len(k.key) <= 24 and k.base in WORKOUTS and k.detail in ("minutes", "strength", "cardio", "count")
        assert (k.detail == "count") == bool(k.count)
    assert sum(k.startswith("cricket") for k in KINDS) >= 8


def test_several_workouts_add_up_and_count(new_person, today):
    p = new_person()
    log(p, today, "run", 20)
    assert not p.goals(today)["move"]["met"]
    second = log(p, today, "cricket_batting", 15, count=60, effort=5)["workout"]
    assert (second["name"], second["count"], second["count_label"]) == ("Batting practice", 60, "Balls faced")
    assert total(p, today) == 35 and p.goals(today)["move"]["met"]
    assert p.get(f"/me/track/{today}")["activity"]["workout_type"] == "sport"
    d = p.get(f"/me/train/day/{today}")
    assert [w["kind"] for w in d["workouts"]] == ["run", "cricket_batting"] and d["other"] is None
    p.put(f"/me/workouts/{second['id']}", {"kind": "cricket_batting", "workout_minutes": 5})
    assert total(p, today) == 25
    for w in d["workouts"]:
        p.call("DELETE", f"/me/workouts/{w['id']}")
    assert total(p, today) == 0 and p.get(f"/me/train/day/{today}")["workouts"] == []


def test_old_logs_stay_and_the_old_way_still_works(new_person, today, ago):
    p = new_person()
    p.put(f"/me/activity/{today}", {"steps": 100, "workout_minutes": 40, "workout_type": "gym"})
    assert p.get(f"/me/train/day/{today}")["other"] == {"minutes": 40, "type": "gym"}
    log(p, today, "yoga", 20)
    assert total(p, today) == 60 and p.get(f"/me/train/day/{today}")["other"]["minutes"] == 40
    p.put(f"/me/activity/{today}", {"steps": 5000})  # steps alone never touch workouts
    assert total(p, today) == 60
    p.put(f"/me/activity/{today}", {"steps": 5000, "workout_minutes": 0})  # nor can an older app erase single workouts
    assert total(p, today) == 20 and p.get(f"/me/train/day/{today}")["other"] is None


def test_two_taps_at_once_keep_both(new_person, today):
    p = new_person()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: log(p, today, "walk", 10), range(4)))
    assert total(p, today) == 40


def test_only_details_that_fit_are_kept(new_person, today):
    p = new_person()
    lift = {"name": "  Back   squat ", "sets": 3, "reps": 5, "kg": 82.5}
    gym = log(p, today, "gym", 45, exercises=[lift], distance_km=5, count=9)["workout"]
    assert gym["exercises"] == [{"name": "Back squat", "sets": 3, "reps": 5, "kg": 82.5}]
    assert "distance_km" not in gym and "count" not in gym
    run = log(p, today, "intervals", 30, exercises=[lift], distance_km=5,
              intervals={"repeats": 6, "work_s": 60, "rest_s": 90})["workout"]
    assert run["distance_km"] == 5 and run["intervals"]["repeats"] == 6 and "exercises" not in run


@pytest.mark.parametrize("bad", [
    {"workout_minutes": 0}, {"workout_minutes": 700}, {"effort": 11}, {"distance_km": -1}, {"count": 0},
    {"exercises": [{"name": "x", "sets": 0, "reps": 5}]}, {"exercises": [{"name": "x", "sets": 1, "reps": 5, "kg": 9000}]},
    {"intervals": {"repeats": 0, "work_s": 60}}, {"note": "x" * 301}])
def test_silly_numbers_are_refused(new_person, today, bad):
    r = new_person().call("POST", "/me/workouts", {"day": str(today), "kind": "run", "workout_minutes": 30, **bad}, 422)
    assert "look off" not in r["detail"]  # each gets its own friendly message


def test_wrong_days_kinds_and_too_much(new_person, today, ago):
    p = new_person()
    for body in ({"kind": "napping"}, {"day": ago(-1)}, {"day": ago(61)}):
        p.post("/me/workouts", {"day": str(today), "kind": "run", "workout_minutes": 30, **body}, status=400)
    log(p, today, "hiking", 600), log(p, today, "hiking", 600)
    p.post("/me/workouts", {"day": str(today), "kind": "hiking", "workout_minutes": 600}, status=400)
    assert total(p, today) == 1200


def test_workouts_are_private(new_person, today, group):
    p, other = new_person("Asha"), new_person("Ravi")
    mine = log(p, today, "powerlifting", 60, note="secret note", exercises=[{"name": "Deadlift", "sets": 1, "reps": 1, "kg": 140}])["workout"]
    p.put("/me/train/pause", {"on": True})
    body = {"kind": "run", "workout_minutes": 10}
    other.put(f"/me/workouts/{mine['id']}", body, status=404)
    other.call("DELETE", f"/me/workouts/{mine['id']}", status=404)
    assert other.get(f"/me/train/day/{today}")["workouts"] == []
    seen = "".join(str(other.get(f"/groups/{group[0]}{x}")) for x in ("", "/streak", "/challenge", "/chat"))
    assert not any(w in seen.lower() for w in ("secret", "deadlift", "powerlifting", "hardcore", "pause", "rest_day"))


def test_rest_days_count_up_to_two_a_week(new_person, today, ago):
    p = new_person()
    assert not p.goals(today)["move"]["met"]
    p.put(f"/me/train/rest/{today}", {"on": True})
    assert p.goals(today)["move"]["met"]
    assert p.get("/me/streak")["today"]["met"] == 1
    p.put(f"/me/train/rest/{today}", {"on": False})
    assert not p.goals(today)["move"]["met"] and p.get("/me/streak")["today"]["met"] == 0
    p.put(f"/me/train/rest/{ago(1)}", {"on": True}, status=400)  # planned, not excused afterwards
    p.put(f"/me/train/rest/{ago(-15)}", {"on": True}, status=400)
    monday = today + timedelta(days=7 - today.weekday())
    for i in (0, 3, 3):  # the same day twice is fine
        p.put(f"/me/train/rest/{monday + timedelta(days=i)}", {"on": True})
    p.put(f"/me/train/rest/{monday + timedelta(days=5)}", {"on": True}, status=400)
    assert [d["rest"] for d in p.get(f"/me/train/week/{monday}")["days"]] == [True, False, False, True, False, False, False]


def test_time_off_takes_movement_out_of_the_goals(new_person, today, ago):
    p = new_person()
    before = p.get("/me/streak")["today"]["total"]
    p.put("/me/train/pause", {"on": True})
    p.put("/me/train/pause", {"on": True})
    assert "move" not in p.goals(today) and "move" in p.goals(ago(1))
    assert p.get("/me/streak")["today"]["total"] == before - 1
    t = p.get("/me/train")
    assert t["paused"] and t["nudge"] is None
    p.put("/me/train/pause", {"on": False})
    assert "move" in p.goals(today) and not p.get("/me/train")["paused"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(TrainingPause).where(TrainingPause.user_id == p.id)) == 1


def test_hardcore_is_opt_in_and_for_adults(new_person, today):
    teen = new_person(adult=False)
    teen.put("/me/train/settings", {"level": "hardcore"}, status=400)
    teen.put("/me/health", {"age": 16})
    teen.put("/me/train/settings", {"level": "hardcore"}, status=400)
    p = new_person()
    assert p.get("/me/train")["level"] == "regular" and p.get("/me/train")["load"] is None
    p.put("/me/train/settings", {"level": "hardcore"})
    assert p.get("/me/train")["level"] == "hardcore" and len(p.get("/me/train")["load"]["weeks"]) == 5
    goals = p.goals(today)
    p.put("/me/health", {"age": 16})  # a corrected age switches it off
    assert p.get("/me/train")["level"] == "regular"
    assert set(goals) - {"protein"} == set(p.goals(today)) - {"protein"}  # no extra or missing points


def test_favourites_and_recents(new_person, today, ago):
    p = new_person()
    p.put("/me/train/settings", {"favourites": ["cricket_pace", "nope", "yoga", "yoga"]})
    log(p, ago(2), "yoga", 25), log(p, today, "run", 30, effort=7), log(p, ago(1), "yoga", 40)
    t = p.get("/me/train")
    assert t["favourites"] == ["cricket_pace", "yoga"]
    assert t["recent"] == [{"kind": "yoga", "minutes": 40, "effort": None}, {"kind": "run", "minutes": 30, "effort": 7}]
    p.put("/me/train/settings", {"level": "easy"})
    assert p.get("/me/train")["favourites"] == ["cricket_pace", "yoga"]
    p.put("/me/train/settings", {"favourites": list(KINDS)[:21]}, status=422)


def test_records(new_person, today, ago):
    p = new_person()
    p.put("/me/train/settings", {"level": "hardcore"})

    def squat(day, kg, reps, name="Back squat"):
        return log(p, day, "gym", 40, exercises=[{"name": name, "sets": 3, "reps": reps, "kg": kg}])["records"]

    assert squat(ago(9), 80, 5) == []  # a first time isn't a record
    assert squat(ago(8), 75, 8) == []
    assert squat(ago(7), 80, 6, "back SQUAT")[0]["text"] == "80 kg × 6"
    log(p, ago(6), "run", 30, distance_km=5)
    assert {r["name"] for r in log(p, ago(5), "long_run", 60, distance_km=11)["records"]} == {"Longest run", "Fastest 5 km"}
    log(p, ago(4), "run", 5, distance_km=10)  # a typing slip can't be the fastest
    best = {r["name"]: r["text"] for r in p.get("/me/train")["records"]}
    assert best["Fastest 5 km"] == "27:16 (5:27 /km)" and best["Longest run"] == "11 km"
    p.put("/me/train/settings", {"level": "regular"})
    assert squat(today, 200, 5) == [] and p.get("/me/train")["records"] == []


def test_nudge_after_hard_days_in_a_row(new_person, ago, today):
    p = new_person()
    log(p, ago(2), "hiit", 30, effort=9), log(p, ago(1), "run", 40, effort=7)
    assert p.get("/me/train")["nudge"] is None
    log(p, today, "gym", 45, effort=8)
    assert "3 hard days" in p.get("/me/train")["nudge"]


def test_nudge_when_the_load_jumps(new_person, today):
    steady, jump, starter = new_person(), new_person(), new_person()
    days = lambda p, start, stop, minutes: add(*[Activity(user_id=p.id, day=today - timedelta(days=i), workout_minutes=minutes)
                                                 for i in range(start, stop, 2)])
    days(steady, 0, 35, 40)  # old-style logs count too
    days(jump, 0, 7, 90), days(jump, 8, 35, 30)
    days(starter, 0, 7, 60)
    assert steady.get("/me/train")["nudge"] is None and starter.get("/me/train")["nudge"] is None
    assert "more this week" in jump.get("/me/train")["nudge"]


def test_training_badges_reward_habit_not_volume(new_person, today):
    def have(p):
        return {b["key"] for b in p.get("/me/badges")["badges"] if b["earned_on"]}

    p, heavy = new_person(), new_person()
    for k in ("run", "yoga", "gym", "cricket_spin"):
        log(p, today, k, 10)
    assert "mix5" not in have(p)
    log(p, today, "dance", 10)
    assert "mix5" in have(p) and "weeks8" not in have(p)
    monday = today - timedelta(days=today.weekday())
    add(*[Activity(user_id=heavy.id, day=monday - timedelta(days=1 + i), workout_minutes=600) for i in range(49)])
    assert "weeks8" not in have(heavy)  # 7 weeks of training every day is still 7 weeks
    add(*[Activity(user_id=p.id, day=monday - timedelta(days=7 * n - i), workout_minutes=15) for n in range(1, 9) for i in (0, 2)])
    assert "weeks8" in have(p)
    add(*[RestDay(user_id=p.id, day=monday - timedelta(days=7 * n - 1)) for n in range(1, 5)])
    assert "rest4" in have(p)
    add(*[RestDay(user_id=heavy.id, day=monday - timedelta(days=7 * n - 1)) for n in range(1, 5)])
    assert "rest4" not in have(heavy)  # those weren't restful


def test_what_the_coach_is_told(new_person, today):
    p = new_person()
    p.put("/me/train/settings", {"level": "hardcore", "favourites": ["cricket_pace"]})
    log(p, today, "cricket_pace", 45, effort=8, note="knee hurts")
    week = [{"activity": "Nets", "minutes": 40}] * 7
    add(Plan(user_id=p.id, status="active", title="T", started_on=today, data_json=__import__("json").dumps(
        {"title": "T", "week": week, "daily_calories": 2000, "protein_g": 90, "water_glasses": 10, "steps": 8000})))
    with SessionLocal() as db:
        u = db.get(User, p.id)
        text = _training_text(db, u, workouts.tracking._profile(db, u))
        assert "hardcore" in text and "Fast bowling" in text and "paused" not in text
        assert "Fast bowling 45 min (hard)" in _day_text(db, u, today) and "knee" not in _day_text(db, u, today)
        assert todays_move(db, u) == "Nets, 40 min"
    p.put(f"/me/train/rest/{today}", {"on": True})
    with SessionLocal() as db:
        assert todays_move(db, db.get(User, p.id)) == "Rest day"
    p.put("/me/train/pause", {"on": True})
    with SessionLocal() as db:
        u = db.get(User, p.id)
        assert todays_move(db, u) is None and "paused" in _day_text(db, u, today)
        assert "paused" in _training_text(db, u, workouts.tracking._profile(db, u))


def test_removing_an_account_removes_training(boss, new_person, today):
    p = new_person()
    log(p, today)
    p.put("/me/train/settings", {"level": "easy"})
    p.put(f"/me/train/rest/{today}", {"on": True})
    p.put("/me/train/pause", {"on": True})
    boss.call("DELETE", f"/admin/users/{p.id}")
    with SessionLocal() as db:
        for table in (Workout, TrainingSettings, RestDay, TrainingPause, Activity, HealthProfile):
            assert not db.scalar(select(func.count()).select_from(table).where(table.user_id == p.id)), table
    assert training.MAX_REST_A_WEEK == 2
