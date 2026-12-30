"""PRIVATE health area: body details, food diary, steps and workouts.

Every route here starts with /api/me/ and only ever reads or changes the rows
of the person who is signed in (user.id). Nothing here is shown in groups or
on the admin page.
"""
import base64
import binascii
import json
from datetime import date, datetime, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import ai, nutrition, scores
from .auth import current_user
from .db import get_db
from .models import Activity, FoodEntry, HealthProfile, SleepLog, User
from .reminders import user_today
from .tracking import keep_profile_weight, save_measure
from .workouts import logged_minutes

router = APIRouter(prefix="/api/me")

FOOD_PREFS = ("veg", "vegan", "egg", "nonveg", "jain")
WORKOUTS = ("walk", "run", "yoga", "gym", "home", "outdoor", "cycle", "swim", "sport", "dance")
MEALS = ("breakfast", "lunch", "dinner", "snack")


class HealthProfileIn(BaseModel):
    height_cm: Optional[float] = Field(None, ge=90, le=250)
    weight_kg: Optional[float] = Field(None, ge=20, le=300)
    age: Optional[int] = Field(None, ge=10, le=110)
    sex: Optional[Literal["female", "male"]] = None
    food_pref: Optional[Literal["veg", "vegan", "egg", "nonveg", "jain"]] = None
    food_notes: Optional[str] = Field(None, max_length=300)
    workout_types: List[str] = Field(default_factory=list, max_length=10)
    workout_minutes: int = Field(30, ge=0, le=600)
    workout_days: int = Field(3, ge=0, le=7)
    step_goal: int = Field(8000, ge=1000, le=50000)


class CountIn(BaseModel):
    text: str = Field(..., min_length=2, max_length=500)


class PhotoIn(BaseModel):
    image: str = Field(..., min_length=100, max_length=3_000_000)  # base64, phone resizes it first
    media_type: str = "image/jpeg"
    note: Optional[str] = Field(None, max_length=200)


class FoodItemIn(BaseModel):
    name: str = Field(..., max_length=60)
    amount: str = Field("", max_length=60)
    calories: float = Field(..., ge=0, le=5000)
    protein_g: float = Field(0, ge=0, le=500)
    carbs_g: float = Field(0, ge=0, le=1000)
    fat_g: float = Field(0, ge=0, le=500)
    fiber_g: float = Field(0, ge=0, le=200)


class FoodIn(BaseModel):
    day: date
    meal: Literal["breakfast", "lunch", "dinner", "snack"] = "snack"
    text: str = Field(..., min_length=1, max_length=500)
    items: List[FoodItemIn] = Field(..., min_length=1, max_length=30)
    counted_by: Literal["list", "claude", "photo", "barcode"] = "list"


class ActivityIn(BaseModel):
    steps: int = Field(0, ge=0, le=150000)
    workout_minutes: Optional[int] = Field(None, ge=0, le=1440)  # None = leave the day's workouts alone
    workout_type: Optional[str] = Field(None, max_length=24)


def _profile(db: Session, user: User) -> Optional[HealthProfile]:
    return db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))


def profile_out(p: Optional[HealthProfile]) -> Optional[dict]:
    if not p:
        return None
    return {
        "height_cm": p.height_cm, "weight_kg": p.weight_kg, "age": p.age, "sex": p.sex,
        "food_pref": p.food_pref, "food_notes": p.food_notes,
        "workout_types": [w for w in (p.workout_types or "").split(",") if w],
        "workout_minutes": p.workout_minutes, "workout_days": p.workout_days, "step_goal": p.step_goal,
        "bmi": nutrition.bmi(p.height_cm, p.weight_kg),
        "guide": nutrition.daily_guide(p),
    }


def _check_day(user: User, day: date) -> None:
    today = user_today(user)
    if day > today:
        raise HTTPException(400, "That day hasn't happened yet!")
    if day < today - timedelta(days=60):
        raise HTTPException(400, "That's too far back to change.")


def food_out(f: FoodEntry) -> dict:
    return {
        "id": f.id, "day": f.day.isoformat(), "meal": f.meal, "text": f.text,
        "items": json.loads(f.items_json or "[]"), "counted_by": f.counted_by,
        "calories": f.calories, "protein_g": f.protein_g, "carbs_g": f.carbs_g,
        "fat_g": f.fat_g, "fiber_g": f.fiber_g,
    }


def activity_out(a: Optional[Activity]) -> dict:
    return {
        "steps": a.steps if a else 0,
        "workout_minutes": a.workout_minutes if a else 0,
        "workout_type": a.workout_type if a else None,
    }


@router.get("/health")
def get_health_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {
        "profile": profile_out(_profile(db, user)),
        "claude_counter": nutrition.claude_ready(),
        "today": user_today(user).isoformat(),
    }


