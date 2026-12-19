import uuid

from sqlalchemy import select

from app.db import SessionLocal
from app.models import InviteLink

from conftest import Person


def sign_in(client, join=None):
    """What a stranger gets back when they try to sign in for the first time."""
    return client.post("/api/auth/dev", json={"email": f"{uuid.uuid4().hex}@example.com", "name": "New",
                                              "join_token": join, "timezone": "UTC"})


def token(person, path="/me/invite-link", method="GET"):
    return person.call(method, path)["link"].rsplit("/invite/", 1)[1]


def test_strangers_need_an_invite(client):
    assert sign_in(client).status_code == 403
    assert sign_in(client, "made-up-token").status_code == 403
    assert sign_in(client, "").status_code == 403


def test_my_link_lets_friends_in_without_joining_a_group(client, new_person):
    p = new_person()
    t = token(p)
    assert t == token(p)  # the same link every time
    friend = Person(client, f"{uuid.uuid4().hex}@example.com", "Friend", t)
    assert friend.get("/me")["groups"] == []
    assert friend.get("/me")["user"]["role"] == "user"
    assert token(friend) != t  # they get their own link to pass on


def test_new_link_stops_the_old_one(client, new_person):
    p = new_person()
    old = token(p)
    new = token(p, "/me/invite-link/new", "POST")
    assert old != new
    assert sign_in(client, old).status_code == 403
    assert sign_in(client, new).status_code == 200


def test_removing_a_person_stops_their_link(client, new_person, boss):
    p = new_person()
    t = token(p)
    boss.call("DELETE", f"/admin/users/{p.id}")
    assert sign_in(client, t).status_code == 403
    with SessionLocal() as db:
        assert not db.scalars(select(InviteLink).where(InviteLink.user_id == p.id)).all()


def test_group_links_still_work(client, group, boss):
    friend = Person(client, f"{uuid.uuid4().hex}@example.com", "Friend", group[1])
    friend.post(f"/join/{group[1]}")
    assert [g["id"] for g in friend.get("/me")["groups"]] == [group[0]]
    friend.post(f"/join/{token(boss)}", status=404)  # an app invite is not a way into anyone's group


def test_links_need_a_sign_in(client):
    assert client.get("/api/me/invite-link").status_code == 401
