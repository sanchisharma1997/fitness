"""All my chats in one list: groups and private ones, the latest first."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import rooms
from .auth import current_user
from .chat import HIDDEN_TEXT, _hidden_ids, sender
from .db import get_db
from .models import ChatMessage, DirectMessage, User
from .people import my_people

router = APIRouter(prefix="/api")


def _person(u: User) -> dict:
    return {"id": u.id, "name": u.name, "color": u.color, "picture": u.picture}


@router.get("/chats")
def my_chats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rooms.here_now(db, user)
    muted = rooms.my_muted(db, user)
    out = []
    for m in list(user.memberships):
        last = db.scalar(select(ChatMessage).where(ChatMessage.group_id == m.group_id).order_by(ChatMessage.id.desc()).limit(1))
        chat = {"kind": "group", "id": m.group_id, "name": m.group.name, "members": len(m.group.memberships), "person": None,
                "unread": rooms.group_unread(db, user, m.group_id), "muted": rooms.group_room(m.group_id) in muted, "last": None}
        if last:
            hidden = bool(_hidden_ids(db, [last.id]))
            chat["last"] = {"text": HIDDEN_TEXT if hidden else last.text, "photo": last.kind == "photo" and not hidden,
                            "by": sender(last), "mine": last.user_id == user.id, "at": rooms.stamp(last.created_at)}
        out.append(chat)
    for c in rooms.my_direct_chats(db, user):
        last = db.scalar(select(DirectMessage).where(DirectMessage.chat_id == c.id).order_by(DirectMessage.id.desc()).limit(1))
        if not last:
            continue
        other = db.get(User, c.user_b if c.user_a == user.id else c.user_a)
        out.append({"kind": "direct", "id": c.id, "name": other.name, "members": 2, "person": _person(other),
                    "unread": rooms.direct_unread(db, user, c), "muted": rooms.direct_room(c.id) in muted,
                    "last": {"text": last.text, "photo": False, "by": other.name, "mine": last.user_id == user.id,
                             "at": rooms.stamp(last.created_at)}})
    out.sort(key=lambda c: (c["last"] or {}).get("at", ""), reverse=True)
    return {"chats": out, "people": [_person(p) for p in my_people(db, user)]}
