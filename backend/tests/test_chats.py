"""Chats: unread counts, ticks, replies, reactions, mute and notifications."""
import base64
import json
import os
from datetime import datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app import push
from app.db import SessionLocal
from app.models import ChatPresence, PushDevice, Reaction, User


def say(p, gid, text, **more):
    return p.post(f"/groups/{gid}/chat", {"text": text, **more})


def dm(a, b):
    return a.post("/dm", {"user_id": b.id})["id"]


def reader(chat, person):
    return next(r for r in chat["readers"] if r["id"] == person.id)


def away(person, minutes=5):
    """As if they closed the app a while ago."""
    with SessionLocal() as db:
        db.get(User, person.id).last_seen = datetime.utcnow() - timedelta(minutes=minutes)
        for row in db.scalars(select(ChatPresence).where(ChatPresence.user_id == person.id)):
            db.delete(row)
        db.commit()


# ---------- unread and ticks ----------

def test_group_unread_starts_at_zero_and_clears_when_read(new_person, group):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    say(a, gid, "old news")
    assert b.get("/dm/unread")["unread"] == 0  # first look: nobody is greeted by old messages
    say(a, gid, "one")
    say(a, gid, "two")
    assert b.get("/dm/unread")["unread"] == 2
    assert a.get("/dm/unread")["unread"] == 0  # my own don't count
    chat = next(c for c in b.get("/chats")["chats"] if c["kind"] == "group" and c["id"] == gid)
    assert (chat["unread"], chat["last"]["text"], chat["last"]["by"], chat["last"]["mine"]) == (2, "two", "Asha", False)
    seen = b.get(f"/groups/{gid}/chat")
    assert [m["text"] for m in seen["messages"] if m["id"] > seen["read_to"]] == ["one", "two"]
    assert b.get("/dm/unread")["unread"] == 0


def test_group_ticks_go_sent_arrived_read(new_person, group):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    b.get(f"/groups/{gid}/chat")
    away(b)
    m = say(a, gid, "hello")
    r = reader(a.get(f"/groups/{gid}/chat"), b)
    assert r["got"] < m["id"] and r["read"] < m["id"]
    b.get("/dm/unread")  # their app is open, on another screen
    r = reader(a.get(f"/groups/{gid}/chat"), b)
    assert r["got"] >= m["id"] > r["read"]
    b.get(f"/groups/{gid}/chat")
    assert reader(a.get(f"/groups/{gid}/chat"), b)["read"] >= m["id"]


def test_private_ticks(new_person):
    a, b = new_person("Asha"), new_person("Ben")
    c = dm(a, b)
    away(b)
    m = a.post(f"/dm/{c}", {"text": "hi"})
    r = a.get(f"/dm/{c}")["readers"][0]
    assert r["name"] == "Ben" and r["got"] < m["id"]
    b.get("/chats")
    r = a.get(f"/dm/{c}")["readers"][0]
    assert r["got"] >= m["id"] > r["read"]
    b.get(f"/dm/{c}")
    assert a.get(f"/dm/{c}")["readers"][0]["read"] == m["id"]


def test_muted_chats_dont_count_in_the_menu(new_person, group):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    b.put(f"/groups/{gid}/chat/mute", {"muted": True})
    c = dm(a, b)
    b.put(f"/dm/{c}/mute", {"muted": True})
    say(a, gid, "psst")
    a.post(f"/dm/{c}", {"text": "psst"})
    assert b.get("/dm/unread")["unread"] == 0
    assert all(x["unread"] == 1 and x["muted"] for x in b.get("/chats")["chats"])  # still shown in the list
    b.put(f"/dm/{c}/mute", {"muted": False})
    assert b.get("/dm/unread")["unread"] == 1
    assert b.get(f"/groups/{gid}/chat")["muted"] is True


# ---------- replies, reactions, older messages ----------

