"""Water-fact flashcards: a question on the front, the answer on the back.

Kept to well-established facts (sources: US Geological Survey, US National
Academies of Sciences, NHS). Shown in the app and in reminder emails.
"""

FACTS = [
    {"q": "How much of an adult's body is water?",
     "a": "Roughly 60%. Your body is more water than anything else."},
    {"q": "How watery is your brain?",
     "a": "About 73% of your brain and heart is water."},
    {"q": "Which organ is one of the wettest?",
     "a": "Your lungs: they're about 83% water."},
    {"q": "How much total water do adults need a day?",
     "a": "About 2.7 L for women and 3.7 L for men, from all drinks and food (US National Academies)."},
    {"q": "Does food count toward your water?",
     "a": "Yes! Food gives you around 20% of your daily water."},
    {"q": "Which snacks are over 90% water?",
     "a": "Cucumber, watermelon, tomatoes, strawberries and lettuce."},
    {"q": "Do herbal teas count toward your goal?",
     "a": "Yes. Ginger, chamomile, peppermint and other herbal teas all hydrate you."},
    {"q": "Does a cup of tea or coffee dehydrate you?",
     "a": "Not in normal amounts. Moderate tea and coffee still add to your fluids."},
    {"q": "What's an easy way to check if you're drinking enough?",
     "a": "Look at your pee: pale straw-coloured is the goal. Dark yellow means drink up."},
    {"q": "How does water keep you cool?",
     "a": "Sweat! As it evaporates from your skin it carries heat away."},
    {"q": "How much fluid do your kidneys filter each day?",
     "a": "About 180 litres. Most of it is reabsorbed, and the rest leaves as urine."},
    {"q": "Can even mild dehydration affect you?",
     "a": "Yes. Losing just 1–2% of your body weight in water can make it harder to focus and leave you tired."},
    {"q": "Do you lose water when you breathe?",
     "a": "Yes. You breathe out water vapour all day, which is why you see your breath on cold days."},
    {"q": "When do you need extra water?",
     "a": "In hot weather, when you exercise, when you're unwell with a fever, and when breastfeeding."},
    {"q": "Why should older adults keep an eye on water?",
     "a": "The feeling of thirst gets weaker with age, so it's easier to drink too little."},
    {"q": "Is there such a thing as too much water?",
     "a": "Yes, drinking huge amounts very fast can upset your body's salt balance. Spread your glasses through the day."},
    {"q": "How watery is a newborn baby?",
     "a": "Around 75% water, more than adults."},
    {"q": "What's a simple trick to drink more?",
     "a": "Tie a glass to a habit: one when you wake, one before each meal, one after a walk."},
    {"q": "How many litres is your 10-glass goal?",
     "a": "10 glasses × 250 ml = 2.5 litres."},
    {"q": "Can a glass of water help before a meal?",
     "a": "It may help you feel fuller, and it's an easy moment to remember a glass."},
]


def fact_for(index: int) -> dict:
    return FACTS[index % len(FACTS)]
