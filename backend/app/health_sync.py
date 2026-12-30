"""PRIVATE: steps and workouts from the phone's health app (Health Connect on Android, Apple Health later).

The app only READS steps and exercise sessions there, and never writes anything back. Groups never see the raw
data: it lands in the same places as typed steps and workouts, so scores, streaks and badges treat both alike.

Rules, so nothing counts twice and a synced day can't earn more than a typed one:
  - Steps: the phone sends step totals per hour. They're added up into the person's OWN days (their time zone,
    not the phone's), and a day's steps become the larger of what they typed and what the phone counted, never
    the sum. Capped like typed steps (150,000 a day).
  - Workouts: each one is added once, ever (synced_workouts remembers it, even after it's deleted, so a deleted
    one never comes back). Skipped when they already typed the same kind of workout that day, when two apps on the
    phone recorded the same session (a watch's app and Strava, say), or when it would take the day past 24 hours. Shorter than 5 minutes is ignored; longer than 10 hours is cut to 10.
  - Only the last week: older days are left alone.
"""
import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, AwareDatetime, BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import scores, tracking, workouts
from .auth import current_user
from .db import get_db
from .models import Activity, SyncedWorkout, User, Workout
from .reminders import local_day, user_today
from .workout_library import KINDS

router = APIRouter(prefix="/api/me")

DAYS_BACK = 6  # today and the 6 days before it
MOST_STEPS = 150000  # same as typing them in (health.ActivityIn)
SHORTEST = 5  # minutes
LONGEST = 600  # minutes, same as typing one in
NOTE = {"health_connect": "Added from Health Connect", "apple_health": "Added from Apple Health"}

# The plugin's workout names (the same on Android and iPhone) -> our workout keys. Anything else is a home workout.
FROM_PHONE = {
    "walking": "walk", "wheelchairWalkPace": "walk", "running": "run", "wheelchairRunPace": "run",
    "trackAndField": "run", "runningTreadmill": "treadmill", "hiking": "hiking", "snowshoeing": "hiking",
    "cycling": "cycle", "handCycling": "cycle", "bikingStationary": "spin",
    "swimming": "swim", "swimmingPool": "swim", "swimmingOpenWater": "swim", "waterFitness": "swim", "waterPolo": "swim",
    "rowing": "rowing", "rowingMachine": "rowing", "paddling": "rowing", "paddleSports": "rowing",
    "elliptical": "elliptical", "stairClimbing": "stairs", "stairs": "stairs", "stairClimbingMachine": "stairs",
    "stepTraining": "stairs",
    "highIntensityIntervalTraining": "hiit", "burpee": "hiit", "bootCamp": "circuit", "exerciseClass": "circuit",
    "mixedCardio": "circuit", "crossTraining": "crossfit", "jumpRope": "skipping", "jumpingJack": "home",
    "boxing": "boxing", "kickboxing": "boxing", "martialArts": "martial_arts", "wrestling": "martial_arts",
    "fencing": "martial_arts",
    "strengthTraining": "gym", "traditionalStrengthTraining": "gym", "functionalStrengthTraining": "full_body",
    "weightlifting": "gym", "deadlift": "powerlifting", "benchPress": "upper_body", "barbellShoulderPress": "upper_body",
    "latPullDown": "upper_body", "backExtension": "upper_body", "dumbbellCurlLeftArm": "upper_body",
    "dumbbellCurlRightArm": "upper_body", "dumbbellFrontRaise": "upper_body", "dumbbellLateralRaise": "upper_body",
    "dumbbellTricepsExtensionLeftArm": "upper_body", "dumbbellTricepsExtensionRightArm": "upper_body",
    "dumbbellTricepsExtensionTwoArm": "upper_body", "lunge": "lower_body", "calisthenics": "calisthenics",
    "coreTraining": "core", "plank": "core", "crunch": "core", "benchSitUp": "core", "forwardTwist": "core",
    "upperTwist": "core",
    "yoga": "yoga", "pilates": "pilates", "barre": "pilates", "taiChi": "mobility", "flexibility": "stretching",
    "stretching": "stretching", "cooldown": "stretching", "preparationAndRecovery": "mobility",
    "mindAndBody": "breathing", "guidedBreathing": "breathing", "meditation": "breathing",
    "dance": "dance", "dancing": "dance", "socialDance": "dance", "cardioDance": "zumba",
    "cricket": "cricket_match", "badminton": "badminton", "soccer": "football", "americanFootball": "football",
    "australianFootball": "football", "rugby": "football", "tennis": "tennis", "pickleball": "tennis",
    "tableTennis": "table_tennis", "basketball": "basketball", "volleyball": "volleyball", "hockey": "hockey",
    "iceHockey": "hockey", "rollerHockey": "hockey", "squash": "squash", "racquetball": "squash",
    "baseball": "sport", "softball": "sport", "golf": "sport", "handball": "sport", "lacrosse": "sport",
    "bowling": "sport", "archery": "sport", "curling": "sport", "discSports": "sport", "frisbeedisc": "sport",
    "equestrianSports": "sport",
    "skating": "skating", "skatingSports": "skating", "iceSkating": "skating", "play": "kids_play",
    "climbing": "outdoor", "rockClimbing": "outdoor", "skiing": "outdoor", "crossCountrySkiing": "outdoor",
    "downhillSkiing": "outdoor", "snowboarding": "outdoor", "snowSports": "outdoor", "surfing": "outdoor",
    "surfingSports": "outdoor", "sailing": "outdoor", "waterSports": "outdoor",
}
OTHER = "home"


