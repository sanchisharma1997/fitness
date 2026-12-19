"""PRIVATE whole-health tracking: today's goals, sleep, vitamins, alcohol and body measurements.

Everything is under /api/me/ and only ever touches the signed-in person's rows.

What counts as a daily goal: water, protein, fibre, movement, sleep and vitamins.
What never does: alcohol (so nothing rewards drinking, or hiding it) and body
measurements (so nothing rewards losing weight fast). Those are just for the person.
"""
from datetime import date, timedelta
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import nutrition, scores, training
from .auth import current_user
from .db import get_db
from .models import (Activity, AlcoholLog, BodyMeasurement, FoodEntry, HabitSettings, HealthProfile, Intake, SleepLog,
                     Supplement, SupplementLog, User)
from .reminders import local_day, user_today

router = APIRouter(prefix="/api/me")

ADULT = training.ADULT
MAX_SUPPLEMENTS = 20
OPTIONAL_GOALS = ("protein", "fiber", "move", "sleep", "vitamins")  # water is always on

# kind: (label, unit, lowest, highest)
MEASURES = {
    "weight": ("Weight", "kg", 20, 300),
    "waist": ("Waist", "cm", 30, 250),
    "hips": ("Hips", "cm", 40, 250),
    "chest": ("Chest", "cm", 40, 250),
    "shoulders": ("Shoulders", "cm", 50, 250),
    "neck": ("Neck", "cm", 15, 80),
    "upper_arm": ("Upper arm", "cm", 10, 80),
    "forearm": ("Forearm", "cm", 10, 60),
    "thigh": ("Thigh", "cm", 20, 130),
    "calf": ("Calf", "cm", 15, 80),
    "body_fat": ("Body fat", "%", 2, 70),
}


# ---------- input shapes ----------

class HabitsIn(BaseModel):
    hidden: List[Literal["protein", "fiber", "move", "sleep", "vitamins"]] = Field(default_factory=list, max_length=5)
    sleep_goal_min: Optional[int] = Field(None, ge=360, le=660)
    protein_goal_g: Optional[int] = Field(None, ge=20, le=250)
    fiber_goal_g: Optional[int] = Field(None, ge=10, le=60)
    alcohol_on: bool = False


class SleepIn(BaseModel):
    minutes: int = Field(..., ge=0, le=960)  # 0 clears it


class AlcoholIn(BaseModel):
    drinks: Optional[float] = Field(None, ge=0, le=30, allow_inf_nan=False)  # None clears it, 0 means "none today"


class SupplementIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    detail: str = Field("", max_length=60)
    weekdays: List[int] = Field(default_factory=lambda: list(range(7)), min_length=1, max_length=7)


class TakenIn(BaseModel):
    taken: bool


class MeasuresIn(BaseModel):
    values: Dict[str, Optional[float]]  # None removes that day's value


# ---------- helpers ----------

def _check_day(user: User, day: date, back: int = 60) -> None:
    today = user_today(user)
    if day > today:
        raise HTTPException(400, "That day hasn't happened yet!")
    if day < today - timedelta(days=back):
        raise HTTPException(400, "That's too far back to change.")


def _upsert(db: Session, table, keys: dict, values: dict) -> None:
    """Save one row per day. Two quick taps can race to create it, so try again if we lose."""
    for last in (False, True):
        row = db.scalar(select(table).filter_by(**keys))
        if row is None:
            row = table(**keys)
            db.add(row)
        for k, v in values.items():
            setattr(row, k, v)
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            if last:
                raise


def _clear(db: Session, table, **keys) -> None:
    row = db.scalar(select(table).filter_by(**keys))
    if row:
        db.delete(row)
        db.commit()


def _profile(db: Session, user: User) -> Optional[HealthProfile]:
    return db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))


_is_adult = training.is_adult


def _due(s: Supplement, day: date) -> bool:
    return s.started_on <= day and (s.ended_on is None or day < s.ended_on) and str(day.weekday()) in s.weekdays


