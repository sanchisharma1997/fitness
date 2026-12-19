"""Social extras: the coach on/off switch, goal challenge groups, and private one-to-one chats.

- Coach switch: owners/captains can keep Coach Splash out of their group chat.
  Photos are still safety-checked; only the comments, @coach and nudges stop.
- Challenge groups: a group can run one shared goal (75 Hard, get fit...). Each member's own
  goal is linked to the group, and the board shows only numbers: day, today's ticks, streak.
  Never task notes, and never private goals like pregnancy.
- Private chats: friends, and people who share a group, can message each other. No coach, no AI.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import ai, push, rooms
from . import programs as P
from .auth import current_user
from .db import get_db
from .models import (CAPTAIN, OWNER, ChatPresence, DirectChat, DirectMessage, Goal, GroupChallenge, GroupSettings, Membership,
                     User)
from .people import connected, my_people
from .reminders import user_today

router = APIRouter(prefix="/api")

CHALLENGE_PROGRAMS = ("75hard", "strength", "fit", "lose", "custom")  # never pregnancy / baby goals
DM_PER_DAY = 300
PAGE = 50  # messages per screenful


def coach_on(db: Session, group_id: int) -> bool:
    s = db.get(GroupSettings, group_id)
    return s.coach_on if s else True


def _member(db: Session, group_id: int, user: User) -> Membership:
    m = db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user.id))
    if not m:
        raise HTTPException(404, "You're not in this group")
    return m


def _runner(db: Session, group_id: int, user: User) -> Membership:
    m = _member(db, group_id, user)
    if m.role not in (OWNER, CAPTAIN):
        raise HTTPException(403, "Only the owner or a captain can do that")
    return m


def _person(u: User) -> dict:
    return {"id": u.id, "name": u.name, "color": u.color, "picture": u.picture}


# ---------------------------------------------------------------------------
# Presence: who has this chat open right now, and who's typing
# ---------------------------------------------------------------------------

HERE_SECONDS = 10
TYPING_SECONDS = 6


def touch(db: Session, room: str, user: User, typing: bool) -> list:
    """Record that I'm looking at this chat; return the others who are too."""
    now = datetime.utcnow()
    row = db.get(ChatPresence, (room, user.id))
    if not row:
        row = ChatPresence(room=room, user_id=user.id)
        db.add(row)
    row.seen_at, row.typing = now, typing
    try:
        db.commit()
    except Exception:
        db.rollback()
    others = db.scalars(select(ChatPresence).where(
        ChatPresence.room == room, ChatPresence.user_id != user.id,
        ChatPresence.seen_at >= now - timedelta(seconds=HERE_SECONDS))).all()
    out = []
    for p in others:
        u = db.get(User, p.user_id)
        if u:
            out.append({**_person(u), "typing": p.typing and p.seen_at >= now - timedelta(seconds=TYPING_SECONDS)})
    return out


def leave_room(db: Session, room: str, user: User) -> None:
    row = db.get(ChatPresence, (room, user.id))
    if row:
        db.delete(row)
        db.commit()


@router.delete("/groups/{group_id}/presence")
def leave_group_chat(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, group_id, user)
    leave_room(db, f"g:{group_id}", user)
    return {"ok": True}


