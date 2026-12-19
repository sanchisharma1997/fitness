"""PRIVATE training log: single workouts, favourites, level, rest days, records and training load.

Everything is under /api/me/ and only ever touches the signed-in person's rows. Groups never see any of it.

A day's total workout time stays in Activity, as it always has. Saving a workout adds its minutes there and
removing one takes them away, so goals, challenges, scores and badges work the same for old and new logs.

Training load = minutes x effort (1 to 10). It's only ever used to suggest an easier day, never to score.
"""
import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from . import scores, tracking, training
from .auth import current_user
from .db import get_db
from .models import Activity, RestDay, TrainingPause, TrainingSettings, User, Workout
from .reminders import user_today
from .workout_library import EXERCISES, KINDS, library_out

router = APIRouter(prefix="/api/me")

MAX_FAVOURITES = 20
USUAL_EFFORT = 5  # when they didn't say
HARD = 7
PLAN_AHEAD = 14  # days
ONE = timedelta(days=1)


# ---------- input shapes ----------

class ExerciseIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    sets: int = Field(..., ge=1, le=30)
    reps: int = Field(..., ge=1, le=500)
    kg: float = Field(0, ge=0, le=600, allow_inf_nan=False)  # 0 = body weight only


class IntervalsIn(BaseModel):
    repeats: int = Field(..., ge=1, le=100)
    work_s: int = Field(..., ge=5, le=3600)
    rest_s: int = Field(0, ge=0, le=3600)


class WorkoutIn(BaseModel):
    kind: str = Field(..., max_length=24)
    workout_minutes: int = Field(..., ge=1, le=600)
    effort: Optional[int] = Field(None, ge=1, le=10)
    exercises: List[ExerciseIn] = Field(default_factory=list, max_length=25)
    distance_km: Optional[float] = Field(None, gt=0, le=500, allow_inf_nan=False)
    intervals: Optional[IntervalsIn] = None
    count: Optional[int] = Field(None, ge=1, le=100000)
    note: str = Field("", max_length=300)


class NewWorkoutIn(WorkoutIn):
    day: date


class TrainSettingsIn(BaseModel):
    level: Optional[Literal["easy", "regular", "hardcore"]] = None
    favourites: Optional[List[str]] = Field(None, max_length=MAX_FAVOURITES)


class OnIn(BaseModel):
    on: bool


# ---------- helpers ----------

def _detail(body: WorkoutIn) -> str:
    """Keep only the details that fit this kind of workout."""
    kind = KINDS.get(body.kind)
    if not kind:
        raise HTTPException(400, "Pick a workout from the list.")
    out: dict = {}
    if kind.detail == "strength":
        rows = [{**e.model_dump(), "name": " ".join(e.name.split()), "kg": round(e.kg, 2)} for e in body.exercises]
        out["exercises"] = [r for r in rows if r["name"]]
    elif kind.detail == "cardio":
        if body.distance_km:
            out["distance_km"] = round(body.distance_km, 2)
        if body.intervals:
            out["intervals"] = body.intervals.model_dump()
    elif kind.detail == "count" and body.count:
        out["count"] = body.count
    return json.dumps({k: v for k, v in out.items() if v})


def workout_out(w: Workout) -> dict:
    k = KINDS.get(w.kind)
    return {"id": w.id, "day": w.day.isoformat(), "kind": w.kind, "name": k.name if k else "Workout",
            "icon": "mdi-" + (k.icon if k else "dumbbell"), "count_label": k.count if k else None,
            "minutes": w.minutes, "effort": w.effort, "note": w.note, **json.loads(w.detail_json or "{}")}


def on_day(db: Session, user: User, day: date) -> List[Workout]:
    return list(db.scalars(select(Workout).where(Workout.user_id == user.id, Workout.day == day).order_by(Workout.id)))


def logged_minutes(db: Session, user: User, day: date) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(Workout.minutes), 0)).where(
        Workout.user_id == user.id, Workout.day == day)))


def _my_workout(db: Session, user: User, workout_id: int) -> Workout:
    w = db.get(Workout, workout_id)
    if not w or w.user_id != user.id:
        raise HTTPException(404, "That workout isn't here.")
    return w