def _supplements(db: Session, user: User) -> list:
    return list(db.scalars(select(Supplement).where(Supplement.user_id == user.id).order_by(Supplement.id)))


def targets(user: User, p: Optional[HealthProfile], h: Optional[HabitSettings]) -> dict:
    guide = nutrition.daily_guide(p) or {}
    young = bool(p and p.age and p.age < ADULT)
    return {
        "water": user.daily_target,
        "protein": (h and h.protein_goal_g) or guide.get("protein_g"),  # None until we know their weight and age
        "fiber": (h and h.fiber_goal_g) or guide.get("fiber_g") or 30,
        "steps": p.step_goal if p else 8000,
        "workout": max(10, (p.workout_minutes if p else 0) or 30),
        "sleep": (h and h.sleep_goal_min) or (480 if young else 420),
    }


def day_goals(db: Session, user: User, day: date) -> dict:
    """The person's goals for one day: what they did, what they aimed for, and whether they got there."""
    p = _profile(db, user)
    h = db.get(HabitSettings, user.id)
    hidden = set((h.hidden if h else "").split(","))
    aim = targets(user, p, h)
    glasses = db.scalar(select(Intake.glasses).where(Intake.user_id == user.id, Intake.day == day)) or 0
    kcal, protein, fiber = db.execute(select(
        func.coalesce(func.sum(FoodEntry.calories), 0), func.coalesce(func.sum(FoodEntry.protein_g), 0),
        func.coalesce(func.sum(FoodEntry.fiber_g), 0)).where(FoodEntry.user_id == user.id, FoodEntry.day == day)).one()
    act = db.scalar(select(Activity).where(Activity.user_id == user.id, Activity.day == day))
    steps, workout = (act.steps, act.workout_minutes) if act else (0, 0)
    slept = db.scalar(select(SleepLog.minutes).where(SleepLog.user_id == user.id, SleepLog.day == day)) or 0
    due = [s for s in _supplements(db, user) if _due(s, day)]
    taken = set(db.scalars(select(SupplementLog.supplement_id).where(
        SupplementLog.supplement_id.in_([s.id for s in due]), SupplementLog.day == day))) if due else set()

    goals = [{"key": "water", "value": glasses, "target": aim["water"], "met": glasses >= aim["water"]}]
    if aim["protein"]:
        goals.append({"key": "protein", "value": round(protein), "target": aim["protein"], "met": protein >= aim["protein"]})
    goals.append({"key": "fiber", "value": round(fiber), "target": aim["fiber"], "met": fiber >= aim["fiber"]})
    rest, paused = training.is_rest(db, user, day), training.is_paused(db, user, day)
    if not paused:  # injured or unwell: movement isn't a goal until they're back (see training.py)
        goals.append({"key": "move", "value": steps, "target": aim["steps"],
                      "met": rest or steps >= aim["steps"] or workout >= aim["workout"]})
    goals.append({"key": "sleep", "value": slept, "target": aim["sleep"], "met": slept >= aim["sleep"]})
    if due:
        goals.append({"key": "vitamins", "value": len(taken), "target": len(due), "met": len(taken) == len(due)})
    goals = [g for g in goals if g["key"] not in hidden]
    return {
        "goals": goals, "met": sum(g["met"] for g in goals), "total": len(goals),
        "food": {"calories": round(kcal), "protein_g": round(protein), "fiber_g": round(fiber)},
        "activity": {"steps": steps, "workout_minutes": workout, "workout_type": act.workout_type if act else None,
                     "workout_target": aim["workout"], "rest": rest, "paused": paused},
        "sleep_minutes": slept,
        "supplements": [{"id": s.id, "name": s.name, "detail": s.detail, "taken": s.id in taken} for s in due],
    }


# ---------- today ----------

