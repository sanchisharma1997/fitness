"""Choosing a plan and the day it starts. Claude isn't called: the options are put in the database."""
import json
from datetime import timedelta

from app.db import SessionLocal
from app.models import Plan

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def option(person, title="Easy start", glasses=9, steps=7000):
    data = {"title": title, "tagline": "t", "best_for": "b", "daily_calories": 1900, "protein_g": 70,
            "water_glasses": glasses, "steps": steps, "sample_day": {}, "meal_ideas": [], "tips": [],
            "week": [{"day": d, "activity": "Walk", "minutes": 30, "how": "h"} for d in DAYS]}
    with SessionLocal() as db:
        p = Plan(user_id=person.id, status="option", title=title, data_json=json.dumps(data))
        db.add(p)
        db.commit()
        return p.id


def arrive(person, day):
    """Pretend the waiting plan's start date has come."""
    with SessionLocal() as db:
        db.query(Plan).filter(Plan.user_id == person.id, Plan.status == "next").one().started_on = day
        db.commit()


def water_goal(person):
    return person.get("/me")["user"]["daily_target"]


def test_starts_today_unless_told_otherwise(new_person, today):
    p = new_person()
    p.post(f"/me/plan/{option(p)}/choose")
    out = p.get("/me/plan")
    assert out["day_number"] == 1 and out["plan"]["started_on"] == today.isoformat() and out["next"] is None
    assert water_goal(p) == 9


def test_later_start_waits_then_begins(new_person, today):
    p = new_person()
    before = water_goal(p)
    p.post(f"/me/plan/{option(p, 'First', 8)}/choose")
    monday = (today + timedelta(days=5)).isoformat()
    spare = option(p, "Spare")
    p.post(f"/me/plan/{option(p, 'Second', 12, 9000)}/choose", {"start": monday})
    out = p.get("/me/plan")
    assert (out["plan"]["title"], out["next"]["title"], out["next"]["started_on"]) == ("First", "Second", monday)
    assert out["options"] == [] and spare and water_goal(p) == 8 != before
    arrive(p, today - timedelta(days=1))  # they didn't open the app on the day itself
    assert water_goal(p) == 12  # the very first screen already has the new goal
    out = p.get("/me/plan")
    assert (out["plan"]["title"], out["day_number"], out["next"]) == ("Second", 2, None)
    assert p.get("/me/health")["profile"]["step_goal"] == 9000


def test_move_or_cancel_the_date(new_person, today):
    p = new_person()
    goal = water_goal(p)
    pid = option(p)
    p.post(f"/me/plan/{pid}/choose", {"start": (today + timedelta(days=3)).isoformat()})
    later = (today + timedelta(days=10)).isoformat()
    assert p.post(f"/me/plan/{pid}/choose", {"start": later})["started_on"] == later
    p.call("DELETE", "/me/plan/next")
    out = p.get("/me/plan")
    assert out["plan"] is None and out["next"] is None and water_goal(p) == goal


def test_dates_and_owners_are_checked(new_person, today):
    p, other = new_person(), new_person("Other")
    pid = option(p)
    for bad in (today - timedelta(days=1), today + timedelta(days=61)):
        p.post(f"/me/plan/{pid}/choose", {"start": bad.isoformat()}, status=400)
    p.post(f"/me/plan/{pid}/choose", {"start": "soon"}, status=422)
    other.post(f"/me/plan/{pid}/choose", {"start": today.isoformat()}, status=404)
    p.post(f"/me/plan/{pid}/choose", {"start": today.isoformat()})
    p.post(f"/me/plan/{pid}/choose", status=404)  # already running
