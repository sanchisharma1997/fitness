"""Everyone's day is their own. These two zones are 25 hours apart, so their dates always differ."""
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.db import SessionLocal
from app.models import ChatMessage, GroupStreakDay
from app.reminders import local_day, user_today

EARLY, LATE = "Pacific/Kiritimati", "Pacific/Pago_Pago"


def photo(gid, person, zone, day):
    at = datetime.combine(day, time(13), ZoneInfo(zone)).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    with SessionLocal() as db:
        db.add(ChatMessage(group_id=gid, user_id=person.id, kind="photo", text="", created_at=at))
        db.commit()


def move(person, zone):
    person.call("PATCH", "/me", {"timezone": zone})
    return date.fromisoformat(person.get("/me")["today"])


def test_local_day_follows_the_clock_changes():
    berlin = SimpleNamespace(timezone="Europe/Berlin")
    assert local_day(berlin, datetime(2026, 10, 24, 22, 0)) == date(2026, 10, 25)
    assert local_day(berlin, datetime(2026, 10, 25, 22, 30)) == date(2026, 10, 25)  # a 25 hour day
    assert local_day(berlin, datetime(2026, 10, 25, 23, 0)) == date(2026, 10, 26)
    assert user_today(SimpleNamespace(timezone="Not/AZone"))  # falls back to UTC


def test_today_is_each_persons_own(new_person):
    p = new_person()
    early = move(p, EARLY)
    p.put(f"/me/intake/{early}", {"glasses": 3, "teas": 0})
    late = move(p, LATE)
    assert early > late
    assert p.get("/me/health")["today"] == p.get("/me/train")["today"] == late.isoformat()
    p.put(f"/me/intake/{late + timedelta(days=1)}", {"glasses": 3, "teas": 0}, status=400)
    p.call("PATCH", "/me", {"timezone": "Mars/Base"}, status=422)


def test_group_day_stays_open_for_people_further_west(group, boss, new_person):
    """The owner's Monday is over long before the last member's: their Monday must still count."""
    gid, _ = group
    west = new_person()
    try:
        early, late = move(boss, EARLY), move(west, LATE)
        assert late < early
        boss.put(f"/me/intake/{late}", {"glasses": 12, "teas": 0})
        photo(gid, boss, EARLY, late)
        photo(gid, west, LATE, late)
        west.put(f"/me/intake/{late}", {"glasses": 12, "teas": 0})
        with SessionLocal() as db:
            assert [r.day for r in db.query(GroupStreakDay).filter(GroupStreakDay.group_id == gid)] == [late]
        mine = boss.get(f"/groups/{gid}/streak")
        assert mine["group_streak"] == 1
        assert mine["today"]["day"] == early.isoformat() and mine["today"]["photos"] == 0  # a fresh day for the owner
        theirs = west.get(f"/groups/{gid}/streak")
        assert theirs["today"]["day"] == late.isoformat() and theirs["today"]["met"]
    finally:
        move(boss, "UTC")