@router.get("/track/{day}")
def track_day(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    h = db.get(HabitSettings, user.id)
    out = {"day": day.isoformat(), **day_goals(db, user, day), "targets": targets(user, p, h), "alcohol": None,
           "has_supplements": any(s.ended_on is None for s in _supplements(db, user))}
    if h and h.alcohol_on and _is_adult(p):
        rows = {a.day: a.drinks for a in db.scalars(select(AlcoholLog).where(
            AlcoholLog.user_id == user.id, AlcoholLog.day > day - timedelta(days=7), AlcoholLog.day <= day))}
        out["alcohol"] = {"drinks": rows.get(day), "last_7_days": sum(rows.values())}
    last = db.scalar(select(func.max(BodyMeasurement.day)).where(BodyMeasurement.user_id == user.id))
    out["last_measured"] = last.isoformat() if last else None
    return out


@router.get("/habits")
def get_habits(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    h = db.get(HabitSettings, user.id)
    return {
        "hidden": [k for k in (h.hidden if h else "").split(",") if k],
        "sleep_goal_min": h.sleep_goal_min if h else None, "protein_goal_g": h.protein_goal_g if h else None,
        "fiber_goal_g": h.fiber_goal_g if h else None, "alcohol_on": bool(h and h.alcohol_on and _is_adult(p)),
        "can_track_alcohol": _is_adult(p), "knows_age": bool(p and p.age),
        "suggested": targets(user, p, None),
    }


@router.put("/habits")
def save_habits(body: HabitsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.alcohol_on and not _is_adult(_profile(db, user)):
        raise HTTPException(400, "Tracking alcohol is for adults. Add your age in My body & habits first.")
    data = body.model_dump()
    data["hidden"] = ",".join(k for k in OPTIONAL_GOALS if k in body.hidden)
    _upsert(db, HabitSettings, {"user_id": user.id}, data)
    scores.logged(db, user, user_today(user))
    return get_habits(user, db)


# ---------- sleep and alcohol ----------

@router.put("/sleep/{day}")
def save_sleep(day: date, body: SleepIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_day(user, day)
    if body.minutes:
        _upsert(db, SleepLog, {"user_id": user.id, "day": day}, {"minutes": body.minutes})
    else:
        _clear(db, SleepLog, user_id=user.id, day=day)
    scores.logged(db, user, day)
    return {"minutes": body.minutes}


@router.put("/alcohol/{day}")
def save_alcohol(day: date, body: AlcoholIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_day(user, day)
    h = db.get(HabitSettings, user.id)
    if not (h and h.alcohol_on and _is_adult(_profile(db, user))):
        raise HTTPException(400, "Switch on alcohol tracking first.")
    if body.drinks is None:
        _clear(db, AlcoholLog, user_id=user.id, day=day)
    else:
        _upsert(db, AlcoholLog, {"user_id": user.id, "day": day}, {"drinks": body.drinks})
    return {"drinks": body.drinks}


# ---------- vitamins and tablets ----------

def _supplement_out(s: Supplement) -> dict:
    return {"id": s.id, "name": s.name, "detail": s.detail, "weekdays": [int(c) for c in s.weekdays]}


def _clean(body: SupplementIn) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Please add a name")
    if any(d not in range(7) for d in body.weekdays):
        raise HTTPException(422, "Pick at least one day")
    return {"name": name, "detail": body.detail.strip(), "weekdays": "".join(str(d) for d in sorted(set(body.weekdays)))}


def _my_supplement(db: Session, user: User, sid: int) -> Supplement:
    s = db.get(Supplement, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "That one isn't on your list.")
    return s


@router.get("/supplements")
def list_supplements(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_supplement_out(s) for s in _supplements(db, user) if s.ended_on is None]


@router.post("/supplements")
def add_supplement(body: SupplementIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if sum(s.ended_on is None for s in _supplements(db, user)) >= MAX_SUPPLEMENTS:
        raise HTTPException(400, "That's a long list! Remove one to add another.")
    s = Supplement(user_id=user.id, started_on=user_today(user), **_clean(body))
    db.add(s)
    db.commit()
    scores.logged(db, user, user_today(user))
    return _supplement_out(s)


@router.put("/supplements/{sid}")
def edit_supplement(sid: int, body: SupplementIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _my_supplement(db, user, sid)
    for k, v in _clean(body).items():
        setattr(s, k, v)
    db.commit()
    scores.logged(db, user, user_today(user))
    return _supplement_out(s)


@router.delete("/supplements/{sid}")
def stop_supplement(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _my_supplement(db, user, sid)
    s.ended_on = user_today(user)  # days before today keep it
    db.commit()
    scores.logged(db, user, user_today(user))
    return {"ok": True}


@router.put("/supplements/{sid}/day/{day}")
def take_supplement(sid: int, day: date, body: TakenIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = _my_supplement(db, user, sid)
    _check_day(user, day)
    if not _due(s, day):
        raise HTTPException(400, "That one isn't due on this day.")
    if body.taken:
        _upsert(db, SupplementLog, {"supplement_id": s.id, "day": day}, {})
    else:
        _clear(db, SupplementLog, supplement_id=s.id, day=day)
    scores.logged(db, user, day)
    return {"taken": body.taken}


# ---------- body measurements ----------

def keep_profile_weight(db: Session, user: User) -> None:
    """Start the weight history from the weight already in the profile, so nothing is lost
    and an old note added later can't look like the newest weight."""
    p = _profile(db, user)
    if not p or not p.weight_kg or db.scalar(select(BodyMeasurement.id).where(
            BodyMeasurement.user_id == user.id, BodyMeasurement.kind == "weight").limit(1)):
        return
    day = min(local_day(user, p.updated_at), user_today(user))
    _upsert(db, BodyMeasurement, {"user_id": user.id, "kind": "weight", "day": day}, {"value": p.weight_kg})


def _sync_profile_weight(db: Session, user: User) -> None:
    """BMI and the daily guide use the newest weight, wherever it was typed in."""
    p = _profile(db, user)
    newest = db.scalar(select(BodyMeasurement.value).where(
        BodyMeasurement.user_id == user.id, BodyMeasurement.kind == "weight").order_by(BodyMeasurement.day.desc()).limit(1))
    if p and newest and p.weight_kg != newest:
        p.weight_kg = newest
        db.commit()


def save_measure(db: Session, user: User, kind: str, day: date, value: float) -> None:
    if kind == "weight":
        keep_profile_weight(db, user)
    _upsert(db, BodyMeasurement, {"user_id": user.id, "kind": kind, "day": day}, {"value": value})
    if kind == "weight":
        _sync_profile_weight(db, user)


@router.get("/measurements")
def list_measurements(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(BodyMeasurement).where(BodyMeasurement.user_id == user.id).order_by(BodyMeasurement.day))
    history: dict = {k: [] for k in MEASURES}
    for r in rows:
        if r.kind in history:
            history[r.kind].append({"day": r.day.isoformat(), "value": r.value})
    return {"today": user_today(user).isoformat(),
            "kinds": [{"key": k, "label": v[0], "unit": v[1], "min": v[2], "max": v[3], "history": history[k]}
                      for k, v in MEASURES.items()]}


@router.put("/measurements/{day}")
def save_measurements(day: date, body: MeasuresIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_day(user, day, back=3650)  # people may want to add old notes
    for kind, value in body.values.items():  # check them all before saving any
        if kind not in MEASURES:
            raise HTTPException(422, "Some details look off — please check and try again")
        label, unit, low, high = MEASURES[kind]
        if value is not None and not low <= value <= high:
            raise HTTPException(422, f"{label} should be between {low} and {high} {unit}")
    if body.values.get("weight") is not None:
        keep_profile_weight(db, user)
    for kind, value in body.values.items():
        if value is None:
            _clear(db, BodyMeasurement, user_id=user.id, kind=kind, day=day)
        else:
            _upsert(db, BodyMeasurement, {"user_id": user.id, "kind": kind, "day": day}, {"value": round(value, 1)})
    if "weight" in body.values:
        _sync_profile_weight(db, user)
    return {"ok": True}
