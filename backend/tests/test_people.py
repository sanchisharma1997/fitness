"""Friends, and adding your own people straight into a group."""
import uuid

from app.db import SessionLocal
from app.models import Friendship, GroupArrival, Invite

from conftest import Person


def invite_token(p):
    return p.get("/me/invite-link")["link"].rsplit("/invite/", 1)[1]


def newcomer(client, name="Friend", join=None, email=None):
    return Person(client, email or f"{uuid.uuid4().hex}@example.com", name, join)


def people(p):
    return {x["id"]: x for x in p.get("/me/people")}


def make_group(p, name="Family"):
    return p.post("/groups", {"name": name})["id"]


def members(p, gid):
    return {m["user_id"] for m in p.get(f"/groups/{gid}")["members"]}


def test_using_my_invite_link_makes_us_friends(client, new_person):
    p = new_person("Asha")
    friend = newcomer(client, join=invite_token(p))
    assert people(p)[friend.id]["friend"] and people(friend)[p.id]["friend"]
    assert people(friend)[p.id]["groups"] == []
    assert set(people(friend)) == {p.id}  # and nobody else


def test_people_already_using_the_app_connect_by_choice(new_person):
    a, b = new_person("Asha"), new_person("Ben")
    t = invite_token(a)
    seen = b.get(f"/invite/{t}")
    assert (seen["name"], seen["friend"], seen["is_me"]) == ("Asha", False, False)
    assert not people(a)[b.id]["friend"]  # looking isn't accepting (they share the test group)
    b.post(f"/invite/{t}")
    b.post(f"/invite/{t}")
    assert people(a)[b.id]["friend"] and b.get(f"/invite/{t}")["friend"]
    a.post(f"/invite/{t}")  # my own link does nothing
    assert a.id not in people(a)
    b.get("/invite/nope", status=404)
    b.call("DELETE", f"/me/people/{a.id}")
    assert not people(a)[b.id]["friend"] and not people(b)[a.id]["friend"]


def test_email_invite_makes_us_friends(client, new_person):
    p = new_person()
    gid = make_group(p)
    email = f"{uuid.uuid4().hex}@example.com"
    with SessionLocal() as db:
        db.add(Invite(email=email, group_id=gid, invited_by=p.id))
        db.commit()
    friend = newcomer(client, email=email)
    assert people(p)[friend.id] == {**people(p)[friend.id], "friend": True, "groups": [{"id": gid, "name": "Family"}]}


def test_add_friends_and_group_mates_straight_into_a_group(client, new_person):
    p, mate = new_person("Asha"), new_person("Mate")
    friend = newcomer(client, join=invite_token(p))
    gid = make_group(p)
    options = {x["id"]: x["friend"] for x in p.get(f"/groups/{gid}/addable")}
    assert options[friend.id] is True and options[mate.id] is False and p.id not in options
    assert sorted(p.post(f"/groups/{gid}/members", {"user_ids": [friend.id, mate.id, friend.id]})["added"]) == sorted([friend.id, mate.id])
    assert members(p, gid) == {p.id, friend.id, mate.id}
    assert friend.get("/me")["added_to"] == [{"id": gid, "name": "Family", "by": "Asha"}]
    friend.post(f"/me/added/{gid}/seen")
    assert friend.get("/me")["added_to"] == [] and mate.get("/me")["added_to"]
    assert friend.id not in {x["id"] for x in p.get(f"/groups/{gid}/addable")}


def test_only_my_own_people_and_only_if_i_run_the_group(client, new_person):
    p, other = new_person("Asha"), new_person("Other")
    stranger = newcomer(client, "Stranger", invite_token(other))  # Other's friend, not Asha's
    gid = make_group(p)
    p.post(f"/groups/{gid}/members", {"user_ids": [stranger.id, 999999, p.id]}, status=400)
    assert members(p, gid) == {p.id}
    p.post(f"/groups/{gid}/members", {"user_ids": [other.id]})
    other.post(f"/groups/{gid}/members", {"user_ids": [stranger.id]}, status=403)  # a member, not a captain
    other.get(f"/groups/{gid}/addable", status=403)
    stranger.post(f"/groups/{gid}/members", {"user_ids": [stranger.id]}, status=404)
    p.call("PATCH", f"/groups/{gid}/members/{other.id}", {"role": "captain"})
    assert other.post(f"/groups/{gid}/members", {"user_ids": [stranger.id]})["added"] == [stranger.id]


def test_leaving_means_you_cant_be_put_back(client, new_person):
    p = new_person("Asha")
    friend = newcomer(client, join=invite_token(p))
    gid = make_group(p)
    link = p.get(f"/groups/{gid}")["group"]["share_link"].rsplit("/", 1)[1]
    p.post(f"/groups/{gid}/members", {"user_ids": [friend.id]})
    friend.call("DELETE", f"/groups/{gid}/leave")
    assert friend.get("/me")["added_to"] == []
    assert next(x for x in p.get(f"/groups/{gid}/addable") if x["id"] == friend.id)["left"] is True
    p.post(f"/groups/{gid}/members", {"user_ids": [friend.id]}, status=400)
    friend.post(f"/join/{link}")  # their own choice
    p.call("DELETE", f"/groups/{gid}/members/{friend.id}")  # taken out by the owner, so can come back
    assert p.post(f"/groups/{gid}/members", {"user_ids": [friend.id]})["added"] == [friend.id]


def test_blocking_stops_adding_both_ways(client, new_person):
    p = new_person("Asha")
    friend = newcomer(client, join=invite_token(p))
    chat = friend.post("/dm", {"user_id": p.id})["id"]  # friends can message without sharing a group
    friend.post(f"/dm/{chat}", {"text": "hi"})
    friend.post(f"/dm/{chat}/block", {"block": True})
    for a, b in ((p, friend), (friend, p)):
        gid = make_group(a)
        a.post(f"/groups/{gid}/members", {"user_ids": [b.id]}, status=400)


def test_strangers_cant_message(client, new_person):
    p, other = new_person("Asha"), new_person("Other")
    stranger = newcomer(client, "Stranger", invite_token(other))
    p.post("/dm", {"user_id": stranger.id}, status=404)
    assert stranger.id not in {x["id"] for x in p.get("/dm")["people"]}


def test_removing_a_person_or_group_cleans_up(client, boss, new_person):
    p = new_person("Asha")
    friend = newcomer(client, join=invite_token(p))
    gid, gone = make_group(friend), make_group(p, "Gone")
    friend.post(f"/groups/{gid}/members", {"user_ids": [p.id]})
    p.post(f"/groups/{gone}/members", {"user_ids": [friend.id]})
    p.call("DELETE", f"/groups/{gone}")
    assert friend.get("/me")["added_to"] == []
    boss.call("DELETE", f"/admin/users/{friend.id}")
    with SessionLocal() as db:
        assert db.query(Friendship).filter((Friendship.user_a == friend.id) | (Friendship.user_b == friend.id)).count() == 0
        assert db.query(GroupArrival).filter((GroupArrival.user_id == friend.id) | (GroupArrival.added_by == friend.id)).count() == 0
    assert friend.id not in people(p)
