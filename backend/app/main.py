import asyncio
import logging
import os
import random
import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from . import badges, barcodes, health_sync, inbox, mailer, matches, people, phone, push, scores, workouts
from .brand import APP_NAME
from .auth import ADMIN_EMAILS, DEV_LOGIN, GOOGLE_CLIENT_ID, GOOGLE_IOS_CLIENT_ID, current_user, make_token, require_admin, verify_google_credential
from .db import Base, engine, get_db
from .facts import FACTS, fact_for
from .chat import router as chat_router, send_group_nudges
from .coach import router as coach_router
from .goals import linked_group_id, router as goals_router
from .social import router as social_router
from .tracking import router as tracking_router
from .health import router as health_router
from .models import (APP_ADMIN, APP_USER, CAPTAIN, MEMBER, OWNER, Activity, ChatMessage, ChatPhoto, DayReview, FoodEntry, Group, InviteLink,
                     AiUsage, ChatPresence, ChatReport, DirectChat, DirectMessage, Goal, GoalDay, HealthProfile, PhotoFlag,
                     AlcoholLog, BodyMeasurement, DayScore, EarnedBadge, Friendship, GroupArrival, HabitSettings, Intake, Invite, Membership, Plan, SleepLog, Supplement,
                     SupplementLog, User, ChatSeat, PushDevice, Reaction, RestDay, TrainingPause, TrainingSettings, Workout,
                     BigDay, MatchAnswer, AppDevice, SyncedWorkout)
from .reminders import send_due_reminders, user_today

logging.basicConfig(level=logging.INFO)
app = FastAPI(title=f"{APP_NAME} API")

