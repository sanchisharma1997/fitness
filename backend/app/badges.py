"""Achievements: badges people collect, and may show to their groups.

Rules for adding one:
  - Never reward weight, body measurements, alcohol, eating little, or taking tablets.
  - Totals cap what one day can add, so nobody gains by drinking or walking far too much in a day.
  - Training badges are for trying things, coming back each week and resting. Never for how much or how heavy.
  - A badge is kept for good, even if the log that earned it is changed later.
  - Groups see only the badges a person chooses to show. Some of them hint at private logs.

Badges are checked when the person opens Today, logs something there, or opens their badges.
"""
import logging
from collections import defaultdict
from datetime import date, timedelta
from functools import cached_property
from typing import Dict, List, NamedTuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import scores, tracking, workouts
from .auth import current_user
from .db import get_db
from .models import (Activity, ChatMessage, DayScore, EarnedBadge, FoodEntry, Group, GroupStreakDay, HabitSettings,
                     HealthProfile, Intake, Membership, SleepLog, User)
from .reminders import user_today

log = logging.getLogger("badges")
router = APIRouter(prefix="/api/me")

MAX_SHOWN = 3
MOST_GLASSES = 16  # the most one day adds to the water total
MOST_STEPS = 30000


class Stats:
    """Everything the badges count. Each number is only worked out if a badge still needs it."""

    def __init__(self, db: Session, user: User):
        self.db, self.user, self.today = db, user, user_today(user)

    @cached_property
    def walk(self) -> dict:
        return scores.walk(scores._good_days(self.db, [self.user])[self.user.id], self.today)

    @cached_property
    def comeback(self) -> int:
        """Best run of days since a streak of 3 or more was broken."""
        run = best = 0
        broken = False
        for _, state in sorted(self.walk["states"].items()):
            if state == "good":
                run += 1
                best = max(best, run if broken else 0)
            elif state == "missed":
                broken = broken or run >= 3
                run = 0
        return best

    @cached_property
    def full_days(self) -> int:
        return self.db.scalar(select(func.count()).select_from(DayScore).where(
            DayScore.user_id == self.user.id, DayScore.total >= 3, DayScore.met == DayScore.total))

    @cached_property
    def water(self) -> list:
        return self.db.execute(select(Intake.glasses, Intake.teas).where(Intake.user_id == self.user.id)).all()

    @cached_property
    def activity(self) -> list:
        return self.db.execute(select(Activity.steps, Activity.workout_minutes).where(Activity.user_id == self.user.id)).all()

    @property
    def steps(self) -> int:
        return sum(min(a.steps, MOST_STEPS) for a in self.activity)

    @cached_property
    def active_weeks(self) -> int:
        """Weeks with a workout on at least 2 days. A third or a seventh day adds nothing."""
        days: Dict[date, int] = defaultdict(int)
        for d in self.db.scalars(select(Activity.day).where(
                Activity.user_id == self.user.id, Activity.workout_minutes >= 10)):
            days[d - timedelta(days=d.weekday())] += 1
        return sum(n >= 2 for n in days.values())

    @cached_property
    def aims(self) -> dict:
        p = self.db.scalar(select(HealthProfile).where(HealthProfile.user_id == self.user.id))
        return tracking.targets(self.user, p, self.db.get(HabitSettings, self.user.id))

    @cached_property
    def good_nights(self) -> int:
        return self.db.scalar(select(func.count()).select_from(SleepLog).where(
            SleepLog.user_id == self.user.id, SleepLog.minutes >= self.aims["sleep"]))

    @cached_property
    def fiber_by_day(self) -> list:
        return list(self.db.scalars(select(func.sum(FoodEntry.fiber_g)).where(
            FoodEntry.user_id == self.user.id).group_by(FoodEntry.day)))

    @cached_property
    def memberships(self) -> List[Membership]:
        return list(self.db.scalars(select(Membership).where(Membership.user_id == self.user.id)))

    @property
    def biggest_group(self) -> int:
        return max((len(m.group.memberships) for m in self.memberships), default=0)

    @cached_property
    def plates(self) -> int:
        return self.db.scalar(select(func.count()).select_from(ChatMessage).where(
            ChatMessage.user_id == self.user.id, ChatMessage.kind == "photo"))

    @cached_property
    def group_streak(self) -> int:
        """Best streak of any of their groups, counting only the days since they joined it."""
        best = 0
        for m in self.memberships:
            days = self.db.scalars(select(GroupStreakDay.day).where(
                GroupStreakDay.group_id == m.group_id, GroupStreakDay.day >= m.joined_at.date()))
            best = max(best, scores.walk({d: True for d in days}, self.today)["best"])
        return best

    @cached_property
    def crowns(self) -> int:
        """Weekly crowns in the last 4 finished weeks. Enough to spot one: the badge is then kept."""
        monday = self.today - timedelta(days=self.today.weekday())
        return sum(self.user.id in _winners(self.db, m.group, monday - timedelta(days=7 * n))
                   for m in self.memberships for n in range(1, 5)
                   if m.joined_at.date() < monday - timedelta(days=7 * (n - 1)))


