"""My people: friends, and who can be added to a group without a link.

- You become friends when someone uses your personal invite link, or accepts your email invite to a group.
- "My people" = your friends + everyone you share a group with now.
- Owners and captains can add their own people to a group directly. The person is told who added them
  and can leave in one tap. Someone who left a group by themselves can't be put back: they need the link.
- If either of two people blocked the other in private messages, neither can add the other.

Being friends shows nobody your health data, or anything else: what a group sees is the same as before.
"""
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import push
from .auth import current_user
from .db import get_db
from .models import (CAPTAIN, MEMBER, OWNER, DirectChat, Friendship, Group, GroupArrival, InviteLink, Membership, User)

router = APIRouter(prefix="/api")


# ---------- friends ----------

def _pair(a: int, b: int) -> dict:
    return {"user_a": min(a, b), "user_b": max(a, b)}


def friend_ids(db: Session, user_id: int) -> set:
    rows = db.scalars(select(Friendship).where(or_(Friendship.user_a == user_id, Friendship.user_b == user_id)))
    return {f.user_b if f.user_a == user_id else f.user_a for f in rows}


def connect(db: Session, a: int, b: int) -> None:
    if a == b or db.scalar(select(Friendship.id).filter_by(**_pair(a, b))):
        return
    db.add(Friendship(**_pair(a, b)))
    try:
        db.commit()
    except IntegrityError:  # two taps raced: they're friends either way
        db.rollback()


def connected(db: Session, a: int, b: int) -> bool:
    """Friends, or in a group together."""
    if b in friend_ids(db, a):
        return True
    theirs = select(Membership.group_id).where(Membership.user_id == b)
    return db.scalar(select(Membership.id).where(
        Membership.user_id == a, Membership.group_id.in_(theirs)).limit(1)) is not None


def my_people(db: Session, user: User) -> List[User]:
    mine = [m.group_id for m in user.memberships]
    ids = friend_ids(db, user.id)
    if mine:
        ids |= set(db.scalars(select(Membership.user_id).where(Membership.group_id.in_(mine))))
    ids.discard(user.id)
    return list(db.scalars(select(User).where(User.id.in_(ids)).order_by(User.name, User.id))) if ids else []


def _blocked(db: Session, user_id: int) -> set:
    chats = db.scalars(select(DirectChat).where(
        or_(DirectChat.user_a == user_id, DirectChat.user_b == user_id), DirectChat.blocked_by.is_not(None)))
    return {c.user_b if c.user_a == user_id else c.user_a for c in chats}


def _face(u: User) -> dict:
    return {"id": u.id, "name": u.name, "color": u.color, "picture": u.picture}


@router.get("/me/people")
def list_people(user: User = Depends(current_user), db: Session = Depends(get_db)):
    friends = friend_ids(db, user.id)
    mine = {m.group_id: m.group.name for m in sorted(user.memberships, key=lambda m: m.joined_at)}
    people = my_people(db, user)
    shared: Dict[int, list] = {u.id: [] for u in people}
    if mine and people:
        for uid, gid in db.execute(select(Membership.user_id, Membership.group_id).where(
                Membership.group_id.in_(list(mine)), Membership.user_id.in_(list(shared)))):
            shared[uid].append({"id": gid, "name": mine[gid]})
    return [{**_face(u), "friend": u.id in friends, "groups": shared[u.id]} for u in people]


@router.delete("/me/people/{user_id}")
def unfriend(user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Friendship).filter_by(**_pair(user.id, user_id)))
    if row:
        db.delete(row)
        db.commit()
    return {"ok": True}


def _inviter(db: Session, token: str) -> User:
    owner = db.scalar(select(User).join(InviteLink, InviteLink.user_id == User.id).where(InviteLink.token == token))
    if not owner:
        raise HTTPException(404, "This link has expired or doesn't exist. Ask for a fresh one.")
    return owner