origins = [o for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


class LimitBusyRequests:
    """Work on a limited number of requests at once; the rest wait their turn.

    Requests run on 40 shared threads, and each needs a database connection. With a small
    connection pool, 40+ requests at once could leave every thread waiting for a connection
    while the requests holding the connections wait for a thread, and nothing moves.
    Staying under 40 always leaves a thread free to finish.
    """

    def __init__(self, app, limit: int = 30):
        self.app, self.slots = app, asyncio.Semaphore(limit)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        async with self.slots:
            await self.app(scope, receive, send)


app.add_middleware(LimitBusyRequests)
app.include_router(health_router)  # private: body details, food, steps
app.include_router(barcodes.router)  # packaged food by its barcode
app.include_router(coach_router)  # private: Claude's plans and day reviews
app.include_router(chat_router)  # group chat (members only)
app.include_router(goals_router)  # private: personal goals
app.include_router(tracking_router)  # private: daily goals, sleep, vitamins, measurements
app.include_router(workouts.router)  # private: workouts, level, rest days, records
app.include_router(matches.router)  # a group's matches and who's playing; private: my own big day
app.include_router(scores.router)  # private: daily score, streak and shields
app.include_router(badges.router)  # private, except badges someone chooses to show
app.include_router(people.router)  # friends, and adding them to groups
app.include_router(inbox.router)  # all my chats in one list
app.include_router(push.router)  # notifications
app.include_router(phone.router)  # notifications in the phone app
app.include_router(health_sync.router)  # private: steps and workouts from the phone's health app
app.include_router(social_router)  # coach switch, challenges, private chats

COLORS = ["#1aa7ec", "#ff6b4a", "#7b61ff", "#ffb703", "#06b6a4", "#e84393", "#3d5afe", "#f77f00"]
MAX_GLASSES = 40
TASK_KEY = os.getenv("TASK_KEY", "")  # shared secret for the reminder timer

FRIENDLY = {
    "email": "That email doesn't look quite right",
    "name": "Please add a name (up to 80 letters)",
    "daily_target": "Daily goal should be between 1 and 40 glasses",
    "glasses": "Glasses should be between 0 and 40",
    "role": "Pick captain or member",
    "remind_every_hours": "Reminders can be every 1 to 6 hours",
    "remind_from_hour": "Pick a start time between 0 and 23",
    "remind_to_hour": "Pick an end time between 1 and 24",
    "timezone": "That time zone isn't recognised",
    "height_cm": "Height should be between 90 and 250 cm",
    "weight_kg": "Weight should be between 20 and 300 kg",
    "age": "Age should be between 10 and 110",
    "step_goal": "Step goal should be between 1,000 and 50,000",
    "minutes": "Sleep should be between 0 and 16 hours",
    "drinks": "Drinks should be between 0 and 30",
    "detail": "Keep the note under 60 letters",
    "weekdays": "Pick at least one day",
    "sleep_goal_min": "Sleep goal should be between 6 and 11 hours",
    "protein_goal_g": "Protein goal should be between 20 and 250 g",
    "fiber_goal_g": "Fibre goal should be between 10 and 60 g",
    "steps": "Steps should be between 0 and 150,000",
    "workout_minutes": "Workout time should be between 1 minute and 10 hours",
    "effort": "Pick how hard it felt",
    "sets": "Sets should be between 1 and 30",
    "reps": "Reps should be between 1 and 500",
    "kg": "Weight lifted should be between 0 and 600 kg",
    "distance_km": "Distance should be more than 0 and up to 500 km",
    "repeats": "Intervals can repeat 1 to 100 times",
    "work_s": "Each interval should be 5 seconds to 1 hour",
    "rest_s": "Rest between intervals can be up to 1 hour",
    "count": "That number should be between 1 and 100,000",
    "favourites": "You can star up to 20 workouts",
    "note": "Keep the note under 300 letters",
    "title": "Give it a name of up to 60 letters",
    "answer": "Say in, maybe or out",
    "sport": "Name the sport in 2 to 40 letters, without links or symbols",
    "workout_days": "Pick 0 to 7 days a week",
    "text": "Tell me what you ate (up to 500 letters)",
    "calories": "Calories should be between 0 and 5,000",
    "goal": "Keep your goal under 300 letters",
    "question": "Ask something between 3 and 500 letters",
    "cycle_days": "Cycle length should be between 21 and 40 days",
    "weight_kg": "Weight should be between 20 and 300 kg",
    "image": "That photo is too big or didn't come through. Try again.",
}


@app.exception_handler(RequestValidationError)
def friendly_validation(_req: Request, exc: RequestValidationError):
    msgs = []
    for err in exc.errors():
        field = str(err.get("loc", ["", ""])[-1])
        msg = FRIENDLY.get(field, "Some details look off — please check and try again")
        if msg not in msgs:
            msgs.append(msg)
    return JSONResponse(status_code=422, content={"detail": ". ".join(msgs)})


@app.on_event("startup")
def create_tables() -> None:
    Base.metadata.create_all(engine)
    _add_column("direct_messages", "reply_to", "INTEGER")
    _add_column("group_matches", "sport", "VARCHAR(40)")
    _add_column("big_days", "sport", "VARCHAR(40)")


def _add_column(table: str, column: str, kind: str) -> None:
    """create_all() never changes a table that already exists, so new columns are added here."""
    def there() -> bool:
        return any(c["name"] == column for c in inspect(engine).get_columns(table))
    if there():
        return
    try:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind} NULL"))
    except DBAPIError:  # another copy of the app did it at the same moment
        if not there():
            raise


# ---------- request shapes ----------

class GoogleIn(BaseModel):
    credential: str
    join_token: Optional[str] = None
    timezone: Optional[str] = Field(None, max_length=64)


class DevLoginIn(BaseModel):
    email: EmailStr
    name: str = Field("Tester", min_length=1, max_length=80)
    join_token: Optional[str] = None
    timezone: Optional[str] = Field(None, max_length=64)


class ProfileIn(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    daily_target: Optional[int] = Field(None, ge=1, le=MAX_GLASSES)
    color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    reminders_on: Optional[bool] = None
    remind_every_hours: Optional[int] = Field(None, ge=1, le=6)
    remind_from_hour: Optional[int] = Field(None, ge=0, le=23)
    remind_to_hour: Optional[int] = Field(None, ge=1, le=24)
    timezone: Optional[str] = Field(None, max_length=64)


class IntakeIn(BaseModel):
    glasses: int = Field(ge=0, le=MAX_GLASSES)
    teas: int = Field(0, ge=0, le=MAX_GLASSES)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class EmailInviteIn(BaseModel):
    email: EmailStr


class RoleIn(BaseModel):
    role: str = Field(pattern="^(captain|member)$")


class AppRoleIn(BaseModel):
    role: str = Field(pattern="^(admin|user)$")


# ---------- helpers ----------

def user_out(u: User) -> dict:
    return {
        "id": u.id, "name": u.name, "email": u.email, "picture": u.picture, "role": u.role,
        "daily_target": u.daily_target, "color": u.color,
        "reminders_on": u.reminders_on, "remind_every_hours": u.remind_every_hours,
        "remind_from_hour": u.remind_from_hour, "remind_to_hour": u.remind_to_hour,
        "timezone": u.timezone,
    }


def new_token() -> str:
    return secrets.token_urlsafe(12)


def join_link(g: Group) -> str:
    return f"{mailer.APP_URL}/join/{g.invite_token}"


def membership(db: Session, group_id: int, user: User) -> Optional[Membership]:
    return db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user.id))


