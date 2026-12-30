"""PRIVATE personal goals: pick a program, tick the daily checklist, see your progress.

Everything is under /api/me/ and only ever touches the signed-in person's rows.
"""
import json
import logging
from datetime import date, timedelta
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import programs as P
from .auth import current_user
from .coach import FOOD_WORDS
from .db import get_db
from .models import Activity, ChallengeEvent, ChatMessage, Goal, GoalDay, HealthProfile, Intake, Membership, User
from . import ai
from .nutrition import claude_ready
from .reminders import user_today
from .tracking import save_measure

log = logging.getLogger("goals")
router = APIRouter(prefix="/api/me/goals")


# ---------- input shapes ----------

class CustomTask(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    hint: str = Field("", max_length=160)


class GoalSettings(BaseModel):
    lmp: Optional[date] = None  # pregnancy: first day of last period
    due_date: Optional[date] = None  # pregnancy: or the due date the doctor gave
    last_period: Optional[date] = None  # trying to conceive: last period start
    cycle_days: Optional[int] = Field(None, ge=21, le=40)
    title: Optional[str] = Field(None, max_length=80)  # custom
    tasks: Optional[List[CustomTask]] = Field(None, max_length=12)  # custom


class NewGoal(BaseModel):
    program: str
    settings: GoalSettings = GoalSettings()


class CheckIn(BaseModel):
    done: bool = False
    note: str = Field("", max_length=200)


class DayIn(BaseModel):
    checks: Dict[str, CheckIn] = Field(default_factory=dict)
    note: Optional[str] = Field(None, max_length=1000)
    weight_kg: Optional[float] = Field(None, ge=25, le=250)


class GoalPatch(BaseModel):
    status: Optional[Literal["active", "done", "stopped"]] = None
    settings: Optional[GoalSettings] = None


class SuggestIn(BaseModel):
    goal: str = Field(..., min_length=3, max_length=300)


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


# ---------- helpers ----------

def _mine(db: Session, user: User, goal_id: int) -> Goal:
    g = db.get(Goal, goal_id)
    if not g or g.user_id != user.id:
        raise HTTPException(404, "That goal isn't here.")
    return g


def _settings(g: Goal) -> dict:
    return json.loads(g.settings_json or "{}")


def linked_group_id(g: Goal) -> Optional[int]:
    """The group whose challenge this goal belongs to, even if they have left it since."""
    return _settings(g).get("group_id")


def _status(g: Goal, today: date) -> dict:
    s = _settings(g)
    if g.program == "pregnancy" and s.get("lmp"):
        return P.pregnancy_status(date.fromisoformat(s["lmp"]), today)
    if g.program == "ttc_female" and s.get("last_period"):
        return P.cycle_status(date.fromisoformat(s["last_period"]), s.get("cycle_days") or 28, today)
    return {}


def _tasks(g: Goal, status: dict) -> list:
    return P.tasks_for(g.program, _settings(g).get("tasks"), status.get("week") if g.program == "pregnancy" else None)


def _auto_data(db: Session, user: User, start: date, end: date) -> dict:
    water = {i.day: i.glasses for i in db.scalars(select(Intake).where(
        Intake.user_id == user.id, Intake.day >= start, Intake.day <= end))}
    acts = {a.day: a for a in db.scalars(select(Activity).where(
        Activity.user_id == user.id, Activity.day >= start, Activity.day <= end))}
    prof = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))
    return {"water": water, "acts": acts, "step_goal": prof.step_goal if prof else 8000, "target": user.daily_target}


def _auto(task: dict, d: date, data: dict) -> Optional[bool]:
    kind = task.get("auto")
    if not kind:
        return None
    glasses = data["water"].get(d, 0)
    act = data["acts"].get(d)
    if kind == "water":
        return glasses >= data["target"]
    if kind == "water15":
        return glasses >= 15
    if kind == "steps":
        return bool(act and act.steps >= data["step_goal"])
    if kind == "move45":
        return bool(act and act.workout_minutes >= 45)
    return None


def _score(tasks: list, checks: dict, d: date, data: dict) -> int:
    return sum(1 for t in tasks if checks.get(t["key"], {}).get("done") or _auto(t, d, data))


def _days(db: Session, g: Goal, start: date, end: date) -> Dict[date, GoalDay]:
    return {r.day: r for r in db.scalars(select(GoalDay).where(
        GoalDay.goal_id == g.id, GoalDay.day >= start, GoalDay.day <= end))}


