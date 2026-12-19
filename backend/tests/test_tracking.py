from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AlcoholLog, BodyMeasurement, HabitSettings, HealthProfile, SleepLog, Supplement, SupplementLog

FOOD = {"meal": "lunch", "text": "dal", "items": [{"name": "dal", "calories": 600, "protein_g": 60, "fiber_g": 31}]}


def test_a_full_day_meets_every_goal(new_person, today):
    p = new_person()
    g = p.goals(today)
    assert list(g) == ["water", "protein", "fiber", "move", "sleep"] and not any(x["met"] for x in g.values())
    assert g["protein"]["target"] == 56 and g["sleep"]["target"] == 420  # 70 kg x 0.8
    p.put(f"/me/intake/{today}", {"glasses": 10})
    p.post("/me/food", {"day": str(today), **FOOD})
    p.put(f"/me/activity/{today}", {"steps": 100, "workout_minutes": 30})  # a workout is enough without the steps
    p.put(f"/me/sleep/{today}", {"minutes": 420})
    r = p.get(f"/me/track/{today}")
    assert (r["met"], r["total"]) == (5, 5)


def test_no_protein_goal_until_we_know_the_body_details(new_person, today):
    p = new_person(adult=False)
    assert "protein" not in p.goals(today)
    p.put("/me/habits", {"protein_goal_g": 80})
    assert p.goals(today)["protein"]["target"] == 80


def test_teenagers_get_a_longer_sleep_goal(new_person, today):
    p = new_person(adult=False)
    p.put("/me/health", {"height_cm": 160, "weight_kg": 50, "age": 15})
    assert p.goals(today)["sleep"]["target"] == 480


def test_goals_can_be_hidden_but_water_stays(new_person, today):
    p = new_person()
    p.put("/me/habits", {"hidden": ["sleep", "move", "fiber"], "sleep_goal_min": 450})
    assert list(p.goals(today)) == ["water", "protein"]
    p.put("/me/habits", {"hidden": ["water"]}, status=422)
    p.put("/me/habits", {"sleep_goal_min": 120}, status=422)


def test_sleep_can_be_changed_and_cleared(new_person, today, ago):
    p = new_person()
    for m in (400, 450, 0):
        p.put(f"/me/sleep/{today}", {"minutes": m})
        assert p.get(f"/me/track/{today}")["sleep_minutes"] == m
    p.put(f"/me/sleep/{ago(-1)}", {"minutes": 400}, status=400)
    p.put(f"/me/sleep/{ago(61)}", {"minutes": 400}, status=400)
    p.put(f"/me/sleep/{today}", {"minutes": 2000}, status=422)


def test_vitamins(new_person, today, ago):
    p = new_person()
    assert "vitamins" not in p.goals(today)  # nothing to take, so nothing to miss
    daily = p.post("/me/supplements", {"name": " Vitamin D ", "detail": "after lunch"})
    assert daily["name"] == "Vitamin D"
    other_day = (today.weekday() + 1) % 7
    weekly = p.post("/me/supplements", {"name": "B12", "weekdays": [other_day]})
    assert p.goals(today)["vitamins"]["target"] == 1 and "vitamins" not in p.goals(ago(1))
    for _ in range(2):  # ticking twice is fine
        p.put(f"/me/supplements/{daily['id']}/day/{today}", {"taken": True})
    assert p.goals(today)["vitamins"]["met"]
    p.put(f"/me/supplements/{weekly['id']}/day/{today}", {"taken": True}, status=400)
    p.put(f"/me/supplements/{daily['id']}/day/{today}", {"taken": False})
    assert not p.goals(today)["vitamins"]["met"]
    p.call("DELETE", f"/me/supplements/{daily['id']}")
    assert "vitamins" not in p.goals(today) and len(p.get("/me/supplements")) == 1
    p.post("/me/supplements", {"name": "   "}, status=422)
    p.post("/me/supplements", {"name": "x", "weekdays": []}, status=422)
    p.post("/me/supplements", {"name": "x", "weekdays": [9]}, status=422)


