"""Daily scores, personal streaks and shields.

A day is good when you meet at least 60% of the goals you chose (3 of 5, 2 of 3, 1 of 1).
  - A streak is good days in a row. Every 7th good day in it earns a shield (keep up to 2).
  - A missed day uses up a shield, if there is one, and the streak carries on. If not, it starts again.
    Your best streak and your total of good days are never lost.
  - Today never breaks a streak: there's still time.

Only each day's result is stored (day_scores), never the streak. So filling in a forgotten day mends the
streak, and changing a goal later doesn't rewrite the past.

Groups see "4 of 5" and the streak, never which goal was missed. Alcohol and body measurements aren't goals
(see tracking.py), so they can't count here.
"""
import logging
import math
from datetime import date, timedelta
from typing import Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import tracking
from .auth import current_user
from .db import get_db
from .models import Activity, DayScore, FoodEntry, Intake, SleepLog, User
from .reminders import user_today

log = logging.getLogger("scores")
router = APIRouter(prefix="/api/me")

GOOD_SHARE = 0.6
SHIELD_EVERY = 7
MAX_SHIELDS = 2
ONE = timedelta(days=1)


def needed(total: int) -> int:
    return max(1, math.ceil(total * GOOD_SHARE - 1e-9))


def walk(good: Dict[date, bool], today: date) -> dict:
    """Go through the days in order and work out the streak. Groups use this too (streaks.py)."""
    run = best = shields = 0
    states = {}  # day -> good / shield / missed / open
    days = [d for d, ok in good.items() if ok and d <= today]
    d = min(days) if days else today
    while d <= today:
        if good.get(d):
            run += 1
            best = max(best, run)
            if run % SHIELD_EVERY == 0:
                shields = min(MAX_SHIELDS, shields + 1)
            states[d] = "good"
        elif d == today:
            states[d] = "open"
        elif run and shields:
            shields -= 1
            states[d] = "shield"
        else:
            run = 0
            states[d] = "missed"
        d += ONE
    return {"current": run, "best": best, "good_days": len(days), "shields": shields, "states": states}


# ---------- keeping day_scores up to date ----------

def _save(db: Session, user: User, day: date, water_counts: bool) -> None:
    g = tracking.day_goals(db, user, day)
    water = next(x["met"] for x in g["goals"] if x["key"] == "water")
    tracking._upsert(db, DayScore, {"user_id": user.id, "day": day}, {
        "met": g["met"], "total": g["total"], "water_counts": water_counts,
        "good": g["met"] >= needed(g["total"]) or (water_counts and water)})


def _first_time(db: Session, user: User, today: date) -> None:
    """Score the days from before scores existed. Streaks were about water only then,
    so on those days reaching the water goal is enough: nobody loses a streak they had."""
    since = today - timedelta(days=60)
    days = set()
    for table in (Intake, FoodEntry, Activity, SleepLog):
        days |= set(db.scalars(select(table.day).where(table.user_id == user.id, table.day >= since, table.day < today)))
    for d in sorted(days):
        _save(db, user, d, water_counts=True)


def refresh(db: Session, user: User, day: date) -> None:
    today = user_today(user)
    if not db.scalar(select(DayScore.id).where(DayScore.user_id == user.id).limit(1)):
        _first_time(db, user, today)
    row = db.scalar(select(DayScore).where(DayScore.user_id == user.id, DayScore.day == day))
    _save(db, user, day, water_counts=bool(row and row.water_counts))


def logged(db: Session, user: User, day: date) -> None:
    """Call after anything that can change a day's goals: a glass, food, steps, sleep, vitamins or a setting."""
    try:
        refresh(db, user, day)
    except Exception as exc:  # a scoring hiccup must never break saving someone's log
        db.rollback()
        log.warning("Score check failed for user %s: %s", user.id, exc)
    if day == user_today(user):
        from .goals import cheer_challenges
        from .streaks import check_user_groups
        cheer_challenges(db, user, day)
        check_user_groups(db, user)


# ---------- reading them ----------

def _good_days(db: Session, users: List[User]) -> Dict[int, Dict[date, bool]]:
    out: Dict[int, Dict[date, bool]] = {u.id: {} for u in users}
    for uid, day, good in db.execute(select(DayScore.user_id, DayScore.day, DayScore.good).where(
            DayScore.user_id.in_(list(out)))):
        out[uid][day] = good
    return out


def make_ready(db: Session, users: List[User]) -> None:
    """Everyone has a row for today, even if they haven't opened the app yet."""
    ids = [u.id for u in users]
    have = set(db.execute(select(DayScore.user_id, DayScore.day).where(
        DayScore.user_id.in_(ids), DayScore.day >= min(user_today(u) for u in users))).tuples())
    for u in users:
        if (u.id, user_today(u)) not in have:
            refresh(db, u, user_today(u))


def for_group(db: Session, users: List[User]) -> Dict[int, dict]:
    """What a group may see about each person today: how many goals, and their streak. Nothing else."""
    make_ready(db, users)
    good = _good_days(db, users)
    out = {}
    for u in users:
        today = user_today(u)
        row = db.scalar(select(DayScore).where(DayScore.user_id == u.id, DayScore.day == today))
        out[u.id] = {"met": row.met, "total": row.total, "good": row.good, "streak": walk(good[u.id], today)["current"]}
    return out


def week_scores(db: Session, users: List[User], monday: date) -> list:
    make_ready(db, users)
    rows = db.scalars(select(DayScore).where(
        DayScore.user_id.in_([u.id for u in users]), DayScore.day >= monday, DayScore.day <= monday + timedelta(days=6)))
    return [{"user_id": r.user_id, "day": r.day.isoformat(), "met": r.met, "total": r.total} for r in rows]


@router.get("/streak")
def my_streak(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    refresh(db, user, today)
    row = db.scalar(select(DayScore).where(DayScore.user_id == user.id, DayScore.day == today))
    w = walk(_good_days(db, [user])[user.id], today)
    states = w.pop("states")
    from .badges import for_streak_card
    return {**w, "badges": for_streak_card(db, user), "today": {"met": row.met, "total": row.total, "need": needed(row.total), "good": row.good},
            "to_next_shield": SHIELD_EVERY - w["current"] % SHIELD_EVERY if w["shields"] < MAX_SHIELDS else None,
            "days": [{"day": d.isoformat(), "state": states.get(d, "none")}
                     for d in (today - timedelta(days=i) for i in range(6, -1, -1))]}