@router.put("/health")
def save_health_profile(body: HealthProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _profile(db, user) or HealthProfile(user_id=user.id)
    new_weight = body.weight_kg if body.weight_kg != p.weight_kg else None
    if new_weight:
        keep_profile_weight(db, user)  # the old one joins the history before it's replaced
    data = body.model_dump()
    data["workout_types"] = ",".join(w for w in data["workout_types"] if w in WORKOUTS)
    data["food_notes"] = (data["food_notes"] or "").strip() or None
    for key, value in data.items():
        setattr(p, key, value)
    db.add(p)
    db.commit()
    if new_weight:  # keep the weight history in step with the profile
        save_measure(db, user, "weight", user_today(user), new_weight)
    scores.logged(db, user, user_today(user))  # their goals may have changed
    db.refresh(p)
    return profile_out(p)


@router.get("/health/day/{day}")
def health_day(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    foods = db.scalars(
        select(FoodEntry).where(FoodEntry.user_id == user.id, FoodEntry.day == day).order_by(FoodEntry.id)
    ).all()
    act = db.scalar(select(Activity).where(Activity.user_id == user.id, Activity.day == day))
    keys = ("calories", "protein_g", "carbs_g", "fat_g", "fiber_g")
    totals = {k: round(sum(getattr(f, k) for f in foods), 1) for k in keys}
    return {"day": day.isoformat(), "foods": [food_out(f) for f in foods], "totals": totals,
            "activity": activity_out(act)}


@router.get("/health/week")
def health_week(end: Optional[date] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    end = end or user_today(user)
    start = end - timedelta(days=6)
    foods = db.scalars(select(FoodEntry).where(
        FoodEntry.user_id == user.id, FoodEntry.day >= start, FoodEntry.day <= end)).all()
    acts = {a.day: a for a in db.scalars(select(Activity).where(
        Activity.user_id == user.id, Activity.day >= start, Activity.day <= end))}
    sleep = {s.day: s.minutes for s in db.scalars(select(SleepLog).where(
        SleepLog.user_id == user.id, SleepLog.day >= start, SleepLog.day <= end))}
    days = []
    for i in range(7):
        d = start + timedelta(days=i)
        eaten = [f for f in foods if f.day == d]
        a = acts.get(d)
        days.append({
            "day": d.isoformat(),
            "calories": round(sum(f.calories for f in eaten)),
            "protein_g": round(sum(f.protein_g for f in eaten), 1),
            "fiber_g": round(sum(f.fiber_g for f in eaten), 1),
            "sleep_minutes": sleep.get(d, 0),
            "steps": a.steps if a else 0,
            "workout_minutes": a.workout_minutes if a else 0,
        })
    return {"days": days}


@router.post("/food/count")
def count_food(body: CountIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Count only: nothing is saved until they press "Add to my day"."""
    p = _profile(db, user)
    ai.spend(db, user.id, "food_text", user_today(user))
    result = nutrition.count(body.text.strip(), p.food_pref if p else None)
    if not result["items"]:
        raise HTTPException(400, "Hmm, I couldn't spot any food in that. Try something like \"2 rotis and a bowl of dal\".")
    return result


@router.post("/food/photo")
def count_food_photo(body: PhotoIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Look at a photo of a meal. The photo itself is never saved."""
    if not nutrition.claude_ready():
        raise HTTPException(503, "Photo counting needs Claude switched on. Type what you ate instead.")
    if body.media_type not in nutrition.PHOTO_TYPES:
        raise HTTPException(400, "Please use a JPG, PNG or WebP photo.")
    try:
        raw = base64.b64decode(body.image, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "That photo didn't come through. Try again.")
    if len(raw) > 2_000_000:
        raise HTTPException(400, "That photo is too big. Try again.")
    if body.note:
        ai.guard_text(body.note)
    p = _profile(db, user)
    ai.spend(db, user.id, "food_photo", user_today(user))
    result = nutrition.count_photo(body.image, body.media_type, body.note, p.food_pref if p else None)
    if result is None:
        raise HTTPException(502, "I couldn't look at that photo just now. Try again, or type what you ate.")
    if not result["is_food"]:
        raise HTTPException(400, result["caption"] or "I couldn't spot any food in that photo. Try another one!")
    return result


@router.post("/food")
def add_food(body: FoodIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_day(user, body.day)
    items = [i.model_dump() for i in body.items]
    entry = FoodEntry(
        user_id=user.id, day=body.day, meal=body.meal, text=body.text.strip(),
        items_json=json.dumps(items), counted_by=body.counted_by,
        **{k: round(sum(i[k] for i in items), 1) for k in ("calories", "protein_g", "carbs_g", "fat_g", "fiber_g")},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    scores.logged(db, user, entry.day)
    return food_out(entry)


def _my_food(db: Session, user: User, entry_id: int) -> FoodEntry:
    entry = db.get(FoodEntry, entry_id)
    if not entry or entry.user_id != user.id:  # someone else's food = "not found"
        raise HTTPException(404, "That food entry isn't here.")
    return entry


@router.delete("/food/{entry_id}")
def delete_food(entry_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    entry = _my_food(db, user, entry_id)
    _check_day(user, entry.day)
    day = entry.day
    db.delete(entry)
    db.commit()
    scores.logged(db, user, day)
    return {"ok": True}


@router.put("/activity/{day}")
def save_activity(day: date, body: ActivityIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _check_day(user, day)
    a = db.scalar(select(Activity).where(Activity.user_id == user.id, Activity.day == day))
    if not a:
        a = Activity(user_id=user.id, day=day)
        db.add(a)
    a.steps = body.steps
    if body.workout_minutes is not None:
        # never below the workouts they logged one by one (workouts.py)
        a.workout_minutes = max(body.workout_minutes, logged_minutes(db, user, day))
        a.workout_type = body.workout_type if body.workout_type in WORKOUTS else None
    db.commit()
    scores.logged(db, user, day)
    return activity_out(a)