def _sane(t: datetime) -> datetime:
    if not 2000 <= t.year <= 2100:  # the very first and last years can't be moved to another time zone
        raise ValueError("not a real time")
    return t


Moment = Annotated[AwareDatetime, AfterValidator(_sane)]  # always with its time zone, as the phone gives it


class HourIn(BaseModel):
    start: Moment
    steps: int = Field(..., ge=0, le=MOST_STEPS)


class PhoneWorkoutIn(BaseModel):
    id: str = Field(..., min_length=1, max_length=200)  # the health app's own id for it
    type: str = Field("other", max_length=60)
    start: Moment
    end: Moment
    distance_m: Optional[float] = Field(None, ge=0, le=500000, allow_inf_nan=False)


class SyncIn(BaseModel):
    source: Literal["health_connect", "apple_health"] = "health_connect"
    hours: List[HourIn] = Field(default_factory=list, max_length=24 * 10)
    workouts: List[PhoneWorkoutIn] = Field(default_factory=list, max_length=100)


def _utc(t: datetime) -> datetime:
    """Stored times are UTC without a zone (see reminders.local_day)."""
    return t.astimezone(timezone.utc).replace(tzinfo=None)


def _key(source: str, id: str) -> str:
    return hashlib.sha256(f"{source}:{id}".encode()).hexdigest()


def _same_session(a: Tuple[datetime, datetime], b: Tuple[datetime, datetime]) -> bool:
    """Two records that share at least half of the shorter one are one workout, saved by two apps."""
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return shared > timedelta(0) and shared * 2 >= min(a[1] - a[0], b[1] - b[0])


def kind_for(phone_type: str) -> str:
    return FROM_PHONE.get(phone_type, OTHER)


def _step_days(user: User, hours: List[HourIn], first: date, today: date) -> Dict[date, int]:
    totals: Dict[date, int] = defaultdict(int)
    for h in hours:
        day = local_day(user, _utc(h.start))
        if first <= day <= today:
            totals[day] += h.steps
    return {d: min(n, MOST_STEPS) for d, n in totals.items() if n > 0}


def _typed_bases(db: Session, user: User, day: date) -> set:
    """The kinds of workout they typed in themselves that day (not ones that came from the phone)."""
    synced = select(SyncedWorkout.workout_id).where(SyncedWorkout.user_id == user.id,
                                                    SyncedWorkout.workout_id.is_not(None))
    kinds = db.scalars(select(Workout.kind).where(Workout.user_id == user.id, Workout.day == day,
                                                  Workout.id.not_in(synced)))
    return {KINDS[k].base for k in kinds if k in KINDS}


