"""Notifications on phones with the app (Firebase Cloud Messaging). Browsers keep using Web Push (push.py).

- push.notify() sends to both, so callers don't need to know which kind of device someone has.
- FCM_PROJECT_ID names the Firebase project. Without it nothing is sent to phones and nothing breaks.
- No key file: on Cloud Run the service's own identity signs in to Google (Application Default Credentials).
  That identity needs the "Firebase Cloud Messaging API Admin" role in the Firebase project.
- Firebase delivers the title and text but never sees anything else about the person.
"""
import hashlib
import logging
import os
import threading
from typing import Iterable, List, Optional

import requests
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .models import AppDevice, User

log = logging.getLogger("phone")
router = APIRouter(prefix="/api")

FCM_PROJECT_ID = os.getenv("FCM_PROJECT_ID", "")
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
MAX_DEVICES = 5  # per person
TIMEOUT = 4  # seconds

_lock = threading.Lock()
_creds = None


def on() -> bool:
    return bool(FCM_PROJECT_ID)


def _access_token() -> Optional[str]:
    global _creds
    with _lock:
        try:
            if _creds is None:
                import google.auth
                _creds, _ = google.auth.default(scopes=[SCOPE])
            if not _creds.valid:
                from google.auth.transport.requests import Request
                _creds.refresh(Request())
            return _creds.token
        except Exception as e:
            log.warning("Couldn't sign in to Firebase: %s", type(e).__name__)
            _creds = None
            return None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def devices(db: Session, user_ids: Iterable[int]) -> List[dict]:
    """Read before the caller hands the database connection back."""
    ids = list(user_ids)
    if not on() or not ids:
        return []
    return [{"id": d.id, "token": d.token} for d in db.scalars(select(AppDevice).where(AppDevice.user_id.in_(ids)))]


def has_device(db: Session, user_id: int) -> bool:
    return on() and db.scalar(select(AppDevice.id).where(AppDevice.user_id == user_id).limit(1)) is not None


def send(device: dict, title: str, body: str, url: str, tag: str, auth: Optional[str] = None) -> Optional[str]:
    """Returns "ok", "gone" (the app was removed or signed out) or None (try again another time)."""
    auth = auth or _access_token()
    if not auth:
        return None
    message = {
        "token": device["token"],
        "notification": {"title": title[:80], "body": body},
        "data": {"url": url},
        "android": {"priority": "high", "notification": {"tag": tag[:60], "channel_id": "news", "icon": "ic_stat_squad",
                                                         "color": "#1AA7EC"}},
        "apns": {"headers": {"apns-collapse-id": tag[:60]}, "payload": {"aps": {"sound": "default"}}},  # iPhones
    }
    try:
        r = requests.post(f"https://fcm.googleapis.com/v1/projects/{FCM_PROJECT_ID}/messages:send",
                          json={"message": message}, timeout=TIMEOUT, allow_redirects=False,
                          headers={"Authorization": f"Bearer {auth}"})
    except Exception as e:  # a notification must never stop the message itself
        log.warning("Phone notification failed: %s", type(e).__name__)
        return None
    if r.status_code < 300:
        return "ok"
    if r.status_code == 404 or "UNREGISTERED" in r.text or (r.status_code == 400 and "registration token" in r.text):
        return "gone"
    log.warning("Firebase answered %s", r.status_code)
    return None


def forget(db: Session, device_ids: Iterable[int]) -> None:
    ids = list(device_ids)
    if ids:
        for row in db.scalars(select(AppDevice).where(AppDevice.id.in_(ids))).all():
            db.delete(row)
        db.commit()


def notify_one(db: Session, user_id: int, title: str, body: str, url: str, tag: str) -> bool:
    """For reminders: send to one person's phones. True when at least one got it."""
    found = devices(db, [user_id])
    db.commit()
    auth = _access_token() if found else None
    answers = [send(d, title, body, url, tag, auth) for d in found]
    forget(db, [d["id"] for d, a in zip(found, answers) if a == "gone"])
    return "ok" in answers


# ---------- this phone ----------

class AppDeviceIn(BaseModel):
    token: str = Field(..., min_length=20, max_length=600)
    platform: str = Field("android", pattern="^(android|ios)$")


class TokenIn(BaseModel):
    token: str = Field(..., max_length=600)


@router.post("/push/app")
def add_phone(body: AppDeviceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(AppDevice).where(AppDevice.token_hash == _hash(body.token)))
    if not row:
        row = AppDevice(token_hash=_hash(body.token), token=body.token)
        db.add(row)
    row.user_id, row.platform = user.id, body.platform  # a shared phone: the last person wins
    db.commit()
    others = db.scalars(select(AppDevice).where(AppDevice.user_id == user.id, AppDevice.id != row.id)
                        .order_by(AppDevice.id.desc())).all()
    for old in others[MAX_DEVICES - 1:]:  # never the phone in their hand
        db.delete(old)
    db.commit()
    return {"ok": True, "sending": on()}


@router.delete("/push/app")
def remove_phone(body: TokenIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(AppDevice).where(AppDevice.token_hash == _hash(body.token)))
    if row and row.user_id == user.id:
        db.delete(row)
        db.commit()
    return {"ok": True}
