"""Streaks.

Group streak 🔥: a day counts when BOTH are true for the group that day:
  1. the group reaches at least 50% of its goal together
     - water groups: everyone's glasses added up vs everyone's daily targets added up
     - challenge groups: the average share of today's checklist ticked by those who joined
  2. every member shared at least one meal photo in the group chat
It's recorded the moment it happens (and announced in the chat), so the streak is just
"how many recorded days in a row".

Personal streak: days in a row YOU hit your own goal (your glasses target; in a challenge
group, your full checklist; that one lives on the challenge board).
"""
import logging
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import OWNER, ChatMessage, Group, GroupChallenge, GroupStreakDay, Intake, User
from .reminders import user_today

log = logging.getLogger("streaks")
GROUP_GOAL_SHARE = 0.5


def _owner(group: Group) -> User:
    return next((m.user for m in group.memberships if m.role == OWNER), group.memberships[0].user)


def _utc_bounds(owner: User, day: date):
    tz = ZoneInfo(owner.timezone or "UTC")
    start = datetime.combine(day, time.min, tz).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    return start, start + timedelta(days=1)


def today_status(db: Session, group: Group) -> dict:
    owner = _owner(group)
    day = user_today(owner)
    people = [m.user for m in group.memberships]
    challenge = db.get(GroupChallenge, group.id)
    pct, kind = None, "water"
    if challenge:
        from .goals import progress
        from .social import _linked_goal
        shares = []
        for u in people:
            g = _linked_goal(db, u.id, group.id)
            if g:
                p = progress(db, u, g)
                shares.append(p["today_done"] / p["today_total"] if p["today_total"] else 0)
        if shares:
            pct, kind = sum(shares) / len(shares), "challenge"
    if pct is None:
        ids = [u.id for u in people]
        drank = {i.user_id: i.glasses for i in db.scalars(select(Intake).where(Intake.user_id.in_(ids), Intake.day == day))}
        target = sum(u.daily_target for u in people) or 1
        pct = min(1.0, sum(min(drank.get(u.id, 0), u.daily_target) for u in people) / target)
    start, end = _utc_bounds(owner, day)
    shared = set(db.scalars(select(ChatMessage.user_id).where(
        ChatMessage.group_id == group.id, ChatMessage.kind == "photo",
        ChatMessage.created_at >= start, ChatMessage.created_at < end)))
    missing = [u for u in people if u.id not in shared]
    return {
        "day": day.isoformat(), "kind": kind, "pct": round(pct * 100), "need_pct": round(GROUP_GOAL_SHARE * 100),
        "photos": len(people) - len(missing), "people": len(people),
        "missing": [{"id": u.id, "name": (u.name.split() or ["Someone"])[0]} for u in missing],
        "met": pct >= GROUP_GOAL_SHARE and not missing,
    }


def group_streak(db: Session, group: Group) -> int:
    today = user_today(_owner(group))
    days = set(db.scalars(select(GroupStreakDay.day).where(
        GroupStreakDay.group_id == group.id, GroupStreakDay.day >= today - timedelta(days=400))))
    d = today if today in days else today - timedelta(days=1)
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def check_group(db: Session, group: Group) -> None:
    """Call after anything that could complete today's streak (water, photos, ticks)."""
    try:
        status = today_status(db, group)
        day = date.fromisoformat(status["day"])
        if not status["met"] or db.scalar(select(GroupStreakDay).where(
                GroupStreakDay.group_id == group.id, GroupStreakDay.day == day)):
            return
        db.add(GroupStreakDay(group_id=group.id, day=day))
        db.commit()
        n = group_streak(db, group)
        what = "ticked" if status["kind"] == "challenge" else "of the group goal"
        text = (f"🔥 Group streak: {n} day{'s' if n != 1 else ''}! Everyone shared their plate and you hit "
                f"{status['pct']}% {what} together.")
        if n in (3, 7, 14, 21, 30, 50, 75, 100):
            text += " That's a big one 🎉"
        db.add(ChatMessage(group_id=group.id, user_id=None, kind="cheer", text=text))
        db.commit()
    except Exception as exc:  # a streak hiccup must never break saving water or photos
        db.rollback()
        log.warning("Streak check failed for group %s: %s", group.id, exc)


def check_user_groups(db: Session, user: User) -> None:
    for m in list(user.memberships):
        check_group(db, m.group)


def water_streak(db: Session, user: User, today: Optional[date] = None) -> int:
    """Days in a row this person hit their own glasses goal (today counts once it's hit)."""
    today = today or user_today(user)
    rows = {i.day: i.glasses for i in db.scalars(select(Intake).where(
        Intake.user_id == user.id, Intake.day >= today - timedelta(days=365)))}
    d = today if rows.get(today, 0) >= user.daily_target else today - timedelta(days=1)
    n = 0
    while rows.get(d, 0) >= user.daily_target:
        n += 1
        d -= timedelta(days=1)
    return n