def _room_for(db: Session, user: User, day: date, extra: int) -> None:
    total = db.scalar(select(Activity.workout_minutes).where(Activity.user_id == user.id, Activity.day == day)) or 0
    if total + extra > 1440:
        raise HTTPException(400, "That's more than 24 hours of workouts in one day!")


def _move_total(db: Session, user: User, day: date, change: int) -> None:
    """Add to (or take from) the day's total in one step, so two quick taps can't lose minutes. The caller commits."""
    db.flush()
    last = db.scalar(select(Workout.kind).where(
        Workout.user_id == user.id, Workout.day == day).order_by(Workout.id.desc()).limit(1))
    total = Activity.workout_minutes + change
    values: dict = {"workout_minutes": case((total < 0, 0), else_=total)}
    if last in KINDS:
        values["workout_type"] = KINDS[last].base
    db.execute(update(Activity).where(Activity.user_id == user.id, Activity.day == day).values(**values)
               .execution_options(synchronize_session=False))


def day_out(db: Session, user: User, day: date) -> dict:
    rows = on_day(db, user, day)
    act = db.scalar(select(Activity).where(Activity.user_id == user.id, Activity.day == day))
    total = act.workout_minutes if act else 0
    other = max(0, total - sum(w.minutes for w in rows))
    return {"day": day.isoformat(), "workouts": [workout_out(w) for w in rows], "total_minutes": total,
            # minutes logged without a workout: the old way, or an older version of the app
            "other": {"minutes": other, "type": act.workout_type if not rows else None} if other else None,
            "rest": training.is_rest(db, user, day), "paused": training.is_paused(db, user, day)}


# ---------- records (hardcore) ----------

LONGEST = {"run": "Longest run", "walk": "Longest walk", "cycle": "Longest ride", "swim": "Longest swim",
           "outdoor": "Longest hike", "gym": "Longest row"}


def _num(n: float) -> str:
    return f"{n:g}"