def test_replies_quote_only_this_chat(new_person, group, boss):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    first = say(a, gid, "who wants soup?")
    reply = say(b, gid, "me!", reply_to=first["id"])
    assert reply["quote"] == {"id": first["id"], "user_id": a.id, "name": "Asha", "text": "who wants soup?", "photo": False}
    other = boss.post("/groups", {"name": "Other"})["id"]
    secret = say(boss, other, "secret plan")
    out = say(b, gid, "nosy", reply_to=secret["id"])
    assert out["reply_to"] is None and out["quote"] is None
    b.post(f"/groups/{gid}/chat/{first['id']}/report")
    shown = next(m for m in b.get(f"/groups/{gid}/chat")["messages"] if m["id"] == reply["id"])
    assert shown["quote"]["text"] == "Reported message"
    c, d = dm(a, b), dm(a, boss)
    hidden = a.post(f"/dm/{d}", {"text": "for the boss only"})
    assert b.post(f"/dm/{c}", {"text": "hm", "reply_to": hidden["id"]})["quote"] is None
    ok = a.post(f"/dm/{c}", {"text": "lunch?"})
    assert b.post(f"/dm/{c}", {"text": "yes", "reply_to": ok["id"]})["quote"]["text"] == "lunch?"
    assert a.get(f"/dm/{c}")["messages"][-1]["quote"]["name"] == "Asha"


def test_reactions_one_each(new_person, group):
    a, b, out = new_person("Asha"), new_person("Ben"), new_person("Out")
    gid = group[0]
    m = say(a, gid, "ran 5 km")
    path = f"/groups/{gid}/chat/{m['id']}/reaction"
    assert b.put(path, {"emoji": "strong"}) == [{"key": "strong", "who": ["Ben"], "mine": True}]
    a.put(path, {"emoji": "strong"})
    assert a.get(f"/groups/{gid}/chat")["reactions"][str(m["id"])] == [{"key": "strong", "who": ["Ben", "Asha"], "mine": True}]
    b.put(path, {"emoji": "fire"})
    assert {r["key"]: r["who"] for r in b.put(path, {"emoji": "fire"})} == {"strong": ["Asha"], "fire": ["Ben"]}
    assert [r["key"] for r in b.put(path, {"emoji": None})] == ["strong"]
    b.put(path, {"emoji": "💩"}, status=400)
    out.call("DELETE", f"/groups/{gid}/leave")
    out.put(path, {"emoji": "up"}, status=404)
    c = dm(a, b)
    p = a.post(f"/dm/{c}", {"text": "hey"})
    b.put(f"/dm/{c}/{p['id']}/reaction", {"emoji": "heart"})
    assert a.get(f"/dm/{c}")["reactions"][str(p["id"])][0]["key"] == "heart"
    b.put(f"/dm/{c}/{p['id'] + 99999}/reaction", {"emoji": "heart"}, status=404)


def test_deleted_messages_disappear_for_others_and_take_reactions_along(new_person, group):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    m, keep = say(a, gid, "oops"), say(a, gid, "fine")
    b.put(f"/groups/{gid}/chat/{m['id']}/reaction", {"emoji": "laugh"})
    a.call("DELETE", f"/groups/{gid}/chat/{m['id']}")
    now = b.get(f"/groups/{gid}/chat?after={keep['id']}")
    assert now["messages"] == [] and m["id"] not in now["ids"] and keep["id"] in now["ids"]
    if SessionLocal.kw["bind"].dialect.name != "sqlite":  # SQLite leaves linked rows behind
        with SessionLocal() as db:
            assert not db.scalars(select(Reaction).where(Reaction.group_message_id == m["id"])).all()


def test_older_messages_come_in_pages(new_person):
    a, b = new_person("Asha"), new_person("Ben")
    c = dm(a, b)
    for i in range(55):
        a.post(f"/dm/{c}", {"text": str(i)})
    page = b.get(f"/dm/{c}")
    assert page["more"] and [m["text"] for m in page["messages"]] == [str(i) for i in range(5, 55)]
    old = b.get(f"/dm/{c}?before={page['messages'][0]['id']}")
    assert not old["more"] and [m["text"] for m in old["messages"]] == ["0", "1", "2", "3", "4"]


def test_empty_messages_are_refused(new_person, group):
    a, b = new_person("Asha"), new_person("Ben")
    say_path = f"/groups/{group[0]}/chat"
    a.post(say_path, {"text": "   "}, status=400)
    a.post(f"/dm/{dm(a, b)}", {"text": "  "}, status=400)


# ---------- notifications ----------

def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def device(host="fcm.googleapis.com"):
    key = ec.generate_private_key(ec.SECP256R1()).public_key()
    return {"endpoint": f"https://{host}/send/{os.urandom(8).hex()}",
            "keys": {"p256dh": b64(push._point(key)), "auth": b64(os.urandom(16))}}


class Sent(list):
    answer = 201  # what the delivery service says


@pytest.fixture()
def sent(monkeypatch):
    out = Sent()

    def fake(dev, payload):
        out.append((dev["endpoint"], json.loads(payload)))
        return out.answer
    monkeypatch.setattr(push, "_send", fake)
    return out


