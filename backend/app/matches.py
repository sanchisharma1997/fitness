"""Match day: what a squad, or one person, is getting ready for.

  - The owner or a captain sets a match or event for the group. Everyone in the group sees it, counts down to it
    and says in, maybe or out.
  - Anyone can also set one big day of their own. Only they see it.
  - The plan coach and the day review hear only what kind of day it is, the focus and how far away it is. They never
    get the title or the note, because someone else may have written those.

A match is a calendar date, not a moment. Each person counts the days in their own time zone, and it stays up until
the day is over where they are.
"""
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import push, rooms, tracking, training
from .auth import current_user
from .db import get_db
from .models import CAPTAIN, OWNER, BigDay, GroupMatch, MatchAnswer, Membership, User
from .reminders import user_today

router = APIRouter(prefix="/api")

KINDS = {  # the first kinds, still in older rows: key: (emoji, what it's called)
    "cricket": ("🏏", "Cricket match"), "football": ("⚽", "Football match"), "racket": ("🏸", "Racket sport match"),
    "match": ("🏆", "Other match"), "run": ("🏃", "Run or race"), "ride": ("🚴", "Bike ride"), "swim": ("🏊", "Swim"),
    "event": ("🎯", "Other event"),
}
# Sports to pick from. People can also type any other sport. A sport is kept as its name; kind keeps the nearest
# of the first kinds (or "match"), so a version of the app from before sports came along can still show it.
SPORTS = [
    ("🏏", "Cricket", "cricket"), ("⚽", "Football", "football"), ("🏑", "Hockey", "match"), ("🏀", "Basketball", "match"),
    ("🏐", "Volleyball", "match"), ("🤼", "Kabaddi", "match"), ("🏉", "Rugby", "match"), ("🥏", "Ultimate frisbee", "match"),
    ("🏸", "Badminton", "racket"), ("🎾", "Tennis", "racket"), ("🏓", "Table tennis", "racket"), ("🎾", "Squash", "racket"),
    ("🏃", "Running race", "run"), ("🏃", "Marathon", "run"), ("🏃", "Athletics", "run"), ("🚴", "Cycling", "ride"),
    ("🏊", "Swimming", "swim"), ("🏅", "Triathlon", "match"), ("🥊", "Boxing", "match"), ("🥋", "Martial arts", "match"),
    ("🤼", "Wrestling", "match"), ("🏋️", "Lifting meet", "match"), ("🧗", "Climbing", "match"), ("🥾", "Hike or trek", "event"),
    ("⛳", "Golf", "match"), ("💃", "Dance", "event"), ("🎯", "Fitness test", "event"),
]
BY_NAME = {name.lower(): (emoji, name, kind) for emoji, name, kind in SPORTS}
SPORT_SIGNS = set(" &'-/.()+")
FOCUS = {
    "all": ("💪", "All-round fitness"), "stamina": ("🫁", "Stamina"), "speed": ("⚡", "Speed and power"),
    "strength": ("🏋️", "Strength"), "skills": ("🎯", "Skills"), "mobility": ("🤸", "Stretch and mobility"),
    "agility": ("🔀", "Agility and footwork"), "fresh": ("🌿", "Stay fresh"),
}
ANSWERS = ("in", "maybe", "out")
MAX_AHEAD = 366
MAX_UPCOMING = 5  # a group can have this many to look forward to
EASE_OFF = 2  # days before the match with no hard training


class DayIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=60)
    sport: Optional[str] = Field(None, max_length=40)  # any sport: one from SPORTS or typed in
    kind: Optional[str] = None  # what older copies of the app send instead
    focus: str = "all"
    day: date

    @field_validator("title")
    @classmethod
    def has_words(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty")
        return v

    @field_validator("sport")
    @classmethod
    def a_sport(cls, v: Optional[str]) -> Optional[str]:
        """Plain words only: the coach hears this name, so it can't carry instructions or links."""
        if v is None:
            return None
        v = " ".join(v.split())
        if not 2 <= len(v) <= 40 or not all(c.isalnum() or c in SPORT_SIGNS for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("sport")
        return v


class MatchIn(DayIn):
    note: str = Field("", max_length=300)


class AnswerIn(BaseModel):
    answer: Literal["in", "maybe", "out"]


# ---------- helpers ----------

def _member(db: Session, group_id: int, user: User, run: bool = False) -> Membership:
    m = db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user.id))
    if not m:
        raise HTTPException(404, "You're not in this group")
    if run and m.role not in (OWNER, CAPTAIN):
        raise HTTPException(403, "Only the owner or a captain can do that")
    return m


def _match(db: Session, group_id: int, match_id: int, today: date) -> GroupMatch:
    m = db.get(GroupMatch, match_id)
    if not m or m.group_id != group_id or m.day < today:
        raise HTTPException(404, "That match isn't here any more.")
    return m


