"""Earning badges, keeping them, and showing only the chosen ones."""
from datetime import datetime, timedelta

from app.badges import BADGES, BY_KEY
from app.db import SessionLocal
from app.models import (Activity, ChatMessage, DayScore, EarnedBadge, GroupStreakDay, Intake, Membership, SleepLog)


def add(*rows):
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()


def history(person, pattern, today):
    """'1' a good day, '0' a missed one, ending yesterday."""
    add(*[DayScore(user_id=person.id, day=today - timedelta(days=i), met=5 if c == "1" else 0, total=5, good=c == "1")
          for i, c in enumerate(reversed(pattern), 1)])


def earned(person):
    return {b["key"] for b in person.get("/me/badges")["badges"] if b["earned_on"]}


def badge(person, key):
    return next(b for b in person.get("/me/badges")["badges"] if b["key"] == key)


def test_the_list_is_sound():
    assert len(BY_KEY) == len(BADGES) == 25 and all(len(b.key) <= 20 and b.target > 0 for b in BADGES)
    words = " ".join(f"{b.key} {b.name} {b.how}" for b in BADGES).lower()
    assert not any(w in words for w in ("weight", "kg", "lose weight", "waist", "alcohol", "calorie", "vitamin", "tablet", "bmi"))


def test_nothing_to_start_with_then_first_sip(new_person, today):
    p = new_person()
    assert earned(p) == set()
    p.put(f"/me/intake/{today}", {"glasses": 1, "teas": 0})
    new = p.get("/me/streak")["badges"]
    assert [b["key"] for b in new["new"]] == ["sip"] and (new["earned"], new["total"]) == (1, 25)
    assert p.get("/me/streak")["badges"]["new"]  # still there until they've seen it
    p.post("/me/badges/seen")
    assert p.get("/me/streak")["badges"]["new"] == []
    p.put(f"/me/intake/{today}", {"glasses": 0, "teas": 0})
    assert earned(p) == {"sip"}  # kept for good
    assert badge(p, "sip")["earned_on"] == today.isoformat()


def test_streak_badges(new_person, today):
    p = new_person()
    history(p, "1" * 7, today)
    assert earned(p) >= {"spark", "streak3", "streak7", "full1"} and "comeback" not in earned(p)
    assert badge(p, "streak30")["value"] == 7


def test_comeback_needs_a_real_break(new_person, today):
    shielded, short, back = new_person(), new_person(), new_person()
    history(shielded, "1" * 7 + "0" + "111", today)  # a shield covered it: nothing was lost
    history(short, "110" + "111", today)  # two days wasn't a streak worth losing
    history(back, "1110" + "111", today)
    assert ["comeback" in earned(p) for p in (shielded, short, back)] == [False, False, True]


def test_one_huge_day_is_capped(new_person, today):
    p = new_person()
    add(Intake(user_id=p.id, day=today - timedelta(days=1), glasses=40, teas=10),
        Activity(user_id=p.id, day=today - timedelta(days=1), steps=150000, workout_minutes=5))
    assert badge(p, "bathtub")["value"] == 4 and badge(p, "marathon")["value"] == 30000
    assert badge(p, "moves10")["value"] == 0 and "tea10" in earned(p)


def test_sleep_uses_their_own_goal(new_person, today):
    p = new_person()
    add(*[SleepLog(user_id=p.id, day=today - timedelta(days=n), minutes=430 if n < 7 else 300) for n in range(1, 9)])
    assert badge(p, "sleep7")["value"] == 6


def test_group_badges(group, boss, new_person, today):
    gid, _ = group
    p = new_person()
    assert "squad" not in earned(p)  # two people so far
    late = new_person("Late")
    assert "squad" in earned(p)
    with SessionLocal() as db:  # p has been here for weeks, the other joined today
        db.query(Membership).filter_by(user_id=p.id, group_id=gid).one().joined_at = datetime.utcnow() - timedelta(days=40)
        db.add_all([GroupStreakDay(group_id=gid, day=today - timedelta(days=n)) for n in range(1, 8)])
        db.add(ChatMessage(group_id=gid, user_id=p.id, kind="photo", text=""))
        db.commit()
    assert earned(p) >= {"together7", "plate"}
    assert not {"together7", "plate"} & earned(late)


def test_crown_goes_to_the_best_share_of_a_finished_week(group, new_person, today):
    gid, _ = group
    winner, second = new_person("Win"), new_person("Second")
    monday = today - timedelta(days=today.weekday())
    with SessionLocal() as db:
        for p in (winner, second):
            db.query(Membership).filter_by(user_id=p.id, group_id=gid).one().joined_at = datetime.utcnow() - timedelta(days=40)
            p.get("/me/streak")
        # this week isn't over, so leading it wins nothing
        db.query(DayScore).filter_by(user_id=second.id, day=today).one().met = 5
        for n in range(1, 4):
            db.add(DayScore(user_id=winner.id, day=monday - timedelta(days=n), met=2, total=2, good=True))
            db.add(DayScore(user_id=second.id, day=monday - timedelta(days=n), met=4, total=5, good=True))
            db.add(Intake(user_id=second.id, day=monday - timedelta(days=n), glasses=20, teas=0))
        db.commit()
    assert "crown" in earned(winner) and "crown" not in earned(second)


def test_groups_see_only_chosen_badges(group, new_person, today):
    gid, _ = group
    p, friend = new_person("Meera"), new_person("Friend")
    history(p, "1" * 7, today)

    def seen():
        return [b["key"] for b in next(m for m in friend.get(f"/groups/{gid}")["members"] if m["user_id"] == p.id)["badges"]]
    assert len(earned(p)) >= 4 and seen() == []  # nothing unless they choose it
    for key in ("streak7", "spark", "full1"):
        p.put(f"/me/badges/{key}", {"shown": True})
    assert sorted(seen()) == ["full1", "spark", "streak7"]
    p.put("/me/badges/streak3", {"shown": True}, status=400)
    p.put("/me/badges/spark", {"shown": True})  # already up: fine
    p.put("/me/badges/spark", {"shown": False})
    p.put("/me/badges/streak3", {"shown": True})
    assert sorted(seen()) == ["full1", "streak3", "streak7"]
    p.put("/me/badges/goat", {"shown": True}, status=404)
    friend.put("/me/badges/streak7", {"shown": True}, status=404)  # not theirs


def test_removing_someone_removes_their_badges(boss, new_person, today):
    p = new_person()
    history(p, "1", today)
    assert earned(p)
    boss.call("DELETE", f"/admin/users/{p.id}")
    with SessionLocal() as db:
        assert db.query(EarnedBadge).filter_by(user_id=p.id).count() == 0
