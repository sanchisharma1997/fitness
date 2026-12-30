"""Google sign-in + app session tokens + role checks.

Flow: the browser signs in with Google (Google Identity Services) and sends
the Google ID token to POST /api/auth/google. We verify it with Google's
public keys (audience = our OAuth client id, email verified), check that the
email is invited (or listed in ADMIN_EMAILS), then issue our own short JWT.
"""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy.orm import Session

from .db import get_db
from .models import APP_ADMIN, User

SECRET_KEY = os.getenv("SECRET_KEY") or "dev-only-secret-change-me-in-production-please"
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_IOS_CLIENT_ID = os.getenv("GOOGLE_IOS_CLIENT_ID", "")  # only the iPhone app uses it. Not a secret.
# Comma-separated Gmail addresses that are always admins
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}
# Local testing only: lets you "sign in" as any email without Google. Never set on Cloud Run.
DEV_LOGIN = os.getenv("DEV_LOGIN") == "1"
TOKEN_DAYS = 14

bearer = HTTPBearer(auto_error=False)
_google_req = google_requests.Request()


def verify_google_credential(credential: str) -> dict:
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in isn't set up yet (GOOGLE_CLIENT_ID missing)")
    try:
        info = id_token.verify_oauth2_token(credential, _google_req, GOOGLE_CLIENT_ID)
    except ValueError:
        raise HTTPException(401, "Google sign-in didn't go through — try again")
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(401, "Google sign-in didn't go through — try again")
    if not info.get("email_verified"):
        raise HTTPException(401, "Please use a Google account with a verified email")
    return info


def make_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": exp}, SECRET_KEY, algorithm="HS256")


def current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in")
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != APP_ADMIN:
        raise HTTPException(403, "Only the admin can do that")
    return user
