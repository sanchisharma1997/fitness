"""Daily scores, personal streaks, shields, and what groups may see of them."""
import json
from datetime import date, timedelta

from app.db import SessionLocal
from app.models import ChatMessage, DayScore, GroupStreakDay, Intake
from app.scores import needed, walk

DAY0 = date(2026, 1, 1)


def play(pattern):
    """'1' a good day, '0' a missed one. The last one is today."""
    return walk({DAY0 + timedelta(days=i): c == "1" for i, c in enumerate(pattern)}, DAY0 + timedelta(days=len(pattern) - 1))


def put_scores(person, pattern, today):
    """Give someone a history, ending yesterday."""
    with SessionLocal() as db:
        for i, c in enumerate(reversed(pattern), 1):
            good = c == "1"
            db.merge(DayScore(user_id=person.id, day=today - timedelta(days=i), met=5 if good else 0, total=5, good=good, water_counts=False))
        db.commit()


def test_how_many_goals_make_a_good_day():
    assert [needed(n) for n in (1, 2, 3, 4, 5, 6)] == [1, 2, 2, 3, 3, 4]


def test_streak_and_shield_rules():
    def says(pattern):
        w = play(pattern)
        return w["current"], w["best"], w["shields"], w["good_days"]
    assert says("0") == (0, 0, 0, 0)
    assert says("110") == (2, 2, 0, 2)  # today isn't over, so it can't break anything
    assert says("1101") == (1, 2, 0, 3)  # no shield yet: start again, keep the best and the total
    assert says("1" * 7) == (7, 7, 1, 7)
    assert says("1" * 7 + "01") == (8, 8, 0, 8)  # the shield covers one day, which doesn't add to the streak
    assert says("1" * 7 + "001") == (1, 7, 0, 8)
    assert says("1" * 28)[2] == 2  # never more than two
    assert says("1" * 14 + "001") == (15, 15, 0, 15)
    assert play("1" * 7 + "01")["states"][DAY0 + timedelta(days=7)] == "shield"


def test_three_of_five_goals_is_a_good_day(new_person, today, ago):
    p = new_person()
    target = p.get("/me")["user"]["daily_target"]
    s = p.get("/me/streak")
    assert s["today"] == {"met": 0, "total": 5, "need": 3, "good": False} and s["current"] == 0
    p.put(f"/me/intake/{today}", {"glasses": target, "teas": 0})
    p.put(f"/me/activity/{today}", {"steps": 30000, "workout_minutes": 0})
    assert p.get("/me/streak")["current"] == 0
    p.put(f"/me/sleep/{today}", {"minutes": 500})
    s = p.get("/me/streak")
    assert (s["current"], s["best"], s["good_days"], s["today"]["met"], s["to_next_shield"]) == (1, 1, 1, 3, 6)
    assert s["days"][-1] == {"day": today.isoformat(), "state": "good"}
    p.put(f"/me/sleep/{today}", {"minutes": 0})  # taking it back counts too
    assert p.get("/me/streak")["current"] == 0


def test_every_kind_of_log_updates_the_score(new_person, today):
    p = new_person()

    def met():
        with SessionLocal() as db:  # what's stored, not worked out again on reading
            return db.query(DayScore).filter(DayScore.user_id == p.id, DayScore.day == today).one().met
    meal = {"day": today.isoformat(), "meal": "lunch", "text": "Big thali", "counted_by": "list", "items": [
        {"name": "Thali", "qty": "1", "calories": 900, "protein_g": 200, "carbs_g": 50, "fat_g": 20, "fiber_g": 60}]}
    food = p.post("/me/food", meal)
    assert met() == 2
    p.call("DELETE", f"/me/food/{food['id']}")
    assert met() == 0
    sid = p.post("/me/supplements", {"name": "Vitamin D"})["id"]
    p.put(f"/me/supplements/{sid}/day/{today}", {"taken": True})
    assert met() == 1 and p.get("/me/streak")["today"]["total"] == 6


def test_late_log_mends_and_new_goals_dont_rewrite(new_person, today, ago):
    p = new_person()
    p.put("/me/habits", {"hidden": ["protein", "fiber", "move", "sleep", "vitamins"]})
    target = p.get("/me")["user"]["daily_target"]
    for n in (3, 1, 0):
        p.put(f"/me/intake/{ago(n)}", {"glasses": target, "teas": 0})
    assert p.get("/me/streak")["current"] == 2
    p.put(f"/me/intake/{ago(2)}", {"glasses": target, "teas": 0})
    assert p.get("/me/streak")["current"] == 4
    p.call("PATCH", "/me", {"daily_target": target + 5})
    s = p.get("/me/streak")
    assert s["current"] == 3 and s["today"]["good"] is False  # only today is judged by the new goal