def _clock(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def records(rows: List[Workout]) -> Dict[str, dict]:
    """Their best of each thing. No record for time, balls bowled or load: those would reward doing too much."""
    best: Dict[str, dict] = {}

    def offer(key, score, name, text, day):
        if key not in best or score > best[key]["score"]:
            best[key] = {"score": score, "name": name, "text": text, "day": day.isoformat()}

    for w in rows:
        kind, d = KINDS.get(w.kind), json.loads(w.detail_json or "{}")
        if not kind:
            continue
        for e in d.get("exercises", []):
            text = f"{_num(e['kg'])} kg × {e['reps']}" if e["kg"] else f"{e['reps']} reps"
            offer("lift:" + e["name"].lower(), (e["kg"], e["reps"]), e["name"], text, w.day)
        km = d.get("distance_km")
        if km and kind.base in LONGEST:
            offer("far:" + kind.base, km, LONGEST[kind.base], f"{_num(km)} km", w.day)
            pace = w.minutes * 60 / km  # seconds per km, over the whole run
            for goal in (5, 10):
                if kind.base == "run" and km >= goal and pace >= 150:  # quicker than 2:30 a km is a typing slip
                    offer(f"fast:{goal}", -pace, f"Fastest {goal} km", f"{_clock(pace * goal)} ({_clock(pace)} /km)", w.day)
    return best


def _all(db: Session, user: User) -> List[Workout]:
    return list(db.scalars(select(Workout).where(Workout.user_id == user.id).order_by(Workout.day, Workout.id)))


def _beaten(db: Session, user: User, w: Workout) -> list:
    """Records this workout just broke. The first time you do something isn't one."""
    if training.level(db, user, tracking._profile(db, user)) != training.HARDCORE or training.is_paused(db, user, w.day):
        return []
    rows = _all(db, user)
    before, now = records([r for r in rows if r.id != w.id]), records(rows)
    return [{"name": r["name"], "text": r["text"]} for k, r in now.items() if k in before and r["score"] > before[k]["score"]]


# ---------- training load and the nudge to ease off ----------

def _history(db: Session, user: User, today: date) -> dict:
    """The last 5 weeks: load for each 7 days (newest first), and which days were hard."""
    since = today - timedelta(days=34)
    load: Dict[date, int] = defaultdict(int)
    timed: Dict[date, int] = defaultdict(int)
    hard = set()
    for w in db.scalars(select(Workout).where(Workout.user_id == user.id, Workout.day >= since, Workout.day <= today)):
        load[w.day] += w.minutes * (w.effort or USUAL_EFFORT)
        timed[w.day] += w.minutes
        if (w.effort or 0) >= HARD and w.minutes >= 20:
            hard.add(w.day)
    for day, minutes in db.execute(select(Activity.day, Activity.workout_minutes).where(
            Activity.user_id == user.id, Activity.day >= since, Activity.day <= today)):
        load[day] += max(0, minutes - timed[day]) * USUAL_EFFORT
    weeks = [sum(load[today - timedelta(days=7 * n + i)] for i in range(7)) for n in range(5)]
    return {"hard": hard, "weeks": weeks, "usual": round(sum(weeks[1:]) / 4)}


def _nudge(h: dict, today: date) -> Optional[str]:
    last = today if today in h["hard"] else today - ONE
    run = 0
    while last - run * ONE in h["hard"]:
        run += 1
    if run >= 3:
        return f"That's {run} hard days in a row. Make the next one easy, or plan a rest day: that's when you get stronger."
    now, before = h["weeks"][0], h["weeks"][1:]
    if sum(w > 0 for w in before) >= 2 and now >= 400 and now > h["usual"] * 1.5:
        return "You've done a lot more this week than you usually do. Ease off for a few days so your body can catch up."
    return None


# ---------- reading ----------

@router.get("/train")
def train(user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    p = tracking._profile(db, user)
    s = db.get(TrainingSettings, user.id)
    hardcore = training.level(db, user, p) == training.HARDCORE
    paused = training.is_paused(db, user, today)
    recent: Dict[str, dict] = {}
    for w in db.scalars(select(Workout).where(Workout.user_id == user.id).order_by(Workout.id.desc()).limit(60)):
        if w.kind in KINDS:
            recent.setdefault(w.kind, {"kind": w.kind, "minutes": w.minutes, "effort": w.effort})
    h = _history(db, user, today)
    best = sorted(records(_all(db, user)).values(), key=lambda r: r["day"], reverse=True) if hardcore else []
    return {
        "today": today.isoformat(), "library": library_out(), "exercises": EXERCISES,
        "level": training.level(db, user, p), "can_hardcore": training.is_adult(p), "knows_age": bool(p and p.age),
        "favourites": [k for k in (s.favourites if s else "").split(",") if k in KINDS],
        "recent": list(recent.values())[:6],
        "usual": [k for k in (p.workout_types if p else "").split(",") if k in KINDS] or ["walk", "home", "gym", "yoga"],
        "usual_minutes": (p.workout_minutes if p else 0) or 30,
        "paused": paused, "plan_ahead": PLAN_AHEAD, "max_rest": training.MAX_REST_A_WEEK,
        "nudge": None if paused else _nudge(h, today),
        "records": [{k: r[k] for k in ("name", "text", "day")} for r in best],
        "load": {"weeks": h["weeks"][::-1], "usual": h["usual"]} if hardcore else None,
    }


@router.get("/train/week/{day}")
def train_week(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The Monday-to-Sunday week with this day in it."""
    monday = day - timedelta(days=day.weekday())
    days = [monday + timedelta(days=i) for i in range(7)]
    minutes = dict(db.execute(select(Activity.day, Activity.workout_minutes).where(
        Activity.user_id == user.id, Activity.day.between(days[0], days[6]))).tuples().all())
    rest = set(db.scalars(select(RestDay.day).where(RestDay.user_id == user.id, RestDay.day.between(days[0], days[6]))))
    return {"days": [{"day": d.isoformat(), "minutes": minutes.get(d, 0), "rest": d in rest} for d in days]}


@router.get("/train/day/{day}")
def train_day(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return day_out(db, user, day)


# ---------- logging ----------

@router.post("/workouts")
def add_workout(body: NewWorkoutIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracking._check_day(user, body.day)
    detail = _detail(body)
    _room_for(db, user, body.day, body.workout_minutes)
    tracking._upsert(db, Activity, {"user_id": user.id, "day": body.day}, {})
    w = Workout(user_id=user.id, day=body.day, kind=body.kind, minutes=body.workout_minutes, effort=body.effort,
                detail_json=detail, note=body.note.strip())
    db.add(w)
    _move_total(db, user, body.day, w.minutes)
    db.commit()
    out = {"workout": workout_out(w), "records": _beaten(db, user, w)}
    scores.logged(db, user, body.day)
    return out


@router.put("/workouts/{workout_id}")
def edit_workout(workout_id: int, body: WorkoutIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    w = _my_workout(db, user, workout_id)
    tracking._check_day(user, w.day)
    detail, change = _detail(body), body.workout_minutes - w.minutes
    if change > 0:
        _room_for(db, user, w.day, change)
    w.kind, w.minutes, w.effort = body.kind, body.workout_minutes, body.effort
    w.detail_json, w.note = detail, body.note.strip()
    _move_total(db, user, w.day, change)
    db.commit()
    out = {"workout": workout_out(w), "records": []}
    scores.logged(db, user, w.day)
    return out


@router.delete("/workouts/{workout_id}")
def delete_workout(workout_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    w = _my_workout(db, user, workout_id)
    tracking._check_day(user, w.day)
    day, minutes = w.day, w.minutes
    db.delete(w)
    _move_total(db, user, day, -minutes)
    db.commit()
    scores.logged(db, user, day)
    return {"ok": True}


# ---------- level, favourites, rest and time off ----------

@router.put("/train/settings")
def save_settings(body: TrainSettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    values = {}
    if body.level:
        if body.level == training.HARDCORE and not training.is_adult(tracking._profile(db, user)):
            raise HTTPException(400, "Hardcore is for adults. Add your age in My body & habits first.")
        values["level"] = body.level
    if body.favourites is not None:
        values["favourites"] = ",".join(k for k in dict.fromkeys(body.favourites) if k in KINDS)
    tracking._upsert(db, TrainingSettings, {"user_id": user.id}, values)
    s = db.get(TrainingSettings, user.id)
    return {"level": s.level, "favourites": [k for k in s.favourites.split(",") if k]}


@router.put("/train/rest/{day}")
def plan_rest(day: date, body: OnIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    if not today <= day <= today + timedelta(days=PLAN_AHEAD):
        raise HTTPException(400, f"Rest days are planned: pick today or one of the next {PLAN_AHEAD} days.")
    if body.on and not training.is_rest(db, user, day):
        monday = day - timedelta(days=day.weekday())
        taken = db.scalar(select(func.count()).select_from(RestDay).where(
            RestDay.user_id == user.id, RestDay.day.between(monday, monday + timedelta(days=6))))
        if taken >= training.MAX_REST_A_WEEK:
            raise HTTPException(400, f"That week has {taken} planned rest days already. Rest as much as you need, "
                                     f"but only {training.MAX_REST_A_WEEK} a week count as your movement goal.")
        tracking._upsert(db, RestDay, {"user_id": user.id, "day": day}, {})
    elif not body.on:
        tracking._clear(db, RestDay, user_id=user.id, day=day)
    if day == today:
        scores.logged(db, user, today)
    return {"rest": body.on}


@router.put("/train/pause")
def pause(body: OnIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    today = user_today(user)
    going = db.scalars(select(TrainingPause).where(
        TrainingPause.user_id == user.id, TrainingPause.ended_on.is_(None))).all()
    if body.on and not going:
        db.add(TrainingPause(user_id=user.id, started_on=today))
    elif not body.on:
        for p in going:
            p.ended_on = today
    db.commit()
    scores.logged(db, user, today)
    return {"paused": body.on}


# ---------- for the coach and badges ----------

def for_coach(db: Session, user: User, day: date) -> str:
    """One line about a day's workouts for the day review. Notes and exercise names stay here."""
    def feel(effort):
        return "" if effort is None else " (hard)" if effort >= HARD else " (easy)" if effort <= 3 else ""
    return ", ".join(f"{KINDS[w.kind].name} {w.minutes} min{feel(w.effort)}"
                     for w in on_day(db, user, day) if w.kind in KINDS)


def variety(db: Session, user: User) -> int:
    return db.scalar(select(func.count(func.distinct(Workout.kind))).where(Workout.user_id == user.id))


def real_rests(db: Session, user: User, today: date) -> int:
    """Planned rest days that have passed and really were restful."""
    busy = dict(db.execute(select(Activity.day, Activity.workout_minutes).where(
        Activity.user_id == user.id)).tuples().all())
    days = db.scalars(select(RestDay.day).where(RestDay.user_id == user.id, RestDay.day < today))
    return sum(busy.get(d, 0) <= 20 for d in days)