def progress(db: Session, user: User, g: Goal, today: Optional[date] = None) -> dict:
    """Numbers a challenge board shows: no task names, no notes."""
    today = today or user_today(user)
    tasks = _tasks(g, _status(g, today))
    start = max(g.run_start, today - timedelta(days=89))
    rows = _days(db, g, start, today)
    data = _auto_data(db, user, start, today)
    total = len(tasks)
    scores = {}
    d = start
    while d <= today:
        r = rows.get(d)
        scores[d] = _score(tasks, json.loads(r.checks_json) if r else {}, d, data)
        d += timedelta(days=1)
    full = sum(1 for v in scores.values() if total and v == total)
    streak, d = 0, today if scores.get(today) == total else today - timedelta(days=1)
    while total and d >= start and scores.get(d) == total:
        streak += 1
        d -= timedelta(days=1)
    return {"day_number": (today - g.run_start).days + 1, "today_done": scores.get(today, 0),
            "today_total": total, "full_days": full, "streak": streak}


def _post_event(db: Session, group_id: int, text: str) -> None:
    db.add(ChatMessage(group_id=group_id, user_id=None, kind="cheer", text=text[:1000]))
    db.commit()


def _linked_group(db: Session, user: User, g: Goal) -> Optional[int]:
    gid = _settings(g).get("group_id")
    if gid and db.scalar(select(Membership).where(Membership.group_id == gid, Membership.user_id == user.id)):
        return gid
    return None


def _maybe_cheer(db: Session, user: User, g: Goal, day: date) -> None:
    """Tell the challenge group when someone completes a whole day (once per day)."""
    gid = _linked_group(db, user, g)
    if not gid or day != user_today(user):
        return
    p = progress(db, user, g)
    if not p["today_total"] or p["today_done"] < p["today_total"]:
        return
    if db.scalar(select(ChallengeEvent).where(ChallengeEvent.goal_id == g.id, ChallengeEvent.day == day)):
        return
    db.add(ChallengeEvent(goal_id=g.id, day=day))
    first = (user.name.split() or ["Someone"])[0]
    length = P.PROGRAMS[g.program].get("length")
    if length:
        text = f"🔥 {first} finished Day {p['day_number']} of {length} in {g.title}!"
    else:
        text = f"⭐ {first} ticked off everything for {g.title} today!"
    if p["streak"] in (3, 7, 14, 21, 30, 50, 75, 100):
        text += f" That's a {p['streak']}-day streak 🎉"
    _post_event(db, gid, text)


def _summary(db: Session, user: User, g: Goal) -> dict:
    today = user_today(user)
    status = _status(g, today)
    tasks = _tasks(g, status)
    rows = _days(db, g, today, today)
    data = _auto_data(db, user, today, today)
    checks = json.loads(rows[today].checks_json) if today in rows else {}
    prog = P.PROGRAMS[g.program]
    return {
        "id": g.id, "program": g.program, "title": g.title, "emoji": prog["emoji"], "status": g.status,
        "day_number": (today - g.run_start).days + 1, "length": prog.get("length"),
        "today_done": _score(tasks, checks, today, data), "today_total": len(tasks), "info": status,
        "group_id": _settings(g).get("group_id"),
    }


# ---------- Claude ----------


class Checklist(BaseModel):
    on_topic: bool
    title: str
    tasks: List[CustomTask]


class Answer(BaseModel):
    on_topic: bool
    answer: str


def _claude(system: str, content: str, schema):
    if not ai.ready():
        raise HTTPException(503, "The coach needs Claude switched on.")
    out = ai.ask(system, content, schema, effort="low", max_tokens=3000)
    if out is None:
        raise HTTPException(502, "The coach couldn't answer just now. Try again in a minute.")
    if not out.on_topic:
        raise HTTPException(400, ai.OFF_TOPIC)
    return out


CHECKLIST_SYSTEM = (
    "You turn a person's personal goal into a simple DAILY checklist for a squad fitness app. "
    "Give a short friendly title (max 6 words) and 4 to 7 tasks they can tick off each day: concrete, "
    "doable, safe, plain words (e.g. 'Walk 20 minutes after dinner'). Each hint is one short helpful line. "
    "Never suggest crash diets, extreme fasting or anything unsafe; for medical goals keep it to healthy "
    "habits and include seeing a doctor where sensible. on_topic is false if the text is not a personal "
    "health, fitness, food, sleep or habit goal (then leave tasks empty)."
)

ASK_SYSTEM = (
    "You are a warm, careful health coach in a squad fitness app, answering a private question about the person's "
    "personal goal. Give general, well-established guidance (WHO, NHS, ICMR, ACOG style) in plain friendly "
    "words, under 150 words, short bullets welcome, Indian food examples where useful. You are not a doctor: "
    "don't diagnose or change prescribed medicines, and suggest checking with their doctor for anything "
    "personal. If they describe warning signs (bleeding, severe pain, fever, reduced baby movements, bad "
    "headache or vision changes, chest pain, fainting), tell them to contact their doctor or hospital now. "
    "on_topic is false if the question is not about health, food, water, fitness, sleep, pregnancy, "
    "fertility or their goal (then answer with one short friendly line only)."
)


