"""Database tables.

Big idea: a person's glasses belong to the PERSON (User), not to a group.
Groups are just "scoreboards" that show their members' glasses side by side,
so one tap shows up in every group you're in.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# App-wide roles
APP_ADMIN = "admin"  # can see everyone and remove access
APP_USER = "user"

# Roles inside one group
OWNER = "owner"  # made the group; can do everything in it
CAPTAIN = "captain"  # helps run it: invite and remove members
MEMBER = "member"  # logs their own glasses


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    google_sub: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(80))
    picture: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    role: Mapped[str] = mapped_column(String(16), default=APP_USER)
    daily_target: Mapped[int] = mapped_column(Integer, default=10)
    color: Mapped[str] = mapped_column(String(9), default="#1aa7ec")

    # Reminder settings
    reminders_on: Mapped[bool] = mapped_column(Boolean, default=False)
    remind_every_hours: Mapped[int] = mapped_column(Integer, default=2)
    remind_from_hour: Mapped[int] = mapped_column(Integer, default=9)
    remind_to_hour: Mapped[int] = mapped_column(Integer, default=21)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    last_reminded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    fact_index: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    # The secret part of the share link / QR code: /join/<invite_token>
    invite_token: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="Membership.id"
    )


class Membership(Base):
    """Which person is in which group, and their role there."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_membership"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default=MEMBER)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    group: Mapped[Group] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")


class InviteLink(Base):
    """Someone's own app invite, /invite/<token>. It lets friends sign in the first time; it joins no group."""

    __tablename__ = "invite_links"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    token: Mapped[str] = mapped_column(String(32), unique=True, index=True)


class Friendship(Base):
    """Two people who know each other (see people.py). One row per pair, user_a < user_b."""

    __tablename__ = "friendships"
    __table_args__ = (UniqueConstraint("user_a", "user_b", name="uq_friends"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_a: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    user_b: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GroupArrival(Base):
    """Someone was added to a group by one of their people, or left it by themselves (see people.py)."""

    __tablename__ = "group_arrivals"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_arrival"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    added_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    seen: Mapped[bool] = mapped_column(Boolean, default=False)  # have they been told?
    left_by_choice: Mapped[bool] = mapped_column(Boolean, default=False)


class Invite(Base):
    """An email invite to a group. Also lets that email sign in the first time."""

    __tablename__ = "invites"
    __table_args__ = (UniqueConstraint("email", "group_id", name="uq_invite_email_group"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    invited_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    group: Mapped[Group] = relationship()


class Intake(Base):
    """How many glasses one person drank on one day."""

    __tablename__ = "intake"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_intake_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    glasses: Mapped[int] = mapped_column(Integer, default=0)  # includes teas
    teas: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


# ---------------------------------------------------------------------------
# PRIVATE health data. Only the person themself can ever read these rows:
# no group screen and no admin screen shows them.
# ---------------------------------------------------------------------------


class HealthProfile(Base):
    """Body details and habits, filled in once and edited any time."""

    __tablename__ = "health_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    height_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sex: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)  # female / male / None
    food_pref: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)  # veg, vegan, egg, nonveg, jain
    food_notes: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)  # allergies, dislikes
    workout_types: Mapped[str] = mapped_column(String(200), default="")  # comma list: walk,gym,...
    workout_minutes: Mapped[int] = mapped_column(Integer, default=30)  # planned per workout day
    workout_days: Mapped[int] = mapped_column(Integer, default=3)  # per week
    step_goal: Mapped[int] = mapped_column(Integer, default=8000)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Activity(Base):
    """Steps and workout time for one person on one day."""

    __tablename__ = "activity"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_activity_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    steps: Mapped[int] = mapped_column(Integer, default=0)
    workout_minutes: Mapped[int] = mapped_column(Integer, default=0)
    workout_type: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)


class FoodEntry(Base):
    """One thing someone ate, with the counted nutrition."""

    __tablename__ = "food_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    meal: Mapped[str] = mapped_column(String(16), default="snack")  # breakfast/lunch/dinner/snack
    text: Mapped[str] = mapped_column(String(500))  # what they typed or said
    items_json: Mapped[str] = mapped_column(Text, default="[]")  # the breakdown, item by item
    calories: Mapped[float] = mapped_column(Float, default=0)
    protein_g: Mapped[float] = mapped_column(Float, default=0)
    carbs_g: Mapped[float] = mapped_column(Float, default=0)
    fat_g: Mapped[float] = mapped_column(Float, default=0)
    fiber_g: Mapped[float] = mapped_column(Float, default=0)
    counted_by: Mapped[str] = mapped_column(String(16), default="list")  # list / claude / photo / barcode
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class HabitSettings(Base):
    """Which daily goals someone tracks, and their own targets (None = worked out for them)."""

    __tablename__ = "habit_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    hidden: Mapped[str] = mapped_column(String(120), default="")  # comma list of goals switched off
    sleep_goal_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    protein_goal_g: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fiber_goal_g: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    alcohol_on: Mapped[bool] = mapped_column(Boolean, default=False)  # off until an adult switches it on


class SleepLog(Base):
    """How long someone slept. day = the morning they woke up."""

    __tablename__ = "sleep_logs"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_sleep_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int] = mapped_column(Integer)


