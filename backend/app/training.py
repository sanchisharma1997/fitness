"""Training level, rest days and time off: small lookups that goals, the coach and the Train page share.

The rules that keep hard training healthy:
  - A planned rest day counts as that day's movement goal, up to 2 a week (Monday to Sunday). It has to be
    planned: today or later, never for a day that has gone.
  - While training is paused for an injury or illness, movement isn't a goal at all. Nobody loses a streak by
    resting, and nothing in the app asks them to train.
  - Hardcore is for adults. It shows more (records, training load); it never gives more points.
"""
from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import HealthProfile, RestDay, TrainingPause, TrainingSettings, User

EASY, REGULAR, HARDCORE = "easy", "regular", "hardcore"
ADULT = 18
MAX_REST_A_WEEK = 2


def is_adult(p: Optional[HealthProfile]) -> bool:
    return bool(p and p.age and p.age >= ADULT)


def level(db: Session, user: User, p: Optional[HealthProfile]) -> str:
    s = db.get(TrainingSettings, user.id)
    if not s:
        return REGULAR
    return REGULAR if s.level == HARDCORE and not is_adult(p) else s.level


def is_rest(db: Session, user: User, day: date) -> bool:
    return db.scalar(select(RestDay.id).where(RestDay.user_id == user.id, RestDay.day == day)) is not None


def is_paused(db: Session, user: User, day: date) -> bool:
    return db.scalar(select(TrainingPause.id).where(
        TrainingPause.user_id == user.id, TrainingPause.started_on <= day,
        (TrainingPause.ended_on.is_(None)) | (TrainingPause.ended_on > day)).limit(1)) is not None