def test_removing_a_vitamin_keeps_past_days(new_person, today, ago):
    p = new_person()
    sid = p.post("/me/supplements", {"name": "Iron"})["id"]
    with SessionLocal() as db:
        db.get(Supplement, sid).started_on = today.replace(year=today.year - 1, day=1)
        db.commit()
    p.put(f"/me/supplements/{sid}/day/{ago(1)}", {"taken": True})
    p.call("DELETE", f"/me/supplements/{sid}")
    assert p.goals(ago(1))["vitamins"]["met"] and "vitamins" not in p.goals(today)


def test_alcohol_is_for_adults_opt_in_and_never_a_goal(new_person, today, ago):
    unknown = new_person(adult=False)
    unknown.put("/me/habits", {"alcohol_on": True}, status=400)
    teen = new_person(adult=False)
    teen.put("/me/health", {"age": 16})
    teen.put("/me/habits", {"alcohol_on": True}, status=400)
    p = new_person()
    assert p.get(f"/me/track/{today}")["alcohol"] is None
    p.put(f"/me/alcohol/{today}", {"drinks": 1}, status=400)
    p.put("/me/habits", {"alcohol_on": True})
    before = p.goals(today)
    p.put(f"/me/alcohol/{ago(2)}", {"drinks": 1.5})
    p.put(f"/me/alcohol/{today}", {"drinks": 0})
    assert p.get(f"/me/track/{today}")["alcohol"] == {"drinks": 0, "last_7_days": 1.5}
    assert p.goals(today) == before
    p.put(f"/me/alcohol/{today}", {"drinks": None})
    assert p.get(f"/me/track/{today}")["alcohol"]["drinks"] is None
    p.put("/me/health", {"age": 16})  # age corrected: it goes away
    assert p.get(f"/me/track/{today}")["alcohol"] is None and not p.get("/me/habits")["alcohol_on"]


def history(p, kind):
    return [(x["day"], x["value"]) for k in p.get("/me/measurements")["kinds"] if k["key"] == kind for x in k["history"]]


def test_measurements(new_person, today, ago):
    p = new_person()
    goals = p.goals(today)
    p.put(f"/me/measurements/{ago(30)}", {"values": {"waist": 90.04, "chest": 100}})
    p.put(f"/me/measurements/{today}", {"values": {"waist": 88, "thigh": 55}})
    assert history(p, "waist") == [(ago(30), 90.0), (str(today), 88.0)]
    assert p.goals(today) == goals  # never a goal
    r = p.put(f"/me/measurements/{today}", {"values": {"waist": 80, "neck": 900}}, status=422)
    assert r["detail"] == "Neck should be between 15 and 80 cm" and history(p, "waist")[-1][1] == 88  # nothing half-saved
    p.put(f"/me/measurements/{today}", {"values": {"nose": 5}}, status=422)
    p.put(f"/me/measurements/{ago(-1)}", {"values": {"waist": 80}}, status=400)
    p.put(f"/me/measurements/{today}", {"values": {"waist": None}})
    assert len(history(p, "waist")) == 1


def test_weight_is_one_history_everywhere(new_person, today, ago):
    p = new_person()
    weight = lambda: p.get("/me/health")["profile"]["weight_kg"]  # noqa: E731
    p.put(f"/me/measurements/{ago(400)}", {"values": {"weight": 95}})
    assert weight() == 70  # an old note isn't the newest weight
    p.put(f"/me/measurements/{today}", {"values": {"weight": 69}})
    assert weight() == 69
    goal = p.post("/me/goals", {"program": "lose"})["id"]
    p.put(f"/me/goals/{goal}/day/{today}", {"checks": {}, "weight_kg": 68.5})
    assert weight() == 68.5 and history(p, "weight") == [(ago(400), 95.0), (str(today), 68.5)]