def test_old_water_streak_is_kept(new_person, today, ago):
    p = new_person(adult=False)  # nothing has been scored for them yet
    target = p.get("/me")["user"]["daily_target"]
    with SessionLocal() as db:
        db.query(DayScore).filter(DayScore.user_id == p.id).delete()
        for n in range(1, 10):
            db.add(Intake(user_id=p.id, day=today - timedelta(days=n), glasses=target, teas=0))
        db.commit()
    s = p.get("/me/streak")
    assert (s["current"], s["shields"], s["today"]["total"]) == (9, 1, 4)
    p.put(f"/me/sleep/{ago(4)}", {"minutes": 60})  # adding to an old day can't break it
    assert p.get("/me/streak")["current"] == 9


def test_group_sees_counts_and_streak_only(group, new_person, today):
    gid, _ = group
    p, friend = new_person("Meera"), new_person("Friend")
    put_scores(p, "1" * 8, today)
    p.put(f"/me/sleep/{today}", {"minutes": 500})
    out = friend.get(f"/groups/{gid}/streak")
    assert out["members"][str(p.id)] == 8
    assert out["scores"][str(p.id)] == {"met": 1, "total": 5, "good": False}
    week = friend.get(f"/groups/{gid}")["scores"]
    mine = [s for s in week if s["user_id"] == p.id and s["day"] == today.isoformat()]
    assert mine == [{"user_id": p.id, "day": today.isoformat(), "met": 1, "total": 5}]
    text = json.dumps([out, week])
    assert not any(word in text for word in ("sleep", "protein", "fiber", "vitamins", "alcohol"))


def share_photos(gid, people):
    with SessionLocal() as db:
        for p in people:
            db.add(ChatMessage(group_id=gid, user_id=p.id, kind="photo", text=""))
        db.commit()


def cheers(gid):
    with SessionLocal() as db:
        return [m.text for m in db.query(ChatMessage).filter(ChatMessage.group_id == gid, ChatMessage.kind == "cheer").order_by(ChatMessage.id)]


def test_group_shield(group, boss, today):
    gid, _ = group
    with SessionLocal() as db:
        for n in [1, *range(3, 10)]:  # seven days, one missed, then yesterday
            db.add(GroupStreakDay(group_id=gid, day=today - timedelta(days=n)))
        db.commit()
    s = boss.get(f"/groups/{gid}/streak")
    assert (s["group_streak"], s["best"], s["shields"], s["saved_yesterday"]) == (8, 8, 0, False)
    with SessionLocal() as db:
        db.query(GroupStreakDay).filter(GroupStreakDay.group_id == gid, GroupStreakDay.day == today - timedelta(days=1)).delete()
        db.commit()
    assert boss.get(f"/groups/{gid}/streak")["group_streak"] == 0  # two misses in a row, one shield


def test_group_earns_a_shield_and_says_so(group, boss, today):
    gid, _ = group
    with SessionLocal() as db:
        for n in range(1, 7):
            db.add(GroupStreakDay(group_id=gid, day=today - timedelta(days=n)))
        db.commit()
    share_photos(gid, [boss])
    boss.put(f"/me/intake/{today}", {"glasses": boss.get("/me")["user"]["daily_target"], "teas": 0})
    boss.put(f"/me/intake/{today}", {"glasses": boss.get("/me")["user"]["daily_target"] + 1, "teas": 0})
    said = cheers(gid)
    assert len(said) == 1 and "7 days" in said[0] and "shield" in said[0]
    assert boss.get(f"/groups/{gid}/streak")["shields"] == 1


def test_steps_can_finish_a_challenge_day_and_the_group_streak(group, boss, today):
    """Steps tick themselves off a challenge, so saving them has to check the group too."""
    gid, _ = group
    boss.put(f"/me/activity/{today}", {"steps": 0, "workout_minutes": 0})
    boss.post(f"/groups/{gid}/challenge", {"program": "fit", "title": "Walkers"})
    goal = boss.post(f"/groups/{gid}/challenge/join")["goal_id"]
    tasks = boss.get(f"/me/goals/{goal}?day={today}")["tasks"]
    assert any(t.get("auto") == "steps" for t in tasks)
    boss.put(f"/me/goals/{goal}/day/{today}", {"checks": {t["key"]: {"done": True} for t in tasks if t.get("auto") != "steps"}})
    assert cheers(gid) == []
    share_photos(gid, [boss])
    boss.put(f"/me/activity/{today}", {"steps": 30000, "workout_minutes": 0})
    said = cheers(gid)
    assert any("ticked off everything" in t for t in said) and any("Group streak: 1 day!" in t for t in said)
    boss.put(f"/me/activity/{today}", {"steps": 31000, "workout_minutes": 0})
    assert cheers(gid) == said  # once a day


def test_removing_someone_removes_their_scores(boss, new_person):
    p = new_person()
    p.get("/me/streak")
    boss.call("DELETE", f"/admin/users/{p.id}")
    with SessionLocal() as db:
        assert db.query(DayScore).filter(DayScore.user_id == p.id).count() == 0
