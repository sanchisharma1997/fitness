"""Notifications on people's phones and computers (Web Push, the standard every browser supports).

- Nobody gets one unless they turned notifications on, on that device. They can mute any chat.
- The text is encrypted for that one device (RFC 8291), so Google, Apple, Microsoft and Mozilla, who deliver it,
  can't read it.
- The app's signing key is worked out from SECRET_KEY, so there is no extra setting. Changing SECRET_KEY
  signs everyone out, and they turn notifications on again.
- Sent before we answer the request: on Cloud Run the app hardly runs once it has answered.
"""
import base64
import hashlib
import json
import logging
import os
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Iterable, Optional
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import phone
from .auth import SECRET_KEY, current_user
from .db import get_db
from .mailer import APP_URL
from .models import ChatPresence, ChatSeat, PushDevice, User

log = logging.getLogger("push")
router = APIRouter(prefix="/api")

# Only the browsers' own delivery services: the address comes from the phone, so never call just anything.
HOSTS = ("fcm.googleapis.com", "web.push.apple.com", "updates.push.services.mozilla.com")
HOST_ENDINGS = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")
MAX_DEVICES = 10  # per person
TIMEOUT = 4  # seconds
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="push")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _hkdf(salt: Optional[bytes], secret: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def _point(key) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


# ---------- keys and encryption ----------

P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


@lru_cache
def _app_key() -> ec.EllipticCurvePrivateKey:
    n = int.from_bytes(_hkdf(None, SECRET_KEY.encode(), b"web push signing key", 48), "big")
    return ec.derive_private_key(n % (P256_ORDER - 1) + 1, ec.SECP256R1())


def public_key() -> str:
    return _b64(_point(_app_key().public_key()))


def encrypt(text: bytes, device_key: bytes, auth: bytes, salt: bytes, ours: ec.EllipticCurvePrivateKey) -> bytes:
    """RFC 8291 (aes128gcm), one record."""
    their_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), device_key)
    our_point = _point(ours.public_key())
    secret = _hkdf(auth, ours.exchange(ec.ECDH(), their_key), b"WebPush: info\x00" + device_key + our_point, 32)
    key = _hkdf(salt, secret, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, secret, b"Content-Encoding: nonce\x00", 12)
    head = salt + struct.pack("!IB", 4096, len(our_point)) + our_point
    return head + AESGCM(key).encrypt(nonce, text + b"\x02", None)


def _send(device: dict, payload: bytes) -> Optional[int]:
    """Returns the delivery service's answer, or None if it couldn't be reached."""
    try:
        url = urlsplit(device["endpoint"])
        token = jwt.encode({"aud": f"{url.scheme}://{url.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": APP_URL},
                           _app_key(), algorithm="ES256")
        body = encrypt(payload, _unb64(device["p256dh"]), _unb64(device["auth"]), os.urandom(16),
                       ec.generate_private_key(ec.SECP256R1()))
        r = requests.post(device["endpoint"], data=body, timeout=TIMEOUT, allow_redirects=False, headers={
            "Authorization": f"vapid t={token}, k={public_key()}", "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream", "TTL": "86400", "Urgency": "high"})
        return r.status_code
    except Exception as e:  # a notification must never stop the message itself
        log.warning("Push failed: %s", type(e).__name__)
        return None


# ---------- telling people ----------

def notify(db: Session, user_ids: Iterable[int], title: str, body: str, url: str, room: Optional[str] = None) -> int:
    """Notify these people's devices, except anyone who muted the room or has it open. Call it after commit."""
    ids = set(user_ids)
    if ids and room:
        ids -= set(db.scalars(select(ChatSeat.user_id).where(ChatSeat.room == room, ChatSeat.muted.is_(True))))
        ids -= set(db.scalars(select(ChatPresence.user_id).where(
            ChatPresence.room == room, ChatPresence.seen_at >= datetime.utcnow() - timedelta(seconds=10))))
    if not ids:
        return 0
    devices = [{"id": d.id, "endpoint": d.endpoint, "p256dh": d.p256dh, "auth": d.auth}
               for d in db.scalars(select(PushDevice).where(PushDevice.user_id.in_(ids)))]
    phones = phone.devices(db, ids)  # the Android app (Firebase), next to the browsers
    db.commit()  # hand the database connection back while we wait for the network
    if not devices and not phones:
        return 0
    short = body if len(body) <= 160 else body[:157] + "…"
    sent = _to_phones(db, phones, title, short, url, room or url) if phones else 0
    if not devices:
        return sent
    payload = json.dumps({"title": title[:80], "body": short, "url": url, "tag": room or url}).encode()
    answers = list(_pool.map(lambda d: _send(d, payload), devices))
    gone = [d["id"] for d, code in zip(devices, answers) if code in (404, 410)]
    if gone:  # they removed the app or switched notifications off
        for row in db.scalars(select(PushDevice).where(PushDevice.id.in_(gone))).all():
            db.delete(row)
        db.commit()
    refused = {code for code in answers if code and code >= 300 and code not in (404, 410)}
    if refused:
        log.warning("Push services answered %s", sorted(refused))
    return sent + sum(1 for code in answers if code and code < 300)


def _to_phones(db: Session, phones: list, title: str, body: str, url: str, tag: str) -> int:
    auth = phone._access_token()
    if not auth:
        return 0
    answers = list(_pool.map(lambda d: phone.send(d, title, body, url, tag, auth), phones))
    phone.forget(db, [d["id"] for d, a in zip(phones, answers) if a == "gone"])
    return answers.count("ok")


# ---------- this device ----------

class Keys(BaseModel):
    p256dh: str = Field(..., max_length=200)
    auth: str = Field(..., max_length=60)


class DeviceIn(BaseModel):
    endpoint: str = Field(..., max_length=1000)
    keys: Keys


class EndpointIn(BaseModel):
    endpoint: str = Field(..., max_length=1000)


def _find(db: Session, endpoint: str) -> Optional[PushDevice]:
    return db.scalar(select(PushDevice).where(PushDevice.endpoint_hash == hashlib.sha256(endpoint.encode()).hexdigest()))


def _usable(body: DeviceIn) -> bool:
    try:
        url = urlsplit(body.endpoint)
        host = url.hostname or ""
        if url.scheme != "https" or url.port not in (None, 443) or url.username \
                or not (host in HOSTS or host.endswith(HOST_ENDINGS)):
            return False
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _unb64(body.keys.p256dh))
        return len(_unb64(body.keys.auth)) == 16
    except ValueError:
        return False


@router.get("/push")
def push_info(user: User = Depends(current_user)):
    return {"key": public_key()}


@router.post("/push")
def add_device(body: DeviceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not _usable(body):
        raise HTTPException(400, "This browser's notifications aren't supported yet.")
    row = _find(db, body.endpoint)
    if not row:
        row = PushDevice(endpoint_hash=hashlib.sha256(body.endpoint.encode()).hexdigest(), endpoint=body.endpoint)
        db.add(row)
    row.user_id, row.p256dh, row.auth = user.id, body.keys.p256dh, body.keys.auth  # a shared phone: the last person wins
    db.commit()
    mine = db.scalars(select(PushDevice).where(PushDevice.user_id == user.id).order_by(PushDevice.id.desc())).all()
    for old in mine[MAX_DEVICES:]:
        db.delete(old)
    db.commit()
    return {"ok": True}


@router.delete("/push")
def remove_device(body: EndpointIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = _find(db, body.endpoint)
    if row and row.user_id == user.id:
        db.delete(row)
        db.commit()
    return {"ok": True}