class Supplement(Base):
    """A vitamin or tablet on someone's own list. Removing one ends it, so past days stay right."""

    __tablename__ = "supplements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(60), default="")  # "after breakfast"
    weekdays: Mapped[str] = mapped_column(String(7), default="0123456")  # 0 = Monday
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # first day it's no longer due


class SupplementLog(Base):
    """A tablet taken on a day (no row = not taken)."""

    __tablename__ = "supplement_logs"
    __table_args__ = (UniqueConstraint("supplement_id", "day", name="uq_supplement_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplement_id: Mapped[int] = mapped_column(ForeignKey("supplements.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class AlcoholLog(Base):
    """Drinks on a day. 0 means "none today". Never a goal, never scored, never shown to groups."""

    __tablename__ = "alcohol_logs"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_alcohol_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    drinks: Mapped[float] = mapped_column(Float)


class BodyMeasurement(Base):
    """One measurement on one day (kg, cm or %). Never a goal, never scored, never shown to groups."""

    __tablename__ = "body_measurements"
    __table_args__ = (UniqueConstraint("user_id", "kind", "day", name="uq_measure_user_kind_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # a key from tracking.MEASURES
    day: Mapped[date] = mapped_column(Date)
    value: Mapped[float] = mapped_column(Float)


class Plan(Base):
    """A plan Claude wrote for one person. status: option (one of 3 to pick), next (waiting for
    its start date), active, or old."""

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="option")
    title: Mapped[str] = mapped_column(String(80))
    data_json: Mapped[str] = mapped_column(Text)
    goal: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    started_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DayReview(Base):
    """Claude's friendly look back at one day."""

    __tablename__ = "day_reviews"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_review_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    data_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# Group chat. Only members of the group can read it. Food photos land here
# ONLY when someone chooses to share them.
# ---------------------------------------------------------------------------

COACH = "coach"  # message written by Claude


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    kind: Mapped[str] = mapped_column(String(10), default="text")  # text / photo / coach / nudge
    text: Mapped[str] = mapped_column(String(1000), default="")
    reply_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # coach replies point at a message
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    user: Mapped[Optional[User]] = relationship()


class ChatPhoto(Base):
    """The picture for a 'photo' message, kept in the database (phones shrink it to ~100 KB first)."""

    __tablename__ = "chat_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"), unique=True)
    media_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary().with_variant(MEDIUMBLOB(), "mysql"))


