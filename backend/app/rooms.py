"""What group chats and private chats have in common: unread counts, ticks, reactions and mute.

A room is 'g:<group id>' or 'd:<private chat id>'.
Ticks: one = sent, two = their app has been open since, two coloured = they opened the chat after it arrived.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import ChatMessage, ChatSeat, DirectChat, DirectMessage, Membership, Reaction, User

# Kept as words in the database, so it never has to store an emoji. The app shows the matching picture.
REACTIONS = ("heart", "up", "laugh", "strong", "fire", "splash")
TAIL = 60  # how many recent messages an open chat keeps in step (reactions, deletions)


def group_room(group_id: int) -> str:
    return f"g:{group_id}"


def direct_room(chat_id: int) -> str:
    return f"d:{chat_id}"


def stamp(at: datetime) -> str:
    return at.replace(tzinfo=timezone.utc).isoformat()


# ---------- my seat in a room: how far I've read, and whether it's muted ----------

def my_seat(db: Session, room: str, user: User) -> ChatSeat:
    """The first time, start from 'all read', so nobody is greeted by hundreds of old messages."""
    row = db.get(ChatSeat, (room, user.id))
    if row:
        return row
    latest = 0
    if room.startswith("g:"):
        latest = db.scalar(select(func.max(ChatMessage.id)).where(ChatMessage.group_id == int(room[2:]))) or 0
    db.add(ChatSeat(room=room, user_id=user.id, read=latest))
    try:
        db.commit()
    except IntegrityError:  # two screens opened it at once
        db.rollback()
    return db.get(ChatSeat, (room, user.id))


def set_muted(db: Session, room: str, user: User, muted: bool) -> dict:
    my_seat(db, room, user).muted = muted
    db.commit()
    return {"muted": muted}


def here_now(db: Session, user: User) -> None:
    """Their app is open, so what was sent before now has arrived. Saved at most every 20 seconds."""
    now = datetime.utcnow()
    if not user.last_seen or user.last_seen < now - timedelta(seconds=20):
        user.last_seen = now
        db.commit()


# ---------- unread ----------

def group_unread(db: Session, user: User, group_id: int) -> int:
    read = my_seat(db, group_room(group_id), user).read
    return db.scalar(select(func.count()).select_from(ChatMessage).where(
        ChatMessage.group_id == group_id, ChatMessage.id > read, ChatMessage.kind != "cheer",
        or_(ChatMessage.user_id.is_(None), ChatMessage.user_id != user.id))) or 0


def direct_unread(db: Session, user: User, chat: DirectChat) -> int:
    read = chat.read_a if chat.user_a == user.id else chat.read_b
    return db.scalar(select(func.count()).select_from(DirectMessage).where(
        DirectMessage.chat_id == chat.id, DirectMessage.id > read, DirectMessage.user_id != user.id)) or 0


def my_direct_chats(db: Session, user: User) -> List[DirectChat]:
    return list(db.scalars(select(DirectChat).where(or_(DirectChat.user_a == user.id, DirectChat.user_b == user.id))))


def my_muted(db: Session, user: User) -> set:
    return set(db.scalars(select(ChatSeat.room).where(ChatSeat.user_id == user.id, ChatSeat.muted.is_(True))))


def total_unread(db: Session, user: User) -> int:
    """For the number in the menu. Muted chats don't count."""
    muted = my_muted(db, user)
    total = sum(direct_unread(db, user, c) for c in my_direct_chats(db, user) if direct_room(c.id) not in muted)
    for gid in db.scalars(select(Membership.group_id).where(Membership.user_id == user.id)).all():
        if group_room(gid) not in muted:
            total += group_unread(db, user, gid)
    return total


# ---------- an open chat: ticks, reactions and what was deleted ----------

def _table(room: str):
    """The message table, the condition for this room, and the reaction column that points at it."""
    n = int(room[2:])
    if room.startswith("g:"):
        return ChatMessage, ChatMessage.group_id == n, Reaction.group_message_id
    return DirectMessage, DirectMessage.chat_id == n, Reaction.direct_message_id


def reactions_of(db: Session, room: str, ids: List[int], user: User) -> Dict[int, list]:
    if not ids:
        return {}
    column = _table(room)[2]
    out: Dict[int, dict] = {}
    for mid, key, uid, name in db.execute(select(column, Reaction.emoji, User.id, User.name).join(
            User, User.id == Reaction.user_id).where(column.in_(ids)).order_by(Reaction.id)):
        r = out.setdefault(mid, {}).setdefault(key, {"key": key, "who": [], "mine": False})
        r["who"].append(name)
        r["mine"] = r["mine"] or uid == user.id
    return {mid: list(keys.values()) for mid, keys in out.items()}


def live(db: Session, room: str, user: User, shown: List[int]) -> dict:
    """The parts of a chat that can change after a message was sent."""
    table, in_room, _ = _table(room)
    tail = db.execute(select(table.id, table.created_at).where(in_room).order_by(table.id.desc()).limit(TAIL)).all()
    ids = [r.id for r in tail]
    if room.startswith("g:"):
        rows = db.execute(select(User.id, User.name, User.last_seen, ChatSeat.read).join(
            Membership, Membership.user_id == User.id).outerjoin(
            ChatSeat, and_(ChatSeat.room == room, ChatSeat.user_id == User.id)).where(
            Membership.group_id == int(room[2:]), User.id != user.id).order_by(User.name)).all()
    else:
        chat = db.get(DirectChat, int(room[2:]))
        other = db.get(User, chat.user_b if chat.user_a == user.id else chat.user_a)
        rows = [(other.id, other.name, other.last_seen, chat.read_b if chat.user_a == user.id else chat.read_a)]
    readers = []
    for uid, name, seen, read in rows:
        got = next((r.id for r in tail if seen and r.created_at <= seen), 0)
        readers.append({"id": uid, "name": name, "read": read or 0, "got": max(got, read or 0)})
    return {"ids": ids[::-1], "whole": len(ids) < TAIL, "readers": readers,
            "reactions": reactions_of(db, room, list(set(ids) | set(shown)), user)}


def react(db: Session, room: str, message_id: int, user: User, key: Optional[str]) -> list:
    """One reaction per person per message. The caller checks that the message is in the room."""
    column = _table(room)[2]
    row = db.scalar(select(Reaction).where(column == message_id, Reaction.user_id == user.id))
    if key and row:
        row.emoji = key
    elif key:
        db.add(Reaction(user_id=user.id, emoji=key, **{column.key: message_id}))
    elif row:
        db.delete(row)
    try:
        db.commit()
    except IntegrityError:  # two quick taps
        db.rollback()
    return reactions_of(db, room, [message_id], user).get(message_id, [])