def require_member(db: Session, group_id: int, user: User) -> Membership:
    m = membership(db, group_id, user)
    if not m:
        raise HTTPException(404, "You're not in this group")
    return m


def require_runner(db: Session, group_id: int, user: User) -> Membership:
    """Owner or captain: the people who run a group."""
    m = require_member(db, group_id, user)
    if m.role not in (OWNER, CAPTAIN):
        raise HTTPException(403, "Only the group's owner or captains can do that")
    return m


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def save_intake(db: Session, user: User, day: date, glasses: int, teas: int) -> Intake:
    teas = min(teas, glasses)
    row = db.scalar(select(Intake).where(Intake.user_id == user.id, Intake.day == day))
    if row is None:
        row = Intake(user_id=user.id, day=day)
        db.add(row)
    row.glasses, row.teas = glasses, teas
    try:
        db.commit()
    except IntegrityError:  # two quick taps raced to create the same row
        db.rollback()
        row = db.scalar(select(Intake).where(Intake.user_id == user.id, Intake.day == day))
        row.glasses, row.teas = glasses, teas
        db.commit()
    return row


def intake_out(i: Intake) -> dict:
    return {"user_id": i.user_id, "day": i.day.isoformat(), "glasses": i.glasses, "teas": i.teas}


# ---------- sign-in ----------
# The app is closed to strangers. You can get in if you are:
#   - already a user, or listed in ADMIN_EMAILS, or
#   - invited to a group by email, or
#   - arriving with a valid group share link / QR code, or
#   - arriving with a friend's app invite link (/invite/...).

@app.get("/api/config")
def config():
    return {"google_client_id": GOOGLE_CLIENT_ID, "google_ios_client_id": GOOGLE_IOS_CLIENT_ID, "dev_login": DEV_LOGIN}