def test_old_profile_weight_is_kept_when_it_changes(new_person, today, ago):
    p = new_person()
    with SessionLocal() as db:  # someone from before this feature: a profile weight, no history
        db.query(BodyMeasurement).filter_by(user_id=p.id).delete()
        prof = db.scalar(select(HealthProfile).where(HealthProfile.user_id == p.id))
        prof.updated_at = prof.updated_at.replace(year=prof.updated_at.year - 1, day=1)
        old = prof.updated_at.date().isoformat()
        db.commit()
    p.put("/me/health", {"height_cm": 170, "weight_kg": 65, "age": 30})
    assert history(p, "weight") == [(old, 70.0), (str(today), 65.0)]


def every_value(x):
    """Every single value in a reply, however deep. (Searching the text would also match random emails and times.)"""
    if isinstance(x, (dict, list)):
        for v in x.values() if isinstance(x, dict) else x:
            yield from every_value(v)
    else:
        yield x


def test_nobody_else_can_see_or_change_it(new_person, boss, group, today):
    p, other = new_person("Mia"), new_person("Raj")
    p.put("/me/habits", {"alcohol_on": True})
    sid = p.post("/me/supplements", {"name": "SECRETPILL"})["id"]
    p.put(f"/me/measurements/{today}", {"values": {"waist": 87.6}})
    p.put(f"/me/alcohol/{today}", {"drinks": 7.5})
    p.put(f"/me/sleep/{today}", {"minutes": 437})
    mine = [p.get(x) for x in (f"/me/track/{today}", "/me/supplements", "/me/measurements")]
    assert {"SECRETPILL", 87.6, 7.5, 437} <= set(every_value(mine))  # the check below can really find them
    for who in (other, boss):
        who.put(f"/me/supplements/{sid}", {"name": "x"}, status=404)
        who.put(f"/me/supplements/{sid}/day/{today}", {"taken": True}, status=404)
        who.call("DELETE", f"/me/supplements/{sid}", status=404)
        seen = [who.get(x) for x in (f"/groups/{group[0]}", f"/groups/{group[0]}/streak", f"/groups/{group[0]}/challenge",
                                     f"/groups/{group[0]}/chat", f"/me/track/{today}", "/me/supplements", "/me/measurements")]
        seen += [boss.get("/admin/users")]
        assert not {"SECRETPILL", 87.6, 7.5, 437} & set(every_value(seen))


def test_quick_taps_at_the_same_time(new_person, today):
    p = new_person()
    sid = p.post("/me/supplements", {"name": "Zinc"})["id"]
    with ThreadPoolExecutor(8) as ex:
        jobs = [ex.submit(p.put, f"/me/supplements/{sid}/day/{today}", {"taken": True}) for _ in range(8)]
        jobs += [ex.submit(p.put, f"/me/sleep/{today}", {"minutes": 400 + i}) for i in range(8)]
        for j in jobs:
            j.result()
    assert p.goals(today)["vitamins"]["met"]


def test_week_includes_fibre_and_sleep(new_person, today):
    p = new_person()
    p.post("/me/food", {"day": str(today), **FOOD})
    p.put(f"/me/sleep/{today}", {"minutes": 430})
    last = p.get("/me/health/week")["days"][-1]
    assert last["fiber_g"] == 31 and last["sleep_minutes"] == 430


@pytest.mark.filterwarnings("ignore:DELETE statement")
def test_removing_a_person_removes_everything(new_person, boss, today):
    p = new_person()
    p.put("/me/habits", {"alcohol_on": True})
    sid = p.post("/me/supplements", {"name": "Iron"})["id"]
    p.put(f"/me/supplements/{sid}/day/{today}", {"taken": True})
    p.put(f"/me/alcohol/{today}", {"drinks": 1})
    p.put(f"/me/sleep/{today}", {"minutes": 400})
    boss.call("DELETE", f"/admin/users/{p.id}")
    with SessionLocal() as db:
        for t in (HabitSettings, SleepLog, AlcoholLog, BodyMeasurement, Supplement):
            assert not db.scalars(select(t).where(t.user_id == p.id)).all()
        assert not db.scalars(select(SupplementLog).where(SupplementLog.supplement_id == sid)).all()