# ---------- routes ----------

@router.get("")
def list_goals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    prof = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.id.desc())).all()
    progs = [{"key": k, "title": v["title"], "emoji": v["emoji"], "for": v["for"], "blurb": v["blurb"],
              "length": v.get("length")} for k, v in P.PROGRAMS.items()]
    return {
        "programs": progs, "sex": prof.sex if prof else None, "coach_on": claude_ready(),
        "active": [_summary(db, user, g) for g in goals if g.status == "active"],
        "past": [{"id": g.id, "title": g.title, "emoji": P.PROGRAMS[g.program]["emoji"], "status": g.status,
                  "started_on": g.started_on.isoformat()} for g in goals if g.status != "active"][:10],
    }


@router.post("")
def start_goal(body: NewGoal, user: User = Depends(current_user), db: Session = Depends(get_db)):
    prog = P.PROGRAMS.get(body.program)
    if not prog:
        raise HTTPException(400, "Pick one of the goals on the list.")
    prof = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))
    sex = prof.sex if prof else None
    if prog["for"] != "any" and sex and sex != prog["for"]:
        raise HTTPException(400, "This goal is for a different profile. You can change it in My body & habits.")
    if body.program != "custom" and db.scalar(select(Goal).where(
            Goal.user_id == user.id, Goal.program == body.program, Goal.status == "active")):
        raise HTTPException(400, "You already have this goal going!")
    today = user_today(user)
    s = body.settings
    settings: dict = {}
    if body.program == "pregnancy":
        lmp = s.lmp or (s.due_date - timedelta(days=280) if s.due_date else None)
        if not lmp or not (today - timedelta(days=300) <= lmp <= today):
            raise HTTPException(400, "Add the first day of your last period, or your due date.")
        settings["lmp"] = lmp.isoformat()
    if body.program == "ttc_female" and s.last_period:
        if s.last_period > today:
            raise HTTPException(400, "Your last period date can't be in the future.")
        settings.update(last_period=s.last_period.isoformat(), cycle_days=s.cycle_days or 28)
    if body.program == "custom":
        if not s.tasks:
            raise HTTPException(400, "Add at least one daily task.")
        for t in s.tasks:
            ai.guard_text(t.label)
        settings["tasks"] = [{"key": f"t{i + 1}", "label": t.label.strip(), "hint": t.hint.strip()}
                             for i, t in enumerate(s.tasks)]
    title = (s.title or "").strip() if body.program == "custom" else prog["title"]
    g = Goal(user_id=user.id, program=body.program, title=title or prog["title"], started_on=today,
             run_start=today, settings_json=json.dumps(settings))
    db.add(g)
    db.commit()
    return _summary(db, user, g)


@router.post("/suggest")
def suggest_checklist(body: SuggestIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    text = ai.guard_text(body.goal.strip())
    ai.spend(db, user.id, "goal_checklist", user_today(user))
    out = _claude(CHECKLIST_SYSTEM, ai.wrap(text), Checklist)
    tasks = [{"label": t.label[:120], "hint": t.hint[:160]} for t in out.tasks[:7]]
    return {"title": out.title[:80], "tasks": tasks}


@router.get("/{goal_id}")
def goal_detail(goal_id: int, day: Optional[date] = None,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    today = user_today(user)
    day = min(day or today, today)
    status = _status(g, today)
    tasks = _tasks(g, status)
    hist_start = max(g.started_on, today - timedelta(days=89))
    rows = _days(db, g, hist_start, today)
    data = _auto_data(db, user, hist_start, today)
    row = rows.get(day) or db.scalar(select(GoalDay).where(GoalDay.goal_id == g.id, GoalDay.day == day))
    checks = json.loads(row.checks_json) if row else {}
    history = []
    d = hist_start
    while d <= today:
        r = rows.get(d)
        history.append({"day": d.isoformat(), "done": _score(tasks, json.loads(r.checks_json) if r else {}, d, data),
                        "total": len(tasks)})
        d += timedelta(days=1)
    missed = []
    if g.program == "75hard":
        missed = [h["day"] for h in history if g.run_start.isoformat() <= h["day"] < today.isoformat()
                  and h["done"] < h["total"]]
    weights = []
    if P.PROGRAMS[g.program].get("log_weight"):
        weights = [{"day": r.day.isoformat(), "kg": r.weight_kg} for r in db.scalars(select(GoalDay).where(
            GoalDay.goal_id == g.id, GoalDay.weight_kg.is_not(None)).order_by(GoalDay.day))]
    auto_data = _auto_data(db, user, day, day) if day not in data["water"] and day < hist_start else data
    return {
        **_summary(db, user, g),
        "started_on": g.started_on.isoformat(), "run_start": g.run_start.isoformat(),
        "settings": _settings(g), "day": day.isoformat(), "today": today.isoformat(),
        "blurb": P.PROGRAMS[g.program]["blurb"],
        "tasks": [{**t, "done": bool(checks.get(t["key"], {}).get("done")), "note": checks.get(t["key"], {}).get("note", ""),
                   "auto_done": bool(_auto(t, day, auto_data))} for t in tasks],
        "note": row.note if row else "", "weight_kg": row.weight_kg if row else None,
        "history": history, "missed": missed, "weights": weights,
        "guide": P.info_for(g.program, status), "status_info": status, "coach_on": claude_ready(),
    }


def cheer_challenges(db: Session, user: User, day: date) -> None:
    """Water and steps tick themselves off a checklist, so logging them can finish someone's challenge day."""
    try:
        for g in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.status == "active")).all():
            _maybe_cheer(db, user, g, day)
    except Exception as exc:  # a missed cheer must never break saving a log
        db.rollback()
        log.warning("Challenge cheer failed for user %s: %s", user.id, exc)