def valid_zone(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
        return name
    except Exception:
        return None


def sign_in(db: Session, email: str, name: str, picture: Optional[str], sub: Optional[str],
            join_token: Optional[str], tz: Optional[str] = None) -> dict:
    email = email.lower()
    user = db.scalar(select(User).where(User.email == email))
    invites = db.scalars(select(Invite).where(Invite.email == email, Invite.accepted_at.is_(None))).all()
    friend_id = db.scalar(select(InviteLink.user_id).where(InviteLink.token == join_token)) if join_token else None
    link_ok = bool(join_token) and (
        friend_id is not None or db.scalar(select(Group.id).where(Group.invite_token == join_token)) is not None)
    boss = email in ADMIN_EMAILS

    if not user:
        if not (boss or invites or link_ok):
            raise HTTPException(
                403, f"{APP_NAME} is invite-only. Ask a friend for their invite link."
            )
        user = User(email=email, name=(name or email.split("@")[0])[:80], picture=picture,
                    google_sub=sub, role=APP_ADMIN if boss else APP_USER, color=random.choice(COLORS),
                    timezone=valid_zone(tz) or "UTC")  # start with the phone's time zone
        db.add(user)
        db.flush()
    elif boss and user.role != APP_ADMIN:
        user.role = APP_ADMIN
    if sub and not user.google_sub:
        user.google_sub = sub
    if picture:
        user.picture = picture

    # Accept any email invites waiting for this address
    for inv in invites:
        if not membership(db, inv.group_id, user):
            db.add(Membership(group_id=inv.group_id, user_id=user.id, role=MEMBER))
        inv.accepted_at = datetime.utcnow()
    friends = {friend_id, *(inv.invited_by for inv in invites)} - {None}
    user.last_seen = datetime.utcnow()
    db.commit()
    for other in friends:  # whoever invited them is now a friend
        people.connect(db, other, user.id)
    return {"token": make_token(user.id), "user": user_out(user)}


@app.post("/api/auth/google")
def google_login(body: GoogleIn, db: Session = Depends(get_db)):
    info = verify_google_credential(body.credential)
    return sign_in(db, info["email"], info.get("given_name") or info.get("name", ""),
                   info.get("picture"), info["sub"], body.join_token, body.timezone)


@app.post("/api/auth/dev")
def dev_login(body: DevLoginIn, db: Session = Depends(get_db)):
    if not DEV_LOGIN:
        raise HTTPException(404)
    return sign_in(db, body.email, body.name, None, None, body.join_token, body.timezone)


# ---------- me: my profile, my glasses ----------

@app.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.last_seen = datetime.utcnow()
    db.commit()
    from .coach import start_due_plan
    start_due_plan(db, user)  # a plan that begins today brings its own water goal
    groups = [
        {"id": m.group.id, "name": m.group.name, "role": m.role, "members": len(m.group.memberships)}
        for m in sorted(user.memberships, key=lambda m: m.joined_at)
    ]
    has_health = db.scalar(select(HealthProfile.id).where(HealthProfile.user_id == user.id)) is not None
    return {"user": user_out(user), "groups": groups, "today": user_today(user).isoformat(),
            "has_health_profile": has_health, "added_to": people.news(db, user)}


@app.patch("/api/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_none=True)
    if "timezone" in changes:
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(changes["timezone"])
        except Exception:
            raise HTTPException(422, FRIENDLY["timezone"])
    for field, value in changes.items():
        setattr(user, field, value.strip() if isinstance(value, str) else value)
    if user.remind_to_hour <= user.remind_from_hour:
        raise HTTPException(422, "The reminder end time needs to be after the start time")
    db.commit()
    if "daily_target" in changes:
        scores.logged(db, user, user_today(user))
    return user_out(user)


@app.get("/api/me/week")
def my_week(start: Optional[date] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    monday = monday_of(start or user_today(user))
    rows = db.scalars(select(Intake).where(
        Intake.user_id == user.id, Intake.day >= monday - timedelta(days=28), Intake.day <= monday + timedelta(days=6)
    )).all()
    return {"week_start": monday.isoformat(), "intake": [intake_out(i) for i in rows]}


@app.put("/api/me/intake/{day}")
def set_my_intake(day: date, body: IntakeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if day > user_today(user):
        raise HTTPException(400, "Can't log water in the future")
    if day < user_today(user) - timedelta(days=60):
        raise HTTPException(400, "That's too far back to change")
    out = intake_out(save_intake(db, user, day, body.glasses, body.teas))
    scores.logged(db, user, day)  # this sip may complete the day, or a group streak
    return out


@app.post("/api/me/test-reminder")
def test_reminder(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = db.scalar(select(Intake).where(Intake.user_id == user.id, Intake.day == user_today(user)))
    fact = fact_for(user.fact_index)
    user.fact_index += 1
    db.commit()
    from .coach import todays_move
    from .reminders import _remind
    how = _remind(db, user, today.glasses if today else 0, fact, todays_move(db, user))
    return {"sent": bool(how), "phone": how == "phone"}


@app.get("/api/facts")
def facts():
    return FACTS


# ---------- groups ----------

@app.post("/api/groups")
def create_group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = Group(name=body.name.strip(), invite_token=new_token())
    g.memberships.append(Membership(user_id=user.id, role=OWNER))
    db.add(g)
    db.commit()
    return {"id": g.id}


@app.get("/api/groups/{group_id}")
def group_week(group_id: int, start: Optional[date] = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = require_member(db, group_id, user)
    g = mine.group
    monday = monday_of(start or user_today(user))
    ids = [m.user_id for m in g.memberships]
    rows = db.scalars(select(Intake).where(
        Intake.user_id.in_(ids), Intake.day >= monday, Intake.day <= monday + timedelta(days=6)
    )).all()
    runner = mine.role in (OWNER, CAPTAIN)
    shown = badges.shown_by(db, ids)
    return {
        "group": {"id": g.id, "name": g.name, "my_role": mine.role,
                  "share_link": join_link(g) if runner else None},
        "week_start": monday.isoformat(),
        "members": [
            {"user_id": m.user_id, "name": m.user.name, "picture": m.user.picture, "color": m.user.color,
             "daily_target": m.user.daily_target, "role": m.role, "is_me": m.user_id == user.id,
             "badges": shown[m.user_id]}
            for m in g.memberships
        ],
        "intake": [intake_out(i) for i in rows],
        "scores": scores.week_scores(db, [m.user for m in g.memberships], monday),
    }


@app.patch("/api/groups/{group_id}")
def rename_group(group_id: int, body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = require_runner(db, group_id, user).group
    g.name = body.name.strip()
    db.commit()
    return {"ok": True}


@app.delete("/api/groups/{group_id}")
def delete_group(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = require_member(db, group_id, user)
    if m.role != OWNER:
        raise HTTPException(403, "Only the owner can delete the group")
    db.delete(m.group)  # everyone's glasses stay with them; only the scoreboard goes
    db.commit()
    return {"ok": True}


@app.post("/api/groups/{group_id}/new-link")
def new_link(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = require_runner(db, group_id, user).group
    g.invite_token = new_token()
    db.commit()
    return {"share_link": join_link(g)}


@app.get("/api/groups/{group_id}/invites")
def list_invites(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_runner(db, group_id, user)
    rows = db.scalars(select(Invite).where(Invite.group_id == group_id, Invite.accepted_at.is_(None))
                      .order_by(Invite.created_at.desc())).all()
    return [{"id": i.id, "email": i.email, "created_at": i.created_at.isoformat()} for i in rows]


@app.post("/api/groups/{group_id}/invites")
def invite_by_email(group_id: int, body: EmailInviteIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    g = require_runner(db, group_id, user).group
    email = body.email.lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing and membership(db, g.id, existing):
        raise HTTPException(409, "They're already in this group")
    inv = db.scalar(select(Invite).where(Invite.email == email, Invite.group_id == g.id))
    if not inv:
        inv = Invite(email=email, group_id=g.id, invited_by=user.id)
        db.add(inv)
    inv.accepted_at = None
    inv.created_at = datetime.utcnow()
    db.commit()
    sent = mailer.send_invite(email, user.name, g.name, join_link(g))
    return {"id": inv.id, "emailed": sent}


@app.delete("/api/groups/{group_id}/invites/{invite_id}")
def cancel_invite(group_id: int, invite_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_runner(db, group_id, user)
    inv = db.get(Invite, invite_id)
    if inv and inv.group_id == group_id:
        db.delete(inv)
        db.commit()
    return {"ok": True}


@app.patch("/api/groups/{group_id}/members/{user_id}")
def set_member_role(group_id: int, user_id: int, body: RoleIn,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = require_member(db, group_id, user)
    if mine.role != OWNER:
        raise HTTPException(403, "Only the owner can change roles")
    target = db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user_id))
    if not target or target.role == OWNER:
        raise HTTPException(400, "Can't change that person's role")
    target.role = body.role
    db.commit()
    return {"ok": True}


@app.delete("/api/groups/{group_id}/members/{user_id}")
def remove_member(group_id: int, user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = require_runner(db, group_id, user)
    target = db.scalar(select(Membership).where(Membership.group_id == group_id, Membership.user_id == user_id))
    if not target:
        return {"ok": True}
    if target.user_id == user.id:
        raise HTTPException(400, "Use 'Leave group' to remove yourself")
    if target.role == OWNER or (target.role == CAPTAIN and mine.role != OWNER):
        raise HTTPException(403, "You can't remove them")
    matches.forget(db, group_id, target.user_id)
    db.delete(target)
    db.commit()
    return {"ok": True}


@app.delete("/api/groups/{group_id}/leave")
def leave_group(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    mine = require_member(db, group_id, user)
    g = mine.group
    others = [m for m in g.memberships if m.user_id != user.id]
    if mine.role == OWNER:
        if not others:
            db.delete(g)
            db.commit()
            return {"ok": True, "deleted": True}
        heir = next((m for m in others if m.role == CAPTAIN), others[0])
        heir.role = OWNER  # hand the group over to a captain (or the longest-standing member)
    people.note_left(db, group_id, user.id)
    matches.forget(db, group_id, user.id)
    db.delete(mine)
    db.commit()
    return {"ok": True}


# ---------- inviting friends to the app ----------

def _my_invite_link(db: Session, user: User, fresh: bool = False) -> dict:
    row = db.get(InviteLink, user.id)
    if row is None or fresh:
        token = new_token()
        if row:
            row.token = token  # the old link stops working
        else:
            db.add(InviteLink(user_id=user.id, token=token))
        try:
            db.commit()
        except IntegrityError:  # two screens asked at once: use the one that won
            db.rollback()
        row = db.get(InviteLink, user.id)
    return {"link": f"{mailer.APP_URL}/invite/{row.token}"}


@app.get("/api/me/invite-link")
def my_invite_link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _my_invite_link(db, user)


@app.post("/api/me/invite-link/new")
def new_invite_link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _my_invite_link(db, user, fresh=True)


# ---------- joining by link / QR ----------

@app.get("/api/join/{token}")
def join_preview(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = db.scalar(select(Group).where(Group.invite_token == token))
    if not g:
        raise HTTPException(404, "This link has expired or doesn't exist. Ask for a fresh one.")
    owner = next((m.user.name for m in g.memberships if m.role == OWNER), None)
    return {"group": {"id": g.id, "name": g.name, "members": len(g.memberships), "owner": owner},
            "already_member": membership(db, g.id, user) is not None}


@app.post("/api/join/{token}")
def join(token: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = db.scalar(select(Group).where(Group.invite_token == token))
    if not g:
        raise HTTPException(404, "This link has expired or doesn't exist. Ask for a fresh one.")
    if not membership(db, g.id, user):
        db.add(Membership(group_id=g.id, user_id=user.id, role=MEMBER))
        people.note_joined(db, g.id, user.id)
        for inv in db.scalars(select(Invite).where(Invite.group_id == g.id, Invite.email == user.email)):
            inv.accepted_at = datetime.utcnow()
        db.commit()
    return {"id": g.id}


# ---------- app admin ----------

@app.get("/api/admin/users")
def admin_users(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.created_at)).all()
    flags: dict = {}
    for f in db.scalars(select(PhotoFlag)):
        flags[f.user_id] = flags.get(f.user_id, 0) + 1
    return [
        {**user_out(u), "groups": [m.group.name for m in u.memberships], "blocked_photos": flags.get(u.id, 0),
         "last_seen": u.last_seen.isoformat() if u.last_seen else None, "locked": u.email in ADMIN_EMAILS}
        for u in users
    ]


@app.patch("/api/admin/users/{user_id}")
def admin_set_role(user_id: int, body: AppRoleIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "Person not found")
    if target.email in ADMIN_EMAILS or target.id == user.id:
        raise HTTPException(400, "The main admin always stays admin")
    target.role = body.role
    db.commit()
    return {"ok": True}


@app.delete("/api/admin/users/{user_id}")
def admin_remove(user_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        return {"ok": True}
    if target.email in ADMIN_EMAILS or target.id == user.id:
        raise HTTPException(400, "The main admin can't be removed")
    remove_person(db, target)
    return {"ok": True}


class DeleteMeIn(BaseModel):
    confirm: str = Field(..., max_length=20)


@app.delete("/api/me")
def delete_me(body: DeleteMeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Anyone can delete their own account and everything they logged (Google Play asks for this too)."""
    if body.confirm.strip().lower() != "delete":
        raise HTTPException(400, 'Type "delete" to confirm')
    remove_person(db, user)
    return {"ok": True}


def remove_person(db: Session, target: User) -> None:
    """Remove someone and everything that's theirs. Groups they own pass to a captain or another member."""
    first = (target.name.split() or ["Someone"])[0]
    own_link = db.get(InviteLink, target.id)
    if own_link:
        db.delete(own_link)
    for m in list(target.memberships):  # pass on any groups they own
        if m.role == OWNER:
            others = [o for o in m.group.memberships if o.user_id != target.id]
            if others:
                next((o for o in others if o.role == CAPTAIN), others[0]).role = OWNER
            else:
                db.delete(m.group)
    for inv in db.scalars(select(Invite).where(Invite.invited_by == target.id)):
        inv.invited_by = None
    for inv in db.scalars(select(Invite).where(Invite.email == target.email)):
        db.delete(inv)  # it holds their email address, and would let them back in
    for f in db.scalars(select(Friendship).where((Friendship.user_a == target.id) | (Friendship.user_b == target.id))):
        db.delete(f)
    for a in db.scalars(select(GroupArrival).where(GroupArrival.added_by == target.id)):
        a.added_by = None
    # What the coach said back to them (about their meal photos, say)
    theirs = select(ChatMessage.id).where(ChatMessage.user_id == target.id)
    for msg in db.scalars(select(ChatMessage).where(ChatMessage.user_id.is_(None), ChatMessage.reply_to.in_(theirs))):
        db.delete(msg)
    for msg in db.scalars(select(ChatMessage).where(ChatMessage.user_id == target.id)):
        for photo in db.scalars(select(ChatPhoto).where(ChatPhoto.message_id == msg.id)):
            db.delete(photo)
        db.delete(msg)
    for goal in db.scalars(select(Goal).where(Goal.user_id == target.id)):
        for gd in db.scalars(select(GoalDay).where(GoalDay.goal_id == goal.id)):
            db.delete(gd)
        for cheer in db.scalars(select(ChatMessage).where(  # "Asha finished Day 5 of 75 in ..." in the challenge's group
                ChatMessage.kind == "cheer", ChatMessage.group_id == linked_group_id(goal),
                ChatMessage.text.contains(f" {first} ", autoescape=True), ChatMessage.text.contains(goal.title, autoescape=True))):
            db.delete(cheer)
        db.delete(goal)
    for m in db.scalars(select(DirectMessage).where(DirectMessage.user_id == target.id)):
        db.delete(m)
    for c in db.scalars(select(DirectChat).where((DirectChat.user_a == target.id) | (DirectChat.user_b == target.id))):
        for m in db.scalars(select(DirectMessage).where(DirectMessage.chat_id == c.id)):
            db.delete(m)
        db.delete(c)
    for s in db.scalars(select(Supplement).where(Supplement.user_id == target.id)):
        for row in db.scalars(select(SupplementLog).where(SupplementLog.supplement_id == s.id)):
            db.delete(row)
        db.delete(s)
    for table in (Intake, HealthProfile, Activity, FoodEntry, Plan, DayReview, AiUsage, PhotoFlag, ChatReport, ChatPresence,
                  HabitSettings, SleepLog, AlcoholLog, BodyMeasurement, DayScore, EarnedBadge, GroupArrival,
                  ChatSeat, Reaction, PushDevice, Workout, TrainingSettings, RestDay, TrainingPause, MatchAnswer, BigDay,
                  AppDevice, SyncedWorkout):  # their private data goes too
        for row in db.scalars(select(table).where(table.user_id == target.id)):
            db.delete(row)
    db.delete(target)
    db.commit()


# ---------- reminder timer ----------
# Something outside the app calls this every few minutes (locally: the
# "reminders" container in docker-compose; on Google Cloud: Cloud Scheduler).

@app.post("/api/tasks/reminders")
def run_reminders(x_task_key: str = Header(""), db: Session = Depends(get_db)):
    if not TASK_KEY or not secrets.compare_digest(x_task_key, TASK_KEY):
        raise HTTPException(403)
    return {"sent": send_due_reminders(db), "nudges": send_group_nudges(db)}


@app.get("/api/health")
def health():
    return {"ok": True}


# iPhones ask the site which app may open its invite links (Android's answer is the file assetlinks.json). The answer
# names the Apple team, which is a setting on Cloud Run: docs/ios-app.md. Not a secret. Until it's set, links open in Safari.
APPLE_TEAM_ID = os.getenv("APPLE_TEAM_ID", "").strip()


@app.get("/.well-known/apple-app-site-association", include_in_schema=False)
def apple_links():
    if not re.fullmatch(r"[A-Z0-9]{10}", APPLE_TEAM_ID):
        raise HTTPException(404)
    return {"applinks": {"details": [{
        "appIDs": [f"{APPLE_TEAM_ID}.com.fitnesssquad.app"],
        "components": [{"/": "/join/*"}, {"/": "/invite/*"}],
    }]}}


# ---------- serve the built Vue app ----------

STATIC_DIR = Path(os.getenv("STATIC_DIR", Path(__file__).resolve().parent.parent / "static"))
if STATIC_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        file = (STATIC_DIR / path).resolve()
        if path and file.is_file() and file.is_relative_to(STATIC_DIR.resolve()):
            return FileResponse(file)
        # Always ask for the newest page. Otherwise a phone that is offline shows an old copy instead of the app's offline page.
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