def _distance(kind: str, metres: Optional[float]) -> dict:
    return {"distance_km": round(metres / 1000, 2)} if metres and metres >= 10 and KINDS[kind].detail == "cardio" else {}


def _late_distance(db: Session, user: User, workout_id: Optional[int], metres: Optional[float]):
    """A watch can send how far you went after the workout itself, or you allow distances later. What you typed stays."""
    row = db.get(Workout, workout_id) if workout_id and metres else None
    if row is None or row.user_id != user.id or row.kind not in KINDS:
        return
    detail = json.loads(row.detail_json or "{}")
    if "distance_km" not in detail and _distance(row.kind, metres):
        row.detail_json = json.dumps({**detail, **_distance(row.kind, metres)})
        db.commit()


@router.post("/health-sync")
def sync(body: SyncIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    first = today - timedelta(days=DAYS_BACK)
    changed: set = set()

    # ---- steps: the larger of typed and counted ----
    steps = _step_days(user, body.hours, first, today)
    for day, n in steps.items():
        tracking._upsert(db, Activity, {"user_id": user.id, "day": day}, {})
        hit = db.execute(update(Activity).where(Activity.user_id == user.id, Activity.day == day, Activity.steps < n)
                         .values(steps=n).execution_options(synchronize_session=False))
        if hit.rowcount:
            changed.add(day)
    db.commit()

    # ---- workouts: each one once ----
    added: List[Workout] = []
    saved = dict(db.execute(select(SyncedWorkout.source_hash, SyncedWorkout.workout_id).where(
        SyncedWorkout.user_id == user.id, SyncedWorkout.source_hash.in_([_key(body.source, w.id) for w in body.workouts]))).all())
    seen_keys = set(saved)
    # The phone sends the whole week each time, so a second app's copy is always next to the one we already have
    sessions = [(_utc(w.start), _utc(w.end)) for w in body.workouts if _key(body.source, w.id) in seen_keys]
    for w in sorted(body.workouts, key=lambda w: w.start):
        start, end = _utc(w.start), _utc(w.end)
        day = local_day(user, start)
        minutes = round((end - start).total_seconds() / 60)
        if not (first <= day <= today) or minutes < SHORTEST:
            continue
        key = _key(body.source, w.id)
        if key in seen_keys:
            _late_distance(db, user, saved.get(key), w.distance_m)
            continue
        seen_keys.add(key)
        copy = any(_same_session((start, end), s) for s in sessions)
        sessions.append((start, end))
        kind = kind_for(w.type)
        minutes = min(minutes, LONGEST)
        seen = SyncedWorkout(user_id=user.id, source_hash=key, day=day)
        total = db.scalar(select(Activity.workout_minutes).where(Activity.user_id == user.id, Activity.day == day)) or 0
        if not copy and KINDS[kind].base not in _typed_bases(db, user, day) and total + minutes <= 1440:
            tracking._upsert(db, Activity, {"user_id": user.id, "day": day}, {})
            detail = _distance(kind, w.distance_m)
            row = Workout(user_id=user.id, day=day, kind=kind, minutes=minutes, effort=None,
                          detail_json=json.dumps(detail), note=NOTE[body.source])
            db.add(row)
            db.flush()
            workouts._move_total(db, user, day, minutes)
            seen.workout_id = row.id
            added.append(row)
            changed.add(day)
        db.add(seen)
        try:
            db.commit()
        except IntegrityError:  # the same sync arrived twice at once: the other one added it
            db.rollback()
            if seen.workout_id:
                added.pop()

    for day in sorted(changed):
        scores.logged(db, user, day)
    return {"steps": {d.isoformat(): n for d, n in sorted(steps.items())},
            "updated_days": [d.isoformat() for d in sorted(changed)],
            "workouts": [workouts.workout_out(w) for w in added]}