def _winners(db: Session, group: Group, monday: date) -> set:
    """Who won a finished week: the biggest share of their own goals, then the most glasses (as on the group page)."""
    ids = [m.user_id for m in group.memberships]
    if len(ids) < 2:
        return set()
    week = (monday, monday + timedelta(days=6))
    share: Dict[int, float] = defaultdict(float)
    for r in db.scalars(select(DayScore).where(DayScore.user_id.in_(ids), DayScore.day.between(*week))):
        share[r.user_id] += r.met / r.total if r.total else 0
    glasses = dict(db.execute(select(Intake.user_id, func.sum(Intake.glasses)).where(
        Intake.user_id.in_(ids), Intake.day.between(*week)).group_by(Intake.user_id)).tuples().all())
    ranks = {uid: (round(share[uid], 6), int(glasses.get(uid, 0))) for uid in ids if share[uid] > 0}
    return {uid for uid, r in ranks.items() if r == max(ranks.values())}


class Badge(NamedTuple):
    key: str
    emoji: str
    name: str
    how: str
    section: str
    target: int
    value: object  # Stats -> number
    unit: str = ""


BADGES = [
    Badge("spark", "🔥", "First spark", "Have 1 good day", "Streaks", 1, lambda s: s.walk["good_days"], "days"),
    Badge("streak3", "🎯", "Hat-trick", "Keep a 3-day streak", "Streaks", 3, lambda s: s.walk["best"], "days"),
    Badge("streak7", "🗓️", "Week warrior", "Keep a 7-day streak", "Streaks", 7, lambda s: s.walk["best"], "days"),
    Badge("streak30", "🚀", "Unstoppable", "Keep a 30-day streak", "Streaks", 30, lambda s: s.walk["best"], "days"),
    Badge("streak100", "🦄", "Living legend", "Keep a 100-day streak", "Streaks", 100, lambda s: s.walk["best"], "days"),
    Badge("comeback", "🦘", "Bounce back", "Lose a streak, then get back to 3 days", "Streaks", 3, lambda s: s.comeback, "days"),
    Badge("good50", "🏅", "Fifty and fabulous", "Have 50 good days. They don't need to be in a row", "Streaks", 50,
          lambda s: s.walk["good_days"], "days"),
    Badge("full1", "🏠", "Full house", "Meet every goal in a day", "Daily goals", 1, lambda s: s.full_days, "days"),
    Badge("full10", "🎪", "Show-off", "Meet every goal on 10 days", "Daily goals", 10, lambda s: s.full_days, "days"),
    Badge("sleep7", "😴", "Sweet dreams", "Sleep enough on 7 nights", "Daily goals", 7, lambda s: s.good_nights, "nights"),
    Badge("meals7", "🍛", "Plate pal", "Log your food on 7 days", "Daily goals", 7, lambda s: len(s.fiber_by_day), "days"),
    Badge("fiber7", "🥦", "Green machine", "Reach your fibre goal on 7 days", "Daily goals", 7,
          lambda s: sum(f >= s.aims["fiber"] for f in s.fiber_by_day), "days"),
    Badge("sip", "💧", "First sip", "Log your first glass", "Water and moving", 1, lambda s: sum(w.glasses for w in s.water), "glasses"),
    Badge("bathtub", "🛁", "Bathtub", "Drink 150 litres over time, a whole bathtub", "Water and moving", 150,
          lambda s: sum(min(w.glasses, MOST_GLASSES) for w in s.water) // 4, "L"),
    Badge("tea10", "🍵", "Tea party", "Have 10 herbal teas", "Water and moving", 10, lambda s: sum(w.teas for w in s.water), "teas"),
    Badge("moves10", "🕺", "Happy mover", "Work out on 10 days", "Water and moving", 10,
          lambda s: sum(a.workout_minutes >= 10 for a in s.activity), "days"),
    Badge("marathon", "👟", "Marathon feet", "Walk 55,000 steps over time, about a marathon", "Water and moving", 55000,
          lambda s: s.steps, "steps"),
    Badge("goat", "🐐", "Mountain goat", "Walk 500,000 steps over time", "Water and moving", 500000, lambda s: s.steps, "steps"),
    Badge("mix5", "🎨", "All-rounder", "Try 5 kinds of workout", "Training", 5, lambda s: workouts.variety(s.db, s.user), "kinds"),
    Badge("weeks8", "🧱", "Solid form", "Work out on 2 days or more in 8 different weeks", "Training", 8,
          lambda s: s.active_weeks, "weeks"),
    Badge("rest4", "🛌", "Rest is training", "Take 4 planned rest days", "Training", 4,
          lambda s: workouts.real_rests(s.db, s.user, s.today), "days"),
    Badge("squad", "🤝", "Squad up", "Be in a group of 3 or more", "Together", 3, lambda s: s.biggest_group, "people"),
    Badge("plate", "📸", "Dinner is served", "Share a meal photo with a group", "Together", 1, lambda s: s.plates, "photos"),
    Badge("together7", "🎆", "Better together", "Be part of a 7-day group streak", "Together", 7, lambda s: s.group_streak, "days"),
    Badge("crown", "👑", "Crowned", "Win a group's weekly crown", "Together", 1, lambda s: s.crowns, "wins"),
]
BY_KEY = {b.key: b for b in BADGES}


def _mine(db: Session, user: User) -> Dict[str, EarnedBadge]:
    return {e.badge: e for e in db.scalars(select(EarnedBadge).where(EarnedBadge.user_id == user.id))}


def award(db: Session, user: User) -> Dict[str, EarnedBadge]:
    """Give them every badge they've reached. Returns all the ones they have."""
    have = _mine(db, user)
    stats = Stats(db, user)
    won = [b.key for b in BADGES if b.key not in have and b.value(stats) >= b.target]
    for key in won:
        tracking._upsert(db, EarnedBadge, {"user_id": user.id, "badge": key}, {"earned_on": stats.today})
    return _mine(db, user) if won else have


def _face(key: str) -> dict:
    b = BY_KEY[key]
    return {"key": b.key, "emoji": b.emoji, "name": b.name, "how": b.how}


def for_streak_card(db: Session, user: User) -> dict:
    """Ones they haven't been told about yet, to celebrate on Today."""
    try:
        have = award(db, user)
    except Exception as exc:  # a badge hiccup must never hide someone's streak
        db.rollback()
        log.warning("Badge check failed for user %s: %s", user.id, exc)
        return {"earned": 0, "total": len(BADGES), "new": []}
    return {"earned": sum(k in BY_KEY for k in have), "total": len(BADGES),
            "new": [_face(b.key) for b in BADGES if b.key in have and not have[b.key].seen]}


def shown_by(db: Session, user_ids: List[int]) -> Dict[int, list]:
    """The badges each person chose to show, for their groups."""
    out: Dict[int, list] = {uid: [] for uid in user_ids}
    for e in db.scalars(select(EarnedBadge).where(EarnedBadge.user_id.in_(user_ids), EarnedBadge.shown.is_(True))
                        .order_by(EarnedBadge.id)):
        if e.badge in BY_KEY:
            out[e.user_id].append(_face(e.badge))
    return out


# ---------- routes ----------

class ShowIn(BaseModel):
    shown: bool


@router.get("/badges")
def my_badges(user: User = Depends(current_user), db: Session = Depends(get_db)):
    scores.refresh(db, user, user_today(user))
    have = award(db, user)
    stats = Stats(db, user)
    out = []
    for b in BADGES:
        e = have.get(b.key)
        out.append({**_face(b.key), "section": b.section, "target": b.target, "unit": b.unit,
                    "value": b.target if e else min(b.target, int(b.value(stats))),
                    "earned_on": e.earned_on.isoformat() if e else None, "shown": bool(e and e.shown)})
    return {"badges": out, "earned": sum(x["earned_on"] is not None for x in out), "max_shown": MAX_SHOWN,
            "new": [_face(b.key) for b in BADGES if b.key in have and not have[b.key].seen]}


@router.post("/badges/seen")
def seen_badges(user: User = Depends(current_user), db: Session = Depends(get_db)):
    for e in _mine(db, user).values():
        e.seen = True
    db.commit()
    return {"ok": True}


@router.put("/badges/{key}")
def show_badge(key: str, body: ShowIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    have = _mine(db, user)
    if key not in have or key not in BY_KEY:
        raise HTTPException(404, "You haven't earned that one yet.")
    if body.shown and not have[key].shown and sum(e.shown for k, e in have.items() if k in BY_KEY) >= MAX_SHOWN:
        raise HTTPException(400, f"You can show {MAX_SHOWN} badges. Take one down first.")
    have[key].shown = body.shown
    db.commit()
    return {"shown": body.shown}