class GroupNudge(Base):
    """Remembers that a group already got its evening nudge on a day."""

    __tablename__ = "group_nudges"
    __table_args__ = (UniqueConstraint("group_id", "day", name="uq_nudge_group_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)


# ---------------------------------------------------------------------------
# PRIVATE personal goals (75 Hard, pregnancy, strength...). Only the person sees these.
# ---------------------------------------------------------------------------


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    program: Mapped[str] = mapped_column(String(20))  # a key from programs.PROGRAMS
    title: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(10), default="active")  # active / done / stopped
    started_on: Mapped[date] = mapped_column(Date)
    run_start: Mapped[date] = mapped_column(Date)  # 75 Hard: the current attempt's Day 1
    settings_json: Mapped[str] = mapped_column(Text, default="{}")  # due date, cycle, custom tasks…
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GoalDay(Base):
    """One day of a goal: which boxes were ticked, what was done, and an optional weight."""

    __tablename__ = "goal_days"
    __table_args__ = (UniqueConstraint("goal_id", "day", name="uq_goal_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    checks_json: Mapped[str] = mapped_column(Text, default="{}")  # {"task_key": {"done": true, "note": "5 km run"}}
    note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    weight_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


# ---------------------------------------------------------------------------
# AI guardrails and chat safety
# ---------------------------------------------------------------------------


class AiUsage(Base):
    """How many Claude calls a person made today, per feature (for daily caps)."""

    __tablename__ = "ai_usage"
    __table_args__ = (UniqueConstraint("user_id", "day", "kind", name="uq_ai_usage"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))
    count: Mapped[int] = mapped_column(Integer, default=0)


class ChatReport(Base):
    """A member reported a chat message. It's hidden until an owner/captain keeps or deletes it."""

    __tablename__ = "chat_reports"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_chat_report"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChatKeep(Base):
    """An owner/captain looked at a reported message and kept it."""

    __tablename__ = "chat_keeps"

    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True)


class PhotoFlag(Base):
    """A photo the screen blocked as unsafe. The photo itself is NOT kept, just what kind it was."""

    __tablename__ = "photo_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[Optional[int]] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), nullable=True)
    category: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# Group options, goal challenges, and private one-to-one chats
# ---------------------------------------------------------------------------


class GroupSettings(Base):
    __tablename__ = "group_settings"

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    coach_on: Mapped[bool] = mapped_column(Boolean, default=True)  # Coach Splash comments, @coach and nudges


class GroupChallenge(Base):
    """A group that runs a shared goal (e.g. 75 Hard). Each member's own goal links to it."""

    __tablename__ = "group_challenges"

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    program: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(80))
    tasks_json: Mapped[str] = mapped_column(Text, default="[]")  # for custom challenges
    started_on: Mapped[date] = mapped_column(Date)


class ChallengeEvent(Base):
    """'Asha finished Day 5!' is posted once per goal per day."""

    __tablename__ = "challenge_events"
    __table_args__ = (UniqueConstraint("goal_id", "day", name="uq_challenge_event"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class DirectChat(Base):
    """A private chat between two friends, or people who share a group. user_a < user_b. No coach here."""

    __tablename__ = "direct_chats"
    __table_args__ = (UniqueConstraint("user_a", "user_b", name="uq_direct_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_a: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    user_b: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    read_a: Mapped[int] = mapped_column(Integer, default=0)  # last message id each person has seen
    read_b: Mapped[int] = mapped_column(Integer, default=0)
    blocked_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DirectMessage(Base):
    __tablename__ = "direct_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("direct_chats.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(1000))
    reply_to: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # added later: see create_tables() in main.py
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChatSeat(Base):
    """How far someone has read in a group chat, and whether they muted a chat (see rooms.py).
    Private chats keep how far you've read in direct_chats."""

    __tablename__ = "chat_seats"

    room: Mapped[str] = mapped_column(String(20), primary_key=True)  # 'g:<group id>' or 'd:<chat id>'
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    read: Mapped[int] = mapped_column("read_to", Integer, default=0)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)


class Reaction(Base):
    """A small emoji on a message, one per person. It points at a group message or at a private one."""

    __tablename__ = "chat_reactions"
    __table_args__ = (UniqueConstraint("group_message_id", "user_id", name="uq_reaction_group"),
                      UniqueConstraint("direct_message_id", "user_id", name="uq_reaction_direct"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_message_id: Mapped[Optional[int]] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=True)
    direct_message_id: Mapped[Optional[int]] = mapped_column(ForeignKey("direct_messages.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    emoji: Mapped[str] = mapped_column(String(10))  # a word from rooms.REACTIONS


class PushDevice(Base):
    """A phone or computer where someone turned notifications on (see push.py)."""

    __tablename__ = "push_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint_hash: Mapped[str] = mapped_column(String(64), unique=True)
    endpoint: Mapped[str] = mapped_column(String(1000))
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GroupStreakDay(Base):
    """A day the whole group earned its streak: 50%+ of the group goal AND at least half shared a meal photo."""

    __tablename__ = "group_streak_days"
    __table_args__ = (UniqueConstraint("group_id", "day", name="uq_group_streak_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class DayScore(Base):
    """How many of their goals someone met on a day (see scores.py). Groups see only these numbers."""

    __tablename__ = "day_scores"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_score_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    met: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    good: Mapped[bool] = mapped_column(Boolean)
    water_counts: Mapped[bool] = mapped_column(Boolean, default=False)  # a day from before scores: water alone is enough


class EarnedBadge(Base):
    """A badge someone earned (see badges.py). Kept for good. Groups see it only if shown is on."""

    __tablename__ = "earned_badges"
    __table_args__ = (UniqueConstraint("user_id", "badge", name="uq_badge_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    badge: Mapped[str] = mapped_column(String(20))
    earned_on: Mapped[date] = mapped_column(Date)
    seen: Mapped[bool] = mapped_column(Boolean, default=False)  # celebrated with them yet?
    shown: Mapped[bool] = mapped_column(Boolean, default=False)


class ChatPresence(Base):
    """Who has a chat open right now (and whether they're typing). room = 'g:<group id>' or 'd:<chat id>'."""

    __tablename__ = "chat_presence"

    room: Mapped[str] = mapped_column(String(20), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    typing: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------------------------------------------------------------------------
# PRIVATE training: single workouts, level, rest days and time off (see workouts.py and training.py).
# Groups never see these rows. The minutes of each workout are also added to Activity, so daily goals,
# challenges and badges count them like any other workout time.
# ---------------------------------------------------------------------------


class Workout(Base):
    """One workout. Someone can have several on a day."""

    __tablename__ = "workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(24))  # a key from workout_library.KINDS
    minutes: Mapped[int] = mapped_column(Integer)
    effort: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1 (very easy) to 10 (all out)
    detail_json: Mapped[str] = mapped_column(Text, default="{}")  # exercises, distance, intervals or a count
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TrainingSettings(Base):
    __tablename__ = "training_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    level: Mapped[str] = mapped_column(String(10), default="regular")  # easy / regular / hardcore
    favourites: Mapped[str] = mapped_column(String(600), default="")  # comma list of workout keys


class RestDay(Base):
    """A rest day someone planned. It counts as their movement goal, up to 2 a week."""

    __tablename__ = "rest_days"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_rest_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)


class TrainingPause(Base):
    """Time off for an injury or illness. Only the dates are kept, never the reason."""

    __tablename__ = "training_pauses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # first day back


# ---------------------------------------------------------------------------
# Match day (see matches.py): a squad's next match or event and who's playing, and a PRIVATE big day for anyone.
# ---------------------------------------------------------------------------


class GroupMatch(Base):
    """A match or event the owner or a captain set. The day is a calendar date: each person counts down in their own zone."""

    __tablename__ = "group_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(12))  # a key from matches.KINDS
    sport: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # added later: see create_tables() in main.py
    focus: Mapped[str] = mapped_column(String(12))  # a key from matches.FOCUS
    day: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(300), default="")  # when and where to meet
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MatchAnswer(Base):
    """In, maybe or out. The group sees it; nobody is asked for a reason."""

    __tablename__ = "match_answers"
    __table_args__ = (UniqueConstraint("match_id", "user_id", name="uq_match_answer"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("group_matches.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    answer: Mapped[str] = mapped_column(String(8))


class BigDay(Base):
    """PRIVATE: the one day someone is getting ready for. Groups never see it."""

    __tablename__ = "big_days"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    title: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(12))
    sport: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # added later: see create_tables() in main.py
    focus: Mapped[str] = mapped_column(String(12))
    day: Mapped[date] = mapped_column(Date)


# ---------------------------------------------------------------------------
# The phone app (Android now, iPhone later). See phone.py and health_sync.py.
# ---------------------------------------------------------------------------


class AppDevice(Base):
    """A phone with the app where someone turned notifications on. Web browsers stay in push_devices."""

    __tablename__ = "app_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    token: Mapped[str] = mapped_column(String(600))  # Firebase Cloud Messaging registration token
    platform: Mapped[str] = mapped_column(String(10), default="android")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SyncedWorkout(Base):
    """PRIVATE: a workout that came from the phone's health app (Health Connect), so it's only ever added once.

    workout_id is a plain number on purpose: when someone deletes the workout this row stays, so it never comes back.
    """

    __tablename__ = "synced_workouts"
    __table_args__ = (UniqueConstraint("user_id", "source_hash", name="uq_synced_workout"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_hash: Mapped[str] = mapped_column(String(64))
    workout_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    day: Mapped[date] = mapped_column(Date)
