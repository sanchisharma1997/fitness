"""Deciding who gets a reminder right now: a notification on their phone if they have the app, otherwise an email.

A person gets one when ALL of these are true:
  - they turned reminders on,
  - it's inside their chosen hours (in their own time zone),
  - enough time has passed since the last one (their chosen "every N hours"),
  - they haven't hit today's goal yet (no nagging once you're done!).
"""
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import mailer
from .facts import fact_for
from .models import Intake, User

log = logging.getLogger("reminders")


def _zone(name: str):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return timezone.utc


def user_now(user: User) -> datetime:
    return datetime.now(_zone(user.timezone))


def user_today(user: User) -> date:
    return user_now(user).date()


def local_day(user: User, utc: datetime) -> date:
    """The person's own calendar day for a time we stored (always UTC, without a zone)."""
    return utc.replace(tzinfo=timezone.utc).astimezone(_zone(user.timezone)).date()


def is_due(user: User, now_utc: datetime) -> bool:
    if not user.reminders_on:
        return False
    local = now_utc.astimezone(_zone(user.timezone))
    if not (user.remind_from_hour <= local.hour < user.remind_to_hour):
        return False
    if user.last_reminded_at:
        gap = now_utc.replace(tzinfo=None) - user.last_reminded_at
        if gap < timedelta(hours=user.remind_every_hours) - timedelta(minutes=5):
            return False
    return True


def _remind(db: Session, user: User, glasses: int, fact: dict, move) -> str:
    """People with the phone app get a notification there instead of an email. Returns "phone", "email" or "" (neither)."""
    from . import phone
    if phone.has_device(db, user.id):
        left = max(user.daily_target - glasses, 0)
        text = f"You're at {glasses} of {user.daily_target} glasses, {left} to go. {fact['q']}"
        if phone.notify_one(db, user.id, "Time for some water 💧", text[:160], "/", "reminder"):
            return "phone"
    return "email" if mailer.send_reminder(user.email, user.name, glasses, user.daily_target, fact, move) else ""


def send_due_reminders(db: Session) -> int:
    now = datetime.now(timezone.utc)
    sent = 0
    for user in db.scalars(select(User).where(User.reminders_on.is_(True))):
        if not is_due(user, now):
            continue
        from .coach import todays_move  # here, not at the top, to avoid a loop of imports
        move = todays_move(db, user)  # first: a plan that starts today also changes the water goal
        today = db.scalar(select(Intake).where(Intake.user_id == user.id, Intake.day == user_today(user)))
        glasses = today.glasses if today else 0
        if glasses >= user.daily_target:
            continue
        fact = fact_for(user.fact_index)
        if _remind(db, user, glasses, fact, move):
            sent += 1
        # Move the clock on even if sending failed, so we never spam on retries
        user.last_reminded_at = now.replace(tzinfo=None)
        user.fact_index += 1
        db.commit()
    if sent:
        log.info("Sent %d reminder(s)", sent)
    return sent
