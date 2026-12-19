"""Goal programs: what each goal asks you to do every day, plus guidance.

Each task:
  key    : stable id stored in the database
  label  : what the checkbox says
  hint   : a short helper line
  auto   : "water" (daily glass goal), "water15" (1 gallon = 15 glasses), "steps" (step goal),
           "move45" (45+ workout minutes logged): ticked for you from what you logged
  from_week : (pregnancy) only shown from this week on

Guidance is general, widely published advice (WHO, NHS, CDC, ICMR, ACOG). It is
not medical advice and the app says so on every screen.
"""
from datetime import date, timedelta
from typing import Optional

PROGRAMS = {
    "75hard": {
        "title": "75 Hard",
        "emoji": "🔥",
        "for": "any",
        "length": 75,
        "blurb": "75 days in a row of 5 daily rules. Miss one and you start again from Day 1.",
        "tasks": [
            {"key": "workout1", "label": "Workout 1: 45 minutes", "hint": "Any workout counts: gym, walk, yoga…", "auto": "move45"},
            {"key": "workout2", "label": "Workout 2: 45 minutes, outdoors", "hint": "Rain or shine, one has to be outside"},
            {"key": "diet", "label": "Followed my diet, no cheat meals, no alcohol", "hint": "Any diet you choose, followed strictly"},
            {"key": "water", "label": "Drank 1 gallon of water (15 glasses)", "hint": "About 3.8 litres", "auto": "water15"},
            {"key": "read", "label": "Read 10 pages of a non-fiction book", "hint": "Audiobooks don't count in the original rules"},
            {"key": "photo", "label": "Took a progress photo", "hint": "Keep it on your phone. We don't store it."},
        ],
        "info": [
            {"title": "The rules", "points": [
                "Two 45-minute workouts every day, one of them outdoors.",
                "Follow a diet of your choice. No cheat meals and no alcohol.",
                "Drink a gallon (about 3.8 L, 15 glasses) of water.",
                "Read 10 pages of a non-fiction book.",
                "Take a progress photo.",
                "Miss anything and you restart at Day 1.",
            ]},
            {"title": "Be kind to your body", "points": [
                "Two workouts a day is a lot. Make one of them light, like a walk or stretching.",
                "Sip water through the day instead of all at once.",
                "If you feel unwell, rest. If you have a health condition, check with your doctor first.",
            ]},
        ],
    },
    "ttc_female": {
        "title": "Getting ready for a baby",
        "emoji": "🌸",
        "for": "female",
        "blurb": "Daily habits to get your body ready for pregnancy, with a simple cycle tracker.",
        "tasks": [
            {"key": "folic", "label": "Took folic acid (400 mcg)", "hint": "Recommended daily for anyone who could get pregnant"},
            {"key": "meals", "label": "Ate greens, protein and fruit today", "hint": "Dal, paneer, eggs, leafy veg, seasonal fruit"},
            {"key": "move", "label": "30 minutes of activity", "hint": "Walking, yoga, dancing all count"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself from your glasses", "auto": "water"},
            {"key": "caffeine", "label": "Kept caffeine low (up to 2 cups of tea or coffee)", "hint": "Under 200 mg a day"},
            {"key": "no_alcohol", "label": "No alcohol or smoking", "hint": ""},
            {"key": "sleep", "label": "Slept 7–8 hours", "hint": ""},
        ],
        "info": [
            {"title": "Good to start now", "points": [
                "Folic acid (400 mcg a day) from before pregnancy until 12 weeks helps prevent problems in the baby's brain and spine.",
                "A check-up with your doctor before trying: ask about blood tests, vaccines, thyroid and any medicines you take.",
                "Aim for a healthy weight: both very low and high weight can make it harder to conceive.",
                "Stop smoking and alcohol. Keep caffeine under 200 mg a day.",
            ]},
            {"title": "About your fertile days", "points": [
                "You're most likely to conceive in the 5 days before ovulation and on the day itself.",
                "Ovulation is usually about 14 days before your next period, so it moves with your cycle length.",
                "Our dates are estimates. Ovulation kits or your doctor can be more exact.",
                "If you're under 35 and it hasn't happened after a year of trying (6 months if 35 or older), see a doctor. Many couples just need a little help.",
            ]},
        ],
    },
    "ttc_male": {
        "title": "Getting ready to be a dad",
        "emoji": "💪",
        "for": "male",
        "blurb": "Daily habits that help sperm health while you and your partner try for a baby.",
        "tasks": [
            {"key": "move", "label": "30 minutes of activity", "hint": "Regular exercise helps, extreme training doesn't"},
            {"key": "meals", "label": "Ate fruit, veg, nuts or seeds", "hint": "Zinc and folate: pumpkin seeds, dal, leafy veg"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself from your glasses", "auto": "water"},
            {"key": "no_smoke", "label": "No smoking or tobacco", "hint": ""},
            {"key": "alcohol", "label": "No alcohol (or very little)", "hint": ""},
            {"key": "cool", "label": "Kept things cool down there", "hint": "No laptop on lap, no hot tubs, loose underwear"},
            {"key": "sleep", "label": "Slept 7–8 hours", "hint": ""},
        ],
        "info": [
            {"title": "Why it matters", "points": [
                "Sperm take about 2–3 months to grow, so habits you start today help in a few months.",
                "Smoking, heavy drinking, high heat and being very overweight can lower sperm health.",
                "Talk to a doctor about any medicines, supplements or steroids you take.",
                "If there's no pregnancy after a year of trying, both partners should get checked. It's very common.",
            ]},
        ],
    },
    "pregnancy": {
        "title": "My pregnancy",
        "emoji": "🤰",
        "for": "female",
        "blurb": "Track your weeks, your baby's growth and your daily care, with gentle guidance for each stage.",
        "tasks": [
            {"key": "tablets", "label": "Took my pregnancy tablets as my doctor advised", "hint": "Folic acid, iron, calcium: whatever you were prescribed"},
            {"key": "meals", "label": "Ate protein, greens and dairy today", "hint": "Dal, paneer, curd, eggs (well cooked), leafy veg"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself from your glasses", "auto": "water"},
            {"key": "move", "label": "Gentle activity my doctor is happy with", "hint": "A walk or pregnancy yoga"},
            {"key": "rest", "label": "Rested and slept well", "hint": "From 28 weeks, sleep on your side"},
            {"key": "kicks", "label": "Baby's movements felt normal today", "hint": "If they slow down or change, call your doctor straight away", "from_week": 24},
        ],
        "info": [],  # filled per trimester below
        "log_weight": True,
    },
    "strength": {
        "title": "Get stronger",
        "emoji": "🏋️",
        "for": "any",
        "blurb": "Build strength step by step with workouts, protein and rest.",
        "tasks": [
            {"key": "train", "label": "Strength workout (or a planned rest day)", "hint": "Squats, push-ups, weights: rest days help muscles grow"},
            {"key": "protein", "label": "Protein in every meal", "hint": "Dal, paneer, curd, eggs, chicken, soya"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself", "auto": "water"},
            {"key": "steps", "label": "Hit my step goal", "hint": "Ticks itself from your steps", "auto": "steps"},
            {"key": "sleep", "label": "Slept 7–8 hours", "hint": "Muscles grow while you sleep"},
        ],
        "info": [{"title": "Tips", "points": [
            "Train each muscle group 2–3 times a week and add a little more each week.",
            "Good form first, heavier weights later.",
            "Aim for some protein at every meal rather than one huge serving.",
        ]}],
    },
    "fit": {
        "title": "Get fit and active",
        "emoji": "🌿",
        "for": "any",
        "blurb": "Not a fitness freak? Small daily habits that add up.",
        "tasks": [
            {"key": "move", "label": "Moved for 30 minutes", "hint": "Walk, dance, play, clean the house: it all counts"},
            {"key": "steps", "label": "Hit my step goal", "hint": "Ticks itself from your steps", "auto": "steps"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself", "auto": "water"},
            {"key": "veg", "label": "Vegetables in 2 meals", "hint": ""},
            {"key": "no_sugar", "label": "No sugary drinks", "hint": "Chaas, nimbu pani without sugar, coconut water are great"},
        ],
        "info": [{"title": "Tips", "points": [
            "Adults do best with 150 minutes of activity a week: that's 30 minutes, 5 days.",
            "Take the stairs, walk after meals, stand up every hour.",
            "Pick things you enjoy so you keep doing them.",
        ]}],
    },
    "lose": {
        "title": "Lose weight steadily",
        "emoji": "⚖️",
        "for": "any",
        "blurb": "Slow and steady: about half a kilo a week, without crash diets.",
        "tasks": [
            {"key": "log", "label": "Logged everything I ate", "hint": "In the Health tab: type, speak or snap"},
            {"key": "portion", "label": "Stayed close to my calorie guide", "hint": "Smaller portions, not skipped meals"},
            {"key": "steps", "label": "Hit my step goal", "hint": "Ticks itself", "auto": "steps"},
            {"key": "water", "label": "Reached my water goal", "hint": "Ticks itself", "auto": "water"},
            {"key": "no_late", "label": "No snacking after dinner", "hint": ""},
        ],
        "info": [{"title": "Tips", "points": [
            "Fill half your plate with vegetables, a quarter with protein, a quarter with roti or rice.",
            "Don't skip meals: it usually leads to overeating later.",
            "Weigh yourself once a week at the same time, not every day.",
        ]}],
    },
    "custom": {
        "title": "My own goal",
        "emoji": "⭐",
        "for": "any",
        "blurb": "Tell the coach your goal and it makes a daily checklist for you. Edit it any time.",
        "tasks": [],  # comes from the goal's own settings
        "info": [],
    },
}

# ---------- pregnancy ----------

BABY_SIZE = {
    4: "a poppy seed", 5: "a sesame seed", 6: "a lentil (masoor dal)", 7: "a blueberry", 8: "a rajma bean",
    9: "a grape", 10: "a strawberry", 11: "a fig", 12: "a lime", 13: "a lemon", 14: "a peach",
    15: "an apple", 16: "an avocado", 17: "a pomegranate", 18: "a sweet potato", 19: "a mango",
    20: "a banana", 21: "a carrot", 22: "a small papaya", 23: "a big mango", 24: "a corn cob",
    25: "a cauliflower", 26: "a lettuce", 27: "a cabbage", 28: "a brinjal (baingan)", 29: "a butternut squash",
    30: "a big cabbage", 31: "a coconut", 32: "a bottle gourd (lauki)", 33: "a pineapple", 34: "a melon",
    35: "a honeydew melon", 36: "a big papaya", 37: "a winter melon", 38: "a pumpkin", 39: "a small watermelon",
    40: "a watermelon",
}

TRIMESTER_INFO = {
    1: [
        {"title": "Weeks 1–13: early days", "points": [
            "Keep taking folic acid (400 mcg) until 12 weeks.",
            "Book your first check-up early: blood tests, blood pressure, and your first scan.",
            "Feeling sick? Small, frequent meals, dry toast or crackers, ginger, and sips of water help.",
            "Tiredness is normal. Rest when you can.",
        ]},
    ],
    2: [
        {"title": "Weeks 14–27: the middle stretch", "points": [
            "Your energy often comes back. Gentle walks and pregnancy yoga are great if your doctor agrees.",
            "Take iron and calcium tablets as prescribed: they support your blood and the baby's bones.",
            "The detailed anomaly scan is usually around 18–20 weeks.",
            "You may feel the first flutters of movement between 16 and 24 weeks.",
            "You need only a little more food now: about one extra small meal a day (around 350 kcal).",
        ]},
    ],
    3: [
        {"title": "Weeks 28–40: nearly there", "points": [
            "Get to know your baby's pattern of movements. If they slow down or change, call your doctor or hospital straight away. Don't wait until the next day.",
            "Sleep on your side from 28 weeks.",
            "Pack your hospital bag by about 36 weeks and talk to your doctor about your birth plan.",
            "Keep eating well and drinking water: swelling of the feet is common, but sudden swelling is not.",
        ]},
    ],
}

PREGNANCY_ALWAYS = [
    {"title": "Eat more of", "points": [
        "Protein: dal, chana, rajma, paneer, curd, milk, well-cooked eggs, chicken or fish.",
        "Iron: green leafy vegetables, beans, dates, jaggery, with lemon or amla to help absorb it.",
        "Calcium: milk, curd, paneer, ragi, sesame (til).",
        "Folate: leafy greens, oranges, beans, sprouts.",
        "Use iodised salt, and eat a rainbow of fruit and vegetables, washed well.",
    ]},
    {"title": "Avoid", "points": [
        "Alcohol and smoking: no safe amount.",
        "Raw or undercooked eggs, meat and fish.",
        "Unpasteurised milk and paneer of unknown origin.",
        "High-mercury fish such as shark, swordfish and king mackerel.",
        "More than 200 mg caffeine a day (about 2 cups of coffee or 3–4 cups of tea).",
        "Unripe or semi-ripe papaya, and any herbal remedy your doctor hasn't okayed.",
    ]},
    {"title": "Call your doctor straight away if", "points": [
        "You have bleeding, fluid leaking, or strong tummy pain.",
        "You have a bad headache, blurred vision, or sudden swelling of your face, hands or feet.",
        "Your baby is moving less than usual, or you have a fever.",
    ]},
]


def pregnancy_status(lmp: date, today: date) -> dict:
    days = (today - lmp).days
    week = max(0, days // 7)
    due = lmp + timedelta(days=280)
    trimester = 1 if week < 14 else 2 if week < 28 else 3
    return {
        "week": week, "day": days % 7 if days >= 0 else 0, "trimester": trimester,
        "due_date": due.isoformat(), "days_to_go": max(0, (due - today).days),
        "baby_size": BABY_SIZE.get(min(max(week, 4), 40)) if week >= 4 else None,
        "progress": max(0, min(100, round(days / 280 * 100))),
    }


def cycle_status(last_period: date, cycle_days: int, today: date) -> dict:
    cycle_days = max(21, min(cycle_days or 28, 40))
    start = last_period
    while start + timedelta(days=cycle_days) <= today:  # roll forward to the current cycle
        start += timedelta(days=cycle_days)
    next_period = start + timedelta(days=cycle_days)
    ovulation = next_period - timedelta(days=14)
    fertile_from, fertile_to = ovulation - timedelta(days=5), ovulation + timedelta(days=1)
    return {
        "cycle_day": (today - start).days + 1, "next_period": next_period.isoformat(),
        "ovulation": ovulation.isoformat(), "fertile_from": fertile_from.isoformat(),
        "fertile_to": fertile_to.isoformat(), "fertile_now": fertile_from <= today <= fertile_to,
        "cycle_days": cycle_days,
    }


def tasks_for(program: str, custom_tasks: Optional[list], week: Optional[int] = None) -> list:
    if program == "custom":
        return [{"key": t["key"], "label": t["label"], "hint": t.get("hint", "")} for t in (custom_tasks or [])]
    tasks = PROGRAMS[program]["tasks"]
    if week is not None:
        tasks = [t for t in tasks if week >= t.get("from_week", 0)]
    return tasks


def info_for(program: str, status: Optional[dict]) -> list:
    if program == "pregnancy":
        tri = (status or {}).get("trimester", 1)
        return TRIMESTER_INFO[tri] + PREGNANCY_ALWAYS
    return PROGRAMS[program]["info"]
