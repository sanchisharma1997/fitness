"""Every workout people can log, in groups.

Each one: key, name, icon (Material Design Icons), what detail fits it, and which of the app's ten original
types it belongs to. Keys are stored in the database, so never change or remove one: add new ones instead.
The ten original types are all still here as plain choices ("Gym", "Any sport"...).

detail:
  minutes   how long and how hard, nothing more
  strength  exercises with sets, reps and weight
  cardio    distance and intervals (the app works out the pace)
  count     one number, with its own label (balls faced, rounds...)
"""
from typing import Dict, NamedTuple, Optional


class Kind(NamedTuple):
    key: str
    name: str
    icon: str
    detail: str
    base: str  # walk, run, yoga, gym, home, outdoor, cycle, swim, sport or dance
    count: Optional[str] = None  # label, when detail is "count"


GROUPS = [
    ("strength", "Strength", "🏋️", [
        Kind("gym", "Gym", "dumbbell", "strength", "gym"),
        Kind("upper_body", "Upper body", "arm-flex", "strength", "gym"),
        Kind("lower_body", "Legs & glutes", "human-handsdown", "strength", "gym"),
        Kind("full_body", "Full body", "weight-lifter", "strength", "gym"),
        Kind("powerlifting", "Squat, bench & deadlift", "weight", "strength", "gym"),
        Kind("olympic", "Olympic lifting", "weight-lifter", "strength", "gym"),
        Kind("kettlebell", "Kettlebells", "kettlebell", "strength", "gym"),
        Kind("calisthenics", "Bodyweight strength", "gymnastics", "strength", "gym"),
        Kind("core", "Core", "human-male-height", "strength", "gym"),
    ]),
    ("cardio", "Running & cardio", "🏃", [
        Kind("walk", "Walk", "walk", "cardio", "walk"),
        Kind("brisk_walk", "Brisk walk", "walk", "cardio", "walk"),
        Kind("run", "Easy run", "run", "cardio", "run"),
        Kind("tempo_run", "Tempo run", "run-fast", "cardio", "run"),
        Kind("intervals", "Running intervals", "timer-outline", "cardio", "run"),
        Kind("long_run", "Long run", "map-marker-distance", "cardio", "run"),
        Kind("treadmill", "Treadmill", "run", "cardio", "run"),
        Kind("cycle", "Cycling", "bike", "cardio", "cycle"),
        Kind("spin", "Indoor bike", "bike-fast", "cardio", "cycle"),
        Kind("swim", "Swimming", "swim", "cardio", "swim"),
        Kind("rowing", "Rowing", "rowing", "cardio", "gym"),
        Kind("elliptical", "Cross trainer", "ski-cross-country", "minutes", "gym"),
        Kind("stairs", "Stair climbing", "stairs-up", "minutes", "outdoor"),
    ]),
    ("hiit", "HIIT & conditioning", "⚡", [
        Kind("hiit", "HIIT", "lightning-bolt", "count", "gym", "Rounds"),
        Kind("circuit", "Circuit training", "sync", "count", "gym", "Rounds"),
        Kind("crossfit", "Cross-training", "fire", "count", "gym", "Rounds"),
        Kind("skipping", "Skipping rope", "jump-rope", "count", "home", "Skips"),
        Kind("boxing", "Boxing", "boxing-glove", "count", "sport", "Rounds"),
        Kind("sprints", "Sprints", "run-fast", "cardio", "run"),
        Kind("plyometrics", "Jumps & power", "arrow-up-bold", "minutes", "gym"),
        Kind("agility", "Speed & agility", "traffic-cone", "minutes", "sport"),
    ]),
    ("cricket", "Cricket", "🏏", [
        Kind("cricket_match", "Cricket match", "cricket", "minutes", "sport"),
        Kind("cricket_batting", "Batting practice", "cricket", "count", "sport", "Balls faced"),
        Kind("cricket_pace", "Fast bowling", "speedometer", "count", "sport", "Balls bowled"),
        Kind("cricket_spin", "Spin bowling", "rotate-right", "count", "sport", "Balls bowled"),
        Kind("cricket_fielding", "Fielding & throwing", "hand-back-right", "minutes", "sport"),
        Kind("cricket_catching", "Catching", "hand-clap", "count", "sport", "Catches"),
        Kind("cricket_keeping", "Wicketkeeping", "hand-back-left", "minutes", "sport"),
        Kind("cricket_running", "Running between wickets", "run-fast", "count", "sport", "Runs"),
        Kind("cricket_fitness", "Cricket fitness drills", "whistle", "minutes", "sport"),
    ]),
    ("sports", "Other sports", "⚽", [
        Kind("sport", "Any sport", "trophy", "minutes", "sport"),
        Kind("badminton", "Badminton", "badminton", "minutes", "sport"),
        Kind("football", "Football", "soccer", "minutes", "sport"),
        Kind("tennis", "Tennis", "tennis", "minutes", "sport"),
        Kind("table_tennis", "Table tennis", "table-tennis", "minutes", "sport"),
        Kind("basketball", "Basketball", "basketball", "minutes", "sport"),
        Kind("volleyball", "Volleyball", "volleyball", "minutes", "sport"),
        Kind("hockey", "Hockey", "hockey-sticks", "minutes", "sport"),
        Kind("kabaddi", "Kabaddi", "kabaddi", "minutes", "sport"),
        Kind("squash", "Squash & padel", "racquetball", "minutes", "sport"),
        Kind("martial_arts", "Martial arts", "karate", "minutes", "sport"),
    ]),
    ("mobility", "Yoga & recovery", "🧘", [
        Kind("yoga", "Yoga", "yoga", "minutes", "yoga"),
        Kind("surya_namaskar", "Surya namaskar", "white-balance-sunny", "count", "yoga", "Rounds"),
        Kind("power_yoga", "Power yoga", "yoga", "minutes", "yoga"),
        Kind("pilates", "Pilates", "gymnastics", "minutes", "yoga"),
        Kind("stretching", "Stretching", "human-handsup", "minutes", "yoga"),
        Kind("mobility", "Mobility & foam rolling", "human-greeting-variant", "minutes", "yoga"),
        Kind("breathing", "Breathing & pranayama", "meditation", "minutes", "yoga"),
        Kind("rehab", "Physio exercises", "medical-bag", "minutes", "yoga"),
    ]),
    ("home", "At home", "🏠", [
        Kind("home", "Home workout", "home", "minutes", "home"),
        Kind("home_strength", "Home strength", "arm-flex", "strength", "home"),
        Kind("chair", "Chair exercises", "seat", "minutes", "home"),
        Kind("housework", "Active housework", "broom", "minutes", "home"),
        Kind("kids_play", "Active play with kids", "human-male-child", "minutes", "home"),
    ]),
    ("outdoors", "Dance & outdoors", "🌳", [
        Kind("dance", "Dance", "human-female-dance", "minutes", "dance"),
        Kind("zumba", "Zumba & aerobics", "music", "minutes", "dance"),
        Kind("bhangra", "Bhangra & garba", "human-female-dance", "minutes", "dance"),
        Kind("outdoor", "Outdoor workout", "pine-tree", "minutes", "outdoor"),
        Kind("hiking", "Hiking & trekking", "hiking", "cardio", "outdoor"),
        Kind("skating", "Skating", "roller-skate", "minutes", "outdoor"),
        Kind("gardening", "Gardening", "shovel", "minutes", "outdoor"),
    ]),
]

KINDS: Dict[str, Kind] = {k.key: k for _, _, _, kinds in GROUPS for k in kinds}

# Suggestions when typing an exercise. People can also type their own.
EXERCISES = [
    "Back squat", "Front squat", "Goblet squat", "Leg press", "Lunges", "Bulgarian split squat", "Deadlift",
    "Romanian deadlift", "Hip thrust", "Leg curl", "Leg extension", "Calf raise", "Bench press", "Incline press",
    "Dumbbell press", "Push-ups", "Dips", "Overhead press", "Lateral raise", "Pull-ups", "Lat pulldown",
    "Barbell row", "Dumbbell row", "Face pull", "Biceps curl", "Triceps pushdown", "Kettlebell swing",
    "Clean and jerk", "Snatch", "Crunches", "Hanging leg raise", "Russian twist",
]


def library_out() -> list:
    return [{"key": g, "name": name, "emoji": emoji,
             "kinds": [{"key": k.key, "name": k.name, "icon": "mdi-" + k.icon, "detail": k.detail, "count": k.count}
                       for k in kinds]} for g, name, emoji, kinds in GROUPS]