def _check(body: DayIn, today: date) -> None:
    if (not body.sport and body.kind not in KINDS) or body.focus not in FOCUS:
        raise HTTPException(400, "Pick one from the list.")
    if not today <= body.day <= today + timedelta(days=MAX_AHEAD):
        raise HTTPException(400, "Pick a date from today up to a year ahead.")


def _options() -> dict:
    return {"sports": [{"emoji": e, "name": n} for e, n, _ in SPORTS],
            "focuses": [{"key": k, "emoji": e, "name": n} for k, (e, n) in FOCUS.items()],
            "max_ahead": MAX_AHEAD}


def _tip(days: int) -> str:
    """What to do about training, this far from the day. The last days are for resting, never for catching up."""
    if days == 0:
        return "Warm up well, drink water and enjoy it."
    if days <= EASE_OFF:
        return "The hard training is done. Keep it light now, eat well and sleep."
    if days <= 7:
        return f"Last chance for a hard session is {EASE_OFF + 1} days before. Then ease off."
    if days <= 21:
        return "Keep it steady. This isn't the time to try something brand new."
    return "Plenty of time. Build up a little each week and keep your rest days."


def day_out(m, today: date) -> dict:
    left = (m.day - today).days
    return {"title": m.title, "sport": m.sport or KINDS[m.kind][1], "emoji": emoji_of(m), "kind_name": name_of(m), "focus": m.focus,
            "focus_emoji": FOCUS[m.focus][0], "focus_name": FOCUS[m.focus][1], "day": m.day.isoformat(), "days_left": left,
            "tip": _tip(left)}


def _sport(body: DayIn) -> dict:
    """The columns for this sport. A typed name that matches one from the list becomes that one."""
    if not body.sport:
        return {"kind": body.kind, "sport": None}
    known = BY_NAME.get(body.sport.lower())
    return {"kind": known[2], "sport": known[1]} if known else {"kind": "match", "sport": body.sport}


def name_of(m) -> str:
    return m.sport or KINDS.get(m.kind, KINDS["event"])[1]


def emoji_of(m) -> str:
    if m.sport:
        known = BY_NAME.get(m.sport.lower())
        return known[0] if known else "🏅"
    return KINDS.get(m.kind, KINDS["event"])[0]


def _upcoming(db: Session, group_id: int, today: date) -> list:
    return list(db.scalars(select(GroupMatch).where(GroupMatch.group_id == group_id, GroupMatch.day >= today)
                           .order_by(GroupMatch.day, GroupMatch.id)))


def _tell(db: Session, mine: Membership, text: str) -> None:
    """A notification for the others. It respects people who muted the group."""
    group = mine.group
    push.notify(db, [m.user_id for m in group.memberships if m.user_id != mine.user_id], group.name, text,
                f"/groups/{group.id}", rooms.group_room(group.id))