@router.get("/invite/{token}")
def see_invite(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owner = _inviter(db, token)
    return {**_face(owner), "is_me": owner.id == user.id, "friend": owner.id in friend_ids(db, user.id)}


@router.post("/invite/{token}")
def accept_invite(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    connect(db, _inviter(db, token).id, user.id)
    return {"ok": True}


# ---------- adding my people to a group ----------

class AddIn(BaseModel):
    user_ids: List[int] = Field(..., min_length=1, max_length=50)


def _arrival(db: Session, group_id: int, user_id: int) -> Optional[GroupArrival]:
    return db.scalar(select(GroupArrival).filter_by(group_id=group_id, user_id=user_id))


def note_left(db: Session, group_id: int, user_id: int) -> None:
    """They left by themselves, so nobody may simply put them back. The caller commits."""
    row = _arrival(db, group_id, user_id) or GroupArrival(group_id=group_id, user_id=user_id)
    row.left_by_choice, row.seen = True, True
    db.add(row)


def note_joined(db: Session, group_id: int, user_id: int) -> None:
    """They came in by their own choice (a link). The caller commits."""
    row = _arrival(db, group_id, user_id)
    if row:
        db.delete(row)


@router.get("/groups/{group_id}/addable")
def addable(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """My people who aren't in this group yet, and whether I can add them."""
    _runner(db, group_id, user)
    inside = set(db.scalars(select(Membership.user_id).where(Membership.group_id == group_id)))
    gone = set(db.scalars(select(GroupArrival.user_id).where(
        GroupArrival.group_id == group_id, GroupArrival.left_by_choice.is_(True))))
    blocked = _blocked(db, user.id)
    friends = friend_ids(db, user.id)
    return [{**_face(u), "friend": u.id in friends, "left": u.id in gone}
            for u in my_people(db, user) if u.id not in inside and u.id not in blocked]


def _runner(db: Session, group_id: int, user: User) -> Group:
    m = db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user.id))
    if not m:
        raise HTTPException(404, "You're not in this group")
    if m.role not in (OWNER, CAPTAIN):
        raise HTTPException(403, "Only the group's owner or captains can do that")
    return m.group


@router.post("/groups/{group_id}/members")
def add_people(group_id: int, body: AddIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ok = {p["id"] for p in addable(group_id, user, db) if not p["left"]}
    added = []
    for uid in dict.fromkeys(body.user_ids):
        if uid not in ok:  # already in, left by choice, blocked, or not one of mine
            continue
        row = _arrival(db, group_id, uid) or GroupArrival(group_id=group_id, user_id=uid)
        row.added_by, row.seen, row.left_by_choice = user.id, False, False
        db.add_all([Membership(group_id=group_id, user_id=uid, role=MEMBER), row])
        try:
            db.commit()
            added.append(uid)
        except IntegrityError:  # they joined, or someone else added them, at the same moment
            db.rollback()
    if not added:
        raise HTTPException(400, "Nobody was added. They may be in already, or need the group's link.")
    push.notify(db, added, _runner(db, group_id, user).name, f"{user.name} added you to this group", "/groups")
    return {"added": added}


def news(db: Session, user: User) -> list:
    """Groups someone added me to that I haven't been told about yet."""
    rows = db.scalars(select(GroupArrival).where(
        GroupArrival.user_id == user.id, GroupArrival.seen.is_(False)).order_by(GroupArrival.id)).all()
    mine = {m.group_id: m.group.name for m in user.memberships}
    out = []
    for r in rows:
        if r.group_id in mine:
            by = db.get(User, r.added_by) if r.added_by else None
            out.append({"id": r.group_id, "name": mine[r.group_id], "by": by.name if by else None})
    return out


@router.post("/me/added/{group_id}/seen")
def seen_news(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = _arrival(db, group_id, user.id)
    if row:
        row.seen = True
        db.commit()
    return {"ok": True}
