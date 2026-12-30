"""Streaks.

Group streak 🔥: a day counts when BOTH are true for the group that day:
  1. the group reaches at least 50% of its goal together
     - water groups: everyone's glasses added up vs everyone's daily targets added up
     - challenge groups: the average share of today's checklist ticked by those who joined
  2. at least half the members (rounded up) shared a meal photo in the group chat, so one busy or ill
     person can't break it for everyone
It's recorded the moment it happens (and announced in the chat).

Squads can be spread over the world, so a day means each person's OWN day: Monday counts what everyone did
on their Monday, and it stays open until Monday is over for the last of them.

Groups earn shields like people do: one every 7 streak days (up to 2), and each saves the streak on one
missed day. The app says a shield was used, never who missed.

Personal streaks and shields are in scores.py. A challenge's own streak lives on the challenge board.
"""
import logging
import math
from datetime import date, datetime, time, timedelta
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ChatMessage, Group, GroupChallenge, GroupStreakDay, Intake, User
from .reminders import local_day, user_today
from .scores import walk

log = logging.getLogger("streaks")
GROUP_GOAL_SHARE = 0.5
PHOTO_SHARE = 0.5


def _shared_photo(db: Session, group: Group, people: List[User], day: date) -> set:
    """Who shared a photo on that day, by their own clock."""
    zero = datetime.combine(day, time.min)  # a day starts up to 14 h before UTC's and ends up to 12 h after
    by_id = {u.id: u for u in people}
    rows = db.execute(select(ChatMessage.user_id, ChatMessage.created_at).where(
        ChatMessage.group_id == group.id, ChatMessage.kind == "photo",
        ChatMessage.created_at >= zero - timedelta(hours=14), ChatMessage.created_at < zero + timedelta(hours=36)))
    return {uid for uid, at in rows if uid in by_id and local_day(by_id[uid], at) == day}


def today_status(db: Session, group: Group, day: date) -> dict:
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
                p = progress(db, u, g, day)
                shares.append(p["today_done"] / p["today_total"] if p["today_total"] else 0)
        if shares:
            pct, kind = sum(shares) / len(shares), "challenge"
    if pct is None:
        ids = [u.id for u in people]
        drank = {i.user_id: i.glasses for i in db.scalars(select(Intake).where(Intake.user_id.in_(ids), Intake.day == day))}
        target = sum(u.daily_target for u in people) or 1
        pct = min(1.0, sum(min(drank.get(u.id, 0), u.daily_target) for u in people) / target)
    shared = _shared_photo(db, group, people, day)
    missing = [u for u in people if u.id not in shared]
    need = math.ceil(len(people) * PHOTO_SHARE)
    return {
        "day": day.isoformat(), "kind": kind, "pct": round(pct * 100), "need_pct": round(GROUP_GOAL_SHARE * 100),
        "photos": len(shared), "need_photos": need, "people": len(people),
        "missing": [{"id": u.id, "name": (u.name.split() or ["Someone"])[0]} for u in missing],
        "met": pct >= GROUP_GOAL_SHARE and len(shared) >= need,
    }


def group_run(db: Session, group: Group, without: Optional[date] = None) -> dict:
    """The group's streak and shields, by the same rules as personal ones (scores.walk)."""
    today = min(user_today(m.user) for m in group.memberships)  # nobody's day is cut short
    days = set(db.scalars(select(GroupStreakDay.day).where(GroupStreakDay.group_id == group.id))) - {without}
    w = walk({d: True for d in days}, today)
    w["saved_yesterday"] = w.pop("states").get(today - timedelta(days=1)) == "shield"
    return w


def check_group(db: Session, group: Group) -> None:
    """Call after anything that could complete today's streak (water, photos, ticks)."""
    try:
        for day in sorted({user_today(m.user) for m in group.memberships}):
            _check_day(db, group, day)
    except Exception as exc:  # a streak hiccup must never break saving water or photos
        db.rollback()
        log.warning("Streak check failed for group %s: %s", group.id, exc)


def _check_day(db: Session, group: Group, day: date) -> None:
    status = today_status(db, group, day)
    if not status["met"] or db.scalar(select(GroupStreakDay).where(
            GroupStreakDay.group_id == group.id, GroupStreakDay.day == day)):
        return
    db.add(GroupStreakDay(group_id=group.id, day=day))
    db.commit()
    run = group_run(db, group)
    n = run["current"]
    what = "ticked" if status["kind"] == "challenge" else "of the group goal"
    text = (f"🔥 Group streak: {n} day{'s' if n != 1 else ''}! You shared {status['photos']} plate{'s' if status['photos'] != 1 else ''} "
            f"and hit {status['pct']}% {what} together.")
    if n in (3, 7, 14, 21, 30, 50, 75, 100):
        text += " That's a big one 🎉"
    if run["shields"] > group_run(db, group, without=day)["shields"]:
        text += " 🛡️ You earned a shield: it saves the streak if you miss a day."
    db.add(ChatMessage(group_id=group.id, user_id=None, kind="cheer", text=text))
    db.commit()


def check_user_groups(db: Session, user: User) -> None:
    for m in list(user.memberships):
        check_group(db, m.group)