def _when(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def forget(db: Session, group_id: int, user_id: int) -> None:
    """They left the group, so their answers go too. The caller commits."""
    db.execute(delete(MatchAnswer).where(MatchAnswer.user_id == user_id, MatchAnswer.match_id.in_(
        select(GroupMatch.id).where(GroupMatch.group_id == group_id))))


# ---------- for the coach (private) ----------

def next_for(db: Session, user: User, day: date) -> Optional[tuple]:
    """The next thing this person is getting ready for, from that day on: (row, days away).
    A group match counts once they've said in or maybe."""
    found = list(db.scalars(select(GroupMatch).join(MatchAnswer, MatchAnswer.match_id == GroupMatch.id)
                            .join(Membership, Membership.group_id == GroupMatch.group_id)
                            .where(Membership.user_id == user.id, MatchAnswer.user_id == user.id,
                                   MatchAnswer.answer != "out", GroupMatch.day >= day)
                            .order_by(GroupMatch.day, GroupMatch.id).limit(1)))
    own = db.get(BigDay, user.id)
    if own and own.day >= day:
        found.append(own)
    if not found:
        return None
    first = min(found, key=lambda m: m.day)
    return first, (first.day - day).days


def for_coach(db: Session, user: User, day: date, word: str) -> str:
    """One line about it, without the title or note. word is "from today" or "after this day"."""
    found = next_for(db, user, day)
    if not found:
        return ""
    m, days = found
    return f"Getting ready for: {name_of(m)}, {days} day{'' if days == 1 else 's'} {word} ({m.day:%A}). Training focus: {FOCUS[m.focus][1]}"


# ---------- a group's matches ----------

def _board(db: Session, mine: Membership, user: User) -> dict:
    today = user_today(user)
    rows = _upcoming(db, mine.group_id, today)
    said = {(a.match_id, a.user_id): a.answer for a in db.scalars(
        select(MatchAnswer).where(MatchAnswer.match_id.in_([m.id for m in rows])))} if rows else {}
    members = [m.user for m in mine.group.memberships]
    out = []
    for m in rows:
        people = [{"id": u.id, "name": u.name, "color": u.color, "picture": u.picture, "is_me": u.id == user.id,
                   "answer": said.get((m.id, u.id))} for u in members]
        out.append({"id": m.id, **day_out(m, today), "note": m.note, "my_answer": said.get((m.id, user.id)), "people": people})
    last = db.scalar(select(GroupMatch).where(GroupMatch.group_id == mine.group_id).order_by(GroupMatch.id.desc()).limit(1))
    return {"today": today.isoformat(), "can_run": mine.role in (OWNER, CAPTAIN), "can_add": len(rows) < MAX_UPCOMING,
            "last_sport": name_of(last) if last else None,
            "matches": out, **_options()}


@router.get("/groups/{group_id}/matches")
def group_matches(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _board(db, _member(db, group_id, user), user)


@router.post("/groups/{group_id}/matches")
def add_match(group_id: int, body: MatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = _member(db, group_id, user, run=True)
    today = user_today(user)
    _check(body, today)
    if db.scalar(select(func.count()).select_from(GroupMatch).where(
            GroupMatch.group_id == group_id, GroupMatch.day >= today)) >= MAX_UPCOMING:
        raise HTTPException(400, f"A group can have {MAX_UPCOMING} coming up. Remove one first.")
    m = GroupMatch(group_id=group_id, title=body.title, focus=body.focus, day=body.day, note=body.note.strip(), **_sport(body))
    db.add(m)
    db.commit()
    _tell(db, mine, f"{emoji_of(m)} {body.title}, {_when(body.day)}. Are you in?")
    return _board(db, mine, user)


@router.put("/groups/{group_id}/matches/{match_id}")
def edit_match(group_id: int, match_id: int, body: MatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = _member(db, group_id, user, run=True)
    today = user_today(user)
    m = _match(db, group_id, match_id, today)
    _check(body, today)
    moved = body.day != m.day
    m.title, m.focus, m.day, m.note = body.title, body.focus, body.day, body.note.strip()
    for k, v in _sport(body).items():
        setattr(m, k, v)
    if moved:  # being free on Saturday says nothing about Sunday
        db.execute(delete(MatchAnswer).where(MatchAnswer.match_id == m.id))
    db.commit()
    if moved:
        _tell(db, mine, f"{emoji_of(m)} {body.title} moved to {_when(body.day)}. Are you in?")
    return _board(db, mine, user)


@router.delete("/groups/{group_id}/matches/{match_id}")
def remove_match(group_id: int, match_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = _member(db, group_id, user, run=True)
    m = _match(db, group_id, match_id, user_today(user))
    text = f"{emoji_of(m)} {m.title} on {_when(m.day)} is off."
    db.execute(delete(MatchAnswer).where(MatchAnswer.match_id == m.id))
    db.delete(m)
    db.commit()
    _tell(db, mine, text)
    return _board(db, mine, user)


@router.put("/groups/{group_id}/matches/{match_id}/answer")
def answer(group_id: int, match_id: int, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = _member(db, group_id, user)
    m = _match(db, group_id, match_id, user_today(user))
    tracking._upsert(db, MatchAnswer, {"match_id": m.id, "user_id": user.id}, {"answer": body.answer})
    return _board(db, mine, user)


# ---------- mine: every match in my groups, and my own big day ----------

@router.get("/me/matches")
def my_matches(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    rows = db.scalars(select(GroupMatch).join(Membership, Membership.group_id == GroupMatch.group_id)
                      .where(Membership.user_id == user.id, GroupMatch.day >= today)
                      .order_by(GroupMatch.day, GroupMatch.id)).all()
    said = dict(db.execute(select(MatchAnswer.match_id, MatchAnswer.answer).where(
        MatchAnswer.user_id == user.id, MatchAnswer.match_id.in_([m.id for m in rows]))).tuples().all()) if rows else {}
    names = {m.group_id: m.group.name for m in user.memberships}
    own = db.get(BigDay, user.id)
    return {"today": today.isoformat(), "paused": training.is_paused(db, user, today),
            "big_day": day_out(own, today) if own and own.day >= today else None,
            "matches": [{"id": m.id, "group_id": m.group_id, "group": names.get(m.group_id, ""), **day_out(m, today),
                         "note": m.note, "my_answer": said.get(m.id)} for m in rows], **_options()}


@router.put("/me/big-day")
def set_big_day(body: DayIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    _check(body, today)
    tracking._upsert(db, BigDay, {"user_id": user.id},
                     {"title": body.title, "focus": body.focus, "day": body.day, **_sport(body)})
    return my_matches(user, db)


@router.delete("/me/big-day")
def clear_big_day(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(BigDay).where(BigDay.user_id == user.id))
    db.commit()
    return my_matches(user, db)