@router.get("/groups/{group_id}/streak")
def group_streak_info(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from . import scores
    from .streaks import group_run, today_status

    me = _member(db, group_id, user)
    g = me.group
    run = group_run(db, g)
    people = scores.for_group(db, [m.user for m in g.memberships])
    return {"group_streak": run["current"], "best": run["best"], "shields": run["shields"],
            "saved_yesterday": run["saved_yesterday"], "today": today_status(db, g, user_today(user)),
            "members": {str(uid): p["streak"] for uid, p in people.items()},
            "scores": {str(uid): {k: p[k] for k in ("met", "total", "good")} for uid, p in people.items()}}


# ---------------------------------------------------------------------------
# Coach switch
# ---------------------------------------------------------------------------

class SettingsIn(BaseModel):
    coach_on: bool


@router.patch("/groups/{group_id}/settings")
def set_settings(group_id: int, body: SettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _runner(db, group_id, user)
    s = db.get(GroupSettings, group_id)
    if not s:
        s = GroupSettings(group_id=group_id)
        db.add(s)
    s.coach_on = body.coach_on
    db.commit()
    return {"coach_on": s.coach_on}


# ---------------------------------------------------------------------------
# Goal challenge groups
# ---------------------------------------------------------------------------

class TaskIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    hint: str = Field("", max_length=160)


class ChallengeIn(BaseModel):
    program: str
    title: Optional[str] = Field(None, max_length=80)
    tasks: Optional[List[TaskIn]] = Field(None, max_length=12)


def _linked_goal(db: Session, user_id: int, group_id: int) -> Optional[Goal]:
    for g in db.scalars(select(Goal).where(Goal.user_id == user_id, Goal.status == "active")):
        if json.loads(g.settings_json or "{}").get("group_id") == group_id:
            return g
    return None


def _challenge_out(c: GroupChallenge) -> dict:
    prog = P.PROGRAMS[c.program]
    return {"program": c.program, "title": c.title, "emoji": prog["emoji"], "length": prog.get("length"),
            "blurb": prog["blurb"], "started_on": c.started_on.isoformat(),
            "tasks": json.loads(c.tasks_json or "[]") if c.program == "custom"
            else [{"label": t["label"]} for t in prog["tasks"]]}


@router.get("/groups/{group_id}/challenge")
def challenge_board(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .goals import progress

    me = _member(db, group_id, user)
    c = db.get(GroupChallenge, group_id)
    out = {"coach_on": coach_on(db, group_id), "challenge": None, "board": [], "my_goal_id": None,
           "can_run": me.role in (OWNER, CAPTAIN)}
    if not c:
        return out
    out["challenge"] = _challenge_out(c)
    board = []
    for m in me.group.memberships:
        g = _linked_goal(db, m.user_id, group_id)
        row = {**_person(m.user), "is_me": m.user_id == user.id, "joined": bool(g)}
        if g:
            row.update(progress(db, m.user, g))
            if m.user_id == user.id:
                out["my_goal_id"] = g.id
        board.append(row)
    board.sort(key=lambda r: (not r["joined"], -r.get("full_days", 0), -r.get("streak", 0),
                              -(r.get("today_done", 0) / (r.get("today_total") or 1))))
    out["board"] = board
    return out


@router.post("/groups/{group_id}/challenge")
def start_challenge(group_id: int, body: ChallengeIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _runner(db, group_id, user)
    if body.program not in CHALLENGE_PROGRAMS:
        raise HTTPException(400, "Pick one of the challenge goals.")
    if db.get(GroupChallenge, group_id):
        raise HTTPException(400, "This group already has a challenge. End it first to start a new one.")
    tasks = []
    if body.program == "custom":
        if not body.tasks:
            raise HTTPException(400, "Add at least one daily task.")
        for t in body.tasks:
            ai.guard_text(t.label)
        tasks = [{"key": f"t{i + 1}", "label": t.label.strip(), "hint": t.hint.strip()} for i, t in enumerate(body.tasks)]
    title = (body.title or "").strip() if body.program == "custom" else P.PROGRAMS[body.program]["title"]
    c = GroupChallenge(group_id=group_id, program=body.program, title=title or "Our challenge",
                       tasks_json=json.dumps(tasks), started_on=user_today(user))
    db.add(c)
    db.commit()
    return _challenge_out(c)


@router.delete("/groups/{group_id}/challenge")
def end_challenge(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    me = _member(db, group_id, user)
    if me.role != OWNER:
        raise HTTPException(403, "Only the owner can end the challenge")
    c = db.get(GroupChallenge, group_id)
    if c:
        for m in me.group.memberships:  # everyone keeps their own goal, it just isn't linked any more
            g = _linked_goal(db, m.user_id, group_id)
            if g:
                s = json.loads(g.settings_json or "{}")
                s.pop("group_id", None)
                g.settings_json = json.dumps(s)
        db.delete(c)
        db.commit()
    return {"ok": True}


@router.post("/groups/{group_id}/challenge/join")
def join_challenge(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, group_id, user)
    c = db.get(GroupChallenge, group_id)
    if not c:
        raise HTTPException(404, "This group has no challenge right now")
    g = _linked_goal(db, user.id, group_id)
    if g:
        return {"goal_id": g.id}
    today = user_today(user)
    if c.program != "custom":  # reuse my own goal of the same kind if it's free
        for mine in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.status == "active",
                                                  Goal.program == c.program)):
            s = json.loads(mine.settings_json or "{}")
            if not s.get("group_id"):
                s["group_id"] = group_id
                mine.settings_json = json.dumps(s)
                db.commit()
                return {"goal_id": mine.id}
    settings = {"group_id": group_id}
    if c.program == "custom":
        settings["tasks"] = json.loads(c.tasks_json or "[]")
    g = Goal(user_id=user.id, program=c.program, title=c.title, started_on=today, run_start=today,
             settings_json=json.dumps(settings))
    db.add(g)
    db.commit()
    return {"goal_id": g.id}


@router.post("/groups/{group_id}/challenge/leave")
def leave_challenge(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _member(db, group_id, user)
    g = _linked_goal(db, user.id, group_id)
    if g:
        s = json.loads(g.settings_json or "{}")
        s.pop("group_id", None)
        g.settings_json = json.dumps(s)
        db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Private one-to-one chats
# ---------------------------------------------------------------------------

class DmStart(BaseModel):
    user_id: int


class ReactIn(BaseModel):
    emoji: Optional[str] = None  # a word from rooms.REACTIONS, or nothing to take it back


def reaction_key(body: ReactIn) -> Optional[str]:
    if body.emoji is not None and body.emoji not in rooms.REACTIONS:
        raise HTTPException(400, "Pick one of the reactions")
    return body.emoji


class MuteIn(BaseModel):
    muted: bool


class DmText(BaseModel):
    reply_to: Optional[int] = None
    text: str = Field(..., min_length=1, max_length=1000)


class BlockIn(BaseModel):
    block: bool


def _chat(db: Session, user: User, chat_id: int) -> DirectChat:
    c = db.get(DirectChat, chat_id)
    if not c or user.id not in (c.user_a, c.user_b):
        raise HTTPException(404, "That chat isn't here")
    return c


def _other(c: DirectChat, user: User) -> int:
    return c.user_b if c.user_a == user.id else c.user_a


def _dm_out(m: DirectMessage, me: User, quotes: Optional[dict] = None) -> dict:
    return {"id": m.id, "text": m.text, "mine": m.user_id == me.id, "user_id": m.user_id, "at": rooms.stamp(m.created_at),
            "reply_to": m.reply_to, "quote": (quotes or {}).get(m.reply_to)}


def _dm_quotes(db: Session, c: DirectChat, rows: list) -> dict:
    """The messages these ones answer."""
    ids = {m.reply_to for m in rows if m.reply_to}
    if not ids:
        return {}
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_((c.user_a, c.user_b))))}
    return {q.id: {"id": q.id, "user_id": q.user_id, "name": names.get(q.user_id, ""), "text": q.text[:120], "photo": False}
            for q in db.scalars(select(DirectMessage).where(DirectMessage.id.in_(ids), DirectMessage.chat_id == c.id))}


@router.get("/dm")
def list_dms(user: User = Depends(current_user), db: Session = Depends(get_db)):
    chats = db.scalars(select(DirectChat).where(or_(DirectChat.user_a == user.id, DirectChat.user_b == user.id))).all()
    out = []
    for c in chats:
        last = db.scalar(select(DirectMessage).where(DirectMessage.chat_id == c.id).order_by(DirectMessage.id.desc()))
        if not last:
            continue
        other = db.get(User, _other(c, user))
        out.append({"id": c.id, "person": _person(other), "last": _dm_out(last, user), "unread": rooms.direct_unread(db, user, c)})
    out.sort(key=lambda x: x["last"]["id"], reverse=True)
    return {"chats": out, "people": [_person(p) for p in my_people(db, user)], "unread": sum(c["unread"] for c in out)}


@router.get("/dm/unread")
def dm_unread(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every open app asks this now and then, so it also tells us that their messages have arrived."""
    rooms.here_now(db, user)
    return {"unread": rooms.total_unread(db, user)}


@router.post("/dm")
def start_dm(body: DmStart, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.user_id == user.id or not db.get(User, body.user_id) or not connected(db, user.id, body.user_id):
        raise HTTPException(404, "You can message your friends and people in your groups")
    a, b = sorted((user.id, body.user_id))
    c = db.scalar(select(DirectChat).where(DirectChat.user_a == a, DirectChat.user_b == b))
    if not c:
        c = DirectChat(user_a=a, user_b=b)
        db.add(c)
        db.commit()
    return {"id": c.id}


@router.delete("/dm/{chat_id}/presence")
def leave_dm(chat_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    leave_room(db, f"d:{c.id}", user)
    return {"ok": True}


@router.get("/dm/{chat_id}")
def read_dm(chat_id: int, after: int = 0, before: int = 0, typing: bool = False,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    here = touch(db, f"d:{c.id}", user, typing)
    read_to = c.read_a if c.user_a == user.id else c.read_b  # before this visit: where "new messages" starts
    q = select(DirectMessage).where(DirectMessage.chat_id == c.id)
    if before:
        q = q.where(DirectMessage.id < before)
    rows = (db.scalars(q.where(DirectMessage.id > after).order_by(DirectMessage.id).limit(100)).all() if after
            else db.scalars(q.order_by(DirectMessage.id.desc()).limit(PAGE)).all()[::-1])
    if rows and rows[-1].id > read_to and not before:
        if c.user_a == user.id:
            c.read_a = rows[-1].id
        else:
            c.read_b = rows[-1].id
        db.commit()
    quotes = _dm_quotes(db, c, rows)
    other = db.get(User, _other(c, user))
    return {"person": _person(other), "messages": [_dm_out(m, user, quotes) for m in rows], "here": here,
            "more": not after and len(rows) == PAGE, "read_to": read_to,
            "muted": rooms.my_seat(db, rooms.direct_room(c.id), user).muted,
            **rooms.live(db, rooms.direct_room(c.id), user, [m.id for m in rows]),
            "blocked": c.blocked_by is not None, "blocked_by_me": c.blocked_by == user.id,
            "can_send": c.blocked_by is None and connected(db, user.id, other.id)}


@router.post("/dm/{chat_id}")
def send_dm(chat_id: int, body: DmText, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    if c.blocked_by is not None:
        raise HTTPException(403, "Messages are switched off in this chat")
    if not connected(db, user.id, _other(c, user)):
        raise HTTPException(403, "You're not friends or in a group together any more")
    since = datetime.utcnow() - timedelta(days=1)
    sent = db.scalar(select(func.count()).select_from(DirectMessage).where(
        DirectMessage.user_id == user.id, DirectMessage.created_at >= since)) or 0
    if sent >= DM_PER_DAY:
        raise HTTPException(429, "That's a lot of messages today! Take a water break 💧")
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Write something first")
    m = DirectMessage(chat_id=c.id, user_id=user.id, text=text, reply_to=body.reply_to)
    quotes = _dm_quotes(db, c, [m])
    if body.reply_to not in quotes:
        m.reply_to = None  # deleted meanwhile, or from another chat
    db.add(m)
    db.flush()
    if c.user_a == user.id:
        c.read_a = m.id
    else:
        c.read_b = m.id
    db.commit()
    out = _dm_out(m, user, quotes)
    push.notify(db, [_other(c, user)], user.name, text, f"/messages/{c.id}", rooms.direct_room(c.id))
    return out


@router.put("/dm/{chat_id}/{message_id}/reaction")
def react_dm(chat_id: int, message_id: int, body: ReactIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    m = db.get(DirectMessage, message_id)
    if not m or m.chat_id != c.id:
        raise HTTPException(404, "That message isn't here any more")
    if c.blocked_by is not None:
        raise HTTPException(403, "Messages are switched off in this chat")
    return rooms.react(db, rooms.direct_room(c.id), m.id, user, reaction_key(body))


@router.put("/dm/{chat_id}/mute")
def mute_dm(chat_id: int, body: MuteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return rooms.set_muted(db, rooms.direct_room(_chat(db, user, chat_id).id), user, body.muted)


@router.delete("/dm/{chat_id}/{message_id}")
def delete_dm(chat_id: int, message_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    m = db.get(DirectMessage, message_id)
    if m and m.chat_id == c.id:
        if m.user_id != user.id:
            raise HTTPException(403, "You can only delete your own messages")
        db.delete(m)
        db.commit()
    return {"ok": True}


@router.post("/dm/{chat_id}/block")
def block_dm(chat_id: int, body: BlockIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _chat(db, user, chat_id)
    if body.block:
        c.blocked_by = c.blocked_by or user.id
    elif c.blocked_by == user.id:
        c.blocked_by = None
    db.commit()
    return {"blocked": c.blocked_by is not None, "blocked_by_me": c.blocked_by == user.id}