@router.put("/{goal_id}/day/{day}")
def save_day(goal_id: int, day: date, body: DayIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    today = user_today(user)
    if day > today or day < g.started_on:
        raise HTTPException(400, "You can only fill in days since this goal started.")
    keys = {t["key"] for t in _tasks(g, _status(g, today))}
    row = db.scalar(select(GoalDay).where(GoalDay.goal_id == g.id, GoalDay.day == day))
    if not row:
        row = GoalDay(goal_id=g.id, day=day)
        db.add(row)
    row.checks_json = json.dumps({k: v.model_dump() for k, v in body.checks.items() if k in keys})
    row.note = (body.note or "").strip() or None
    new_weight = body.weight_kg if body.weight_kg != row.weight_kg else None
    row.weight_kg = body.weight_kg
    db.commit()
    if new_weight:  # one weight history, wherever it was typed in
        save_measure(db, user, "weight", day, new_weight)
    _maybe_cheer(db, user, g, day)
    gid = _linked_group(db, user, g)
    if gid:
        from .models import Group
        from .streaks import check_group
        check_group(db, db.get(Group, gid))
    return {"ok": True}


@router.post("/{goal_id}/restart")
def restart(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    g.run_start = user_today(user)
    g.status = "active"
    db.commit()
    gid = _linked_group(db, user, g)
    if gid and g.program == "75hard":
        first = (user.name.split() or ["Someone"])[0]
        _post_event(db, gid, f"💪 {first} is starting 75 Hard again from Day 1. Cheer them on!")
    return _summary(db, user, g)


@router.patch("/{goal_id}")
def update_goal(goal_id: int, body: GoalPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    if body.status:
        g.status = body.status
    if body.settings:
        s = _settings(g)
        new = body.settings
        if new.last_period:
            s["last_period"] = new.last_period.isoformat()
        if new.cycle_days:
            s["cycle_days"] = new.cycle_days
        if new.lmp or new.due_date:
            s["lmp"] = (new.lmp or new.due_date - timedelta(days=280)).isoformat()
        if new.tasks and g.program == "custom":
            s["tasks"] = [{"key": f"t{i + 1}", "label": t.label.strip(), "hint": t.hint.strip()}
                          for i, t in enumerate(new.tasks)]
        if new.title and g.program == "custom":
            g.title = new.title.strip()[:80]
        g.settings_json = json.dumps(s)
    db.commit()
    return _summary(db, user, g)


@router.delete("/{goal_id}")
def delete_goal(goal_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    for r in db.scalars(select(GoalDay).where(GoalDay.goal_id == g.id)):
        db.delete(r)
    db.delete(g)
    db.commit()
    return {"ok": True}


@router.post("/{goal_id}/ask")
def ask(goal_id: int, body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    g = _mine(db, user, goal_id)
    question = ai.guard_text(body.question.strip())
    today = user_today(user)
    ai.spend(db, user.id, "goal_ask", today)
    status = _status(g, today)
    prof = db.scalar(select(HealthProfile).where(HealthProfile.user_id == user.id))
    ctx = [f"Goal: {g.title} (day {(today - g.run_start).days + 1})"]
    if g.program == "pregnancy" and status:
        ctx.append(f"Pregnancy: week {status['week']}, trimester {status['trimester']}")
    if g.program == "ttc_female" and status:
        ctx.append(f"Cycle day {status['cycle_day']} of about {status['cycle_days']}")
    if prof:
        ctx.append(f"Eats: {FOOD_WORDS.get(prof.food_pref or '', 'no preference given')}; avoids: {prof.food_notes or 'nothing listed'}")
    ctx.append("Question: " + ai.wrap(question))
    return {"answer": _claude(ASK_SYSTEM, "\n".join(ctx), Answer).answer.strip()}