def test_encryption_matches_the_standard():
    """The worked example in RFC 8291, section 5."""
    un = push._unb64
    ours = ec.derive_private_key(int.from_bytes(un("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
    out = push.encrypt(b"When I grow up, I want to be a watermelon",
                       un("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"),
                       un("BTBZMqHH6r4Tts7J_aSIgg"), un("DGv6ra1nlYgDCS1FRnbzlw"), ours)
    assert b64(out) == ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6"
                        "PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def test_notifications_reach_the_right_people(new_person, group, sent):
    a, b = new_person("Asha"), new_person("Ben")
    gid = group[0]
    mine, theirs = device(), device("web.push.apple.com")
    a.post("/push", mine)
    b.post("/push", theirs)
    b.post("/push", theirs)  # twice is still one device
    away(b)
    say(a, gid, "soup's on")
    assert sent == [(theirs["endpoint"], {"title": "Test squad", "body": "Asha: soup's on", "url": f"/groups/{gid}/chat",
                                          "tag": f"g:{gid}"})]
    sent.clear()
    c = dm(a, b)
    a.post(f"/dm/{c}", {"text": "x" * 500})
    assert sent[0][1]["title"] == "Asha" and len(sent[0][1]["body"]) < 170 and sent[0][1]["url"] == f"/messages/{c}"
    sent.clear()
    b.get(f"/dm/{c}")  # they have it open
    a.post(f"/dm/{c}", {"text": "no need"})
    b.put(f"/groups/{gid}/chat/mute", {"muted": True})
    away(b)
    say(a, gid, "muted")
    assert sent == []
    a.post(f"/dm/{c}", {"text": "back"})
    assert len(sent) == 1


def test_adding_someone_to_a_group_tells_them(new_person, sent):
    a, b = new_person("Asha"), new_person("Ben")
    b.post("/push", device())
    gid = a.post("/groups", {"name": "Walkers"})["id"]
    a.post(f"/groups/{gid}/members", {"user_ids": [b.id]})
    assert [s[1]["body"] for s in sent] == ["Asha added you to this group"]


def test_dead_devices_are_forgotten_and_sign_out_removes_mine(new_person, sent):
    a, b = new_person("Asha"), new_person("Ben")
    one, two = device(), device()
    b.post("/push", one)
    c = dm(a, b)
    sent.answer = 410
    a.post(f"/dm/{c}", {"text": "hi"})
    a.post(f"/dm/{c}", {"text": "hi"})
    assert len(sent) == 1
    sent.answer = 201
    b.post("/push", two)
    a.call("DELETE", "/push", {"endpoint": two["endpoint"]})  # not yours to remove
    a.post(f"/dm/{c}", {"text": "still there"})
    assert len(sent) == 2
    b.call("DELETE", "/push", {"endpoint": two["endpoint"]})
    a.post(f"/dm/{c}", {"text": "gone"})
    assert len(sent) == 2


def test_a_shared_phone_belongs_to_the_last_person(new_person, sent):
    a, b = new_person("Asha"), new_person("Ben")
    phone = device()
    a.post("/push", phone)
    b.post("/push", phone)
    with SessionLocal() as db:
        assert [d.user_id for d in db.scalars(select(PushDevice).where(PushDevice.endpoint == phone["endpoint"]))] == [b.id]


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/x", "https://evil.example/x", "https://169.254.169.254/latest", "https://fcm.googleapis.com.evil.example/x",
    "https://fcm.googleapis.com:8443/x", "https://user@fcm.googleapis.com/x", "https://localhost/x", "not a url"])
def test_only_real_push_services(new_person, endpoint):
    new_person().post("/push", {**device(), "endpoint": endpoint}, status=400)


def test_a_failed_notification_never_stops_a_message(new_person, monkeypatch):
    a, b = new_person("Asha"), new_person("Ben")
    b.post("/push", device())
    monkeypatch.setattr(push.requests, "post", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("down")))
    c = dm(a, b)
    a.post(f"/dm/{c}", {"text": "still arrives"})
    assert b.get(f"/dm/{c}")["messages"][-1]["text"] == "still arrives"


def test_removing_a_person_forgets_their_devices(new_person, boss):
    p = new_person()
    p.post("/push", device())
    boss.call("DELETE", f"/admin/users/{p.id}")
    with SessionLocal() as db:
        assert not db.scalars(select(PushDevice).where(PushDevice.user_id == p.id)).all()
