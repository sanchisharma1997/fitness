"""The easier group streak, barcodes, and invite links in the app."""
from datetime import datetime

import pytest
import requests

from app import barcodes, streaks
from app.db import SessionLocal
from app.models import ChatMessage, Group, GroupStreakDay
from sqlalchemy import select


# ---------- group streak: half the group is enough ----------

def squad(new_person, n):
    owner = new_person("Owner")
    gid = owner.post("/groups", {"name": "Squad"})["id"]
    token = owner.get(f"/groups/{gid}")["group"]["share_link"].rsplit("/", 1)[1]
    rest = [new_person(f"P{i}") for i in range(n - 1)]
    for p in rest:
        p.post(f"/join/{token}")
    return gid, [owner, *rest]


def share_plate(gid, p):
    with SessionLocal() as db:
        db.add(ChatMessage(group_id=gid, user_id=p.id, kind="photo", text="", created_at=datetime.utcnow()))
        db.commit()
        streaks.check_group(db, db.get(Group, gid))


@pytest.mark.parametrize("people, need", [(1, 1), (2, 1), (3, 2), (5, 3)])
def test_half_the_plates_are_enough(new_person, today, people, need):
    gid, everyone = squad(new_person, people)
    for p in everyone:
        p.put(f"/me/intake/{today}", {"glasses": 40})
    for i, p in enumerate(everyone[:need]):
        status = everyone[0].get(f"/groups/{gid}/streak")
        assert not status["today"]["met"] and status["today"]["need_photos"] == need and status["today"]["photos"] == i
        share_plate(gid, p)
    now = everyone[0].get(f"/groups/{gid}/streak")
    assert now["today"]["met"] and now["group_streak"] == 1
    share_plate(gid, everyone[-1])  # more plates don't count the day twice
    with SessionLocal() as db:
        assert len(db.scalars(select(GroupStreakDay).where(GroupStreakDay.group_id == gid)).all()) == 1
        cheer = db.scalar(select(ChatMessage).where(ChatMessage.group_id == gid, ChatMessage.kind == "cheer"))
        assert f"You shared {need} plate" in cheer.text


def test_two_photos_from_one_person_are_one_plate_and_water_still_counts(new_person, today):
    gid, (a, b, c) = squad(new_person, 3)
    a.put(f"/me/intake/{today}", {"glasses": 40})
    share_plate(gid, a)
    share_plate(gid, a)
    assert a.get(f"/groups/{gid}/streak")["today"]["photos"] == 1
    share_plate(gid, b)
    assert not a.get(f"/groups/{gid}/streak")["today"]["met"]  # enough plates, but only a third of the water
    b.put(f"/me/intake/{today}", {"glasses": 40})
    assert a.get(f"/groups/{gid}/streak")["today"]["met"]


# ---------- barcodes ----------

GOOD = {"product_name": "Hazelnut  spread", "brands": "Nutty, Other", "serving_quantity": "15", "product_quantity": 400,
        "nutriments": {"energy-kcal_100g": 539, "proteins_100g": 6.3, "carbohydrates_100g": "57.5", "fat_100g": 30.9}}


class Answer:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        if self.body is None:
            raise ValueError("not json")
        return self.body


@pytest.fixture
def food_db(monkeypatch):
    barcodes._found.clear()
    barcodes._asked.clear()
    asked = []

    def use(answer):
        def get(url, **kw):
            asked.append((url, kw))
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(barcodes.requests, "get", get)
        return asked
    return use


def test_scanning_a_product_and_adding_it(new_person, food_db, today):
    asked = food_db(Answer({"product": GOOD}))
    p = new_person("Scanner")
    f = p.get("/me/food/barcode/3017620422003")
    assert f["name"] == "Nutty Hazelnut spread" and f["serving"] == 15 and f["pack"] == 400 and f["unit"] == "g"
    assert f["per100"] == {"calories": 539, "protein_g": 6.3, "carbs_g": 57.5, "fat_g": 30.9, "fiber_g": 0}
    assert f["missing"] == ["fiber_g"]
    p.get("/me/food/barcode/3017620422003")
    assert len(asked) == 1  # remembered
    sent = str(asked[0]).lower()
    assert "scanner" not in sent and "@" not in sent and "authorization" not in sent  # nothing about the person
    assert p.get(f"/me/health/day/{today}")["foods"] == []  # looking isn't logging
    p.post("/me/food", {"day": str(today), "meal": "snack", "text": "Nutty Hazelnut spread, 15 g", "counted_by": "barcode",
                        "items": [{"name": f["name"], "amount": "15 g", "calories": 81, "protein_g": 0.9}]})
    day = p.get(f"/me/health/day/{today}")
    assert day["totals"]["calories"] == 81 and day["foods"][0]["counted_by"] == "barcode"


@pytest.mark.parametrize("code", ["123", "3017620422004", "abcdefgh", "30176204220030000", "٣٠١٧٦٢٠٤٢٢٠٠٣"])
def test_only_real_barcodes_are_looked_up(new_person, food_db, code):
    asked = food_db(Answer({"product": GOOD}))
    new_person("Typo").get(f"/me/food/barcode/{code}", status=400)
    assert not asked


def test_unknown_products_and_a_silent_database(new_person, food_db):
    p = new_person("Unlucky")
    food_db(Answer({"status": 0}, 404))
    p.get("/me/food/barcode/96385074", status=404)
    food_db(Answer({"product": {"product_name": "No numbers", "nutriments": {}}}))
    p.get("/me/food/barcode/036000291452", status=404)
    asked = food_db(requests.Timeout())
    p.get("/me/food/barcode/4006381333931", status=502)
    p.get("/me/food/barcode/4006381333931", status=502)
    assert len(asked) == 4  # no answer isn't remembered, so it can be tried again
    food_db(Answer(None))
    p.get("/me/food/barcode/4006381333931", status=502)


def test_everyone_together_stays_under_the_limit(new_person, food_db, monkeypatch):
    monkeypatch.setattr(barcodes, "A_MINUTE", 1)
    food_db(Answer({"product": GOOD}))
    p = new_person("Fast")
    p.get("/me/food/barcode/3017620422003")
    p.get("/me/food/barcode/4006381333931", status=429)
    p.get("/me/food/barcode/3017620422003")  # already known


def test_odd_numbers_from_the_database():
    read = barcodes.read
    base = {"product_name": "X"}
    assert read({**base, "nutriments": {"energy_100g": 418.4}})["per100"]["calories"] == 100  # only kilojoules
    assert read({**base, "nutriments": {"energy-kcal_prepared_100g": 384}})["per100"]["calories"] == 384
    assert read({**base, "nutriments": {"energy-kcal_100g": 99999}}) is None
    assert read({**base, "nutriments": {"energy-kcal_100g": "nan"}}) is None
    odd = read({**base, "nutriments": {"energy-kcal_100g": 40, "proteins_100g": -3}, "serving_quantity": "0",
                "product_quantity": 330, "product_quantity_unit": "ml"})
    assert odd["per100"]["protein_g"] == 0 and "protein_g" in odd["missing"] and odd["serving"] is None
    assert odd["unit"] == "ml" and odd["pack"] == 330
    assert read({"nutriments": {"energy-kcal_100g": 40}}) is None  # no name


def test_barcodes_need_sign_in(client):
    assert client.get("/api/me/food/barcode/3017620422003").status_code == 401
