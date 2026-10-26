"""
Reference data for the rule-based plan engine. Gyms can't edit these yet; coaches edit the generated
plan instead. Food values are typical approximations for home-style Indian portions.
"""

# ---------------------------------------------------------------- health questions

CONDITIONS = {
    "high_bp": "High blood pressure",
    "diabetes": "Diabetes",
    "heart": "Heart condition",
    "asthma": "Asthma",
    "thyroid": "Thyroid condition",
    "pcos": "PCOS / PCOD",
    "pregnant": "Pregnant or recently gave birth",
    "surgery": "Surgery in the last 6 months",
}

PAINS = {
    "knee": "Knee",
    "lower_back": "Lower back",
    "shoulder": "Shoulder",
    "wrist": "Wrist or elbow",
    "neck": "Neck",
    "hip": "Hip",
}

# ---------------------------------------------------------------- exercises
# pattern -> list of (name, main muscle, equipment, level, avoid-if-pain tags)

EXERCISES = {
    "squat": [
        ("Leg Press", "quads", "machine", 1, {"lower_back"}),
        ("Goblet Squat", "quads", "dumbbell", 1, {"knee", "lower_back"}),
        ("Hack Squat", "quads", "machine", 2, {"knee"}),
        ("Barbell Back Squat", "quads", "barbell", 3, {"knee", "lower_back", "shoulder"}),
    ],
    "hinge": [
        ("Romanian Deadlift (DB)", "hamstrings", "dumbbell", 1, {"lower_back"}),
        ("Hip Thrust", "glutes", "barbell", 1, {"hip"}),
        ("Cable Pull-through", "glutes", "cable", 1, set()),
        ("Barbell Romanian Deadlift", "hamstrings", "barbell", 2, {"lower_back"}),
    ],
    "lunge": [
        ("DB Reverse Lunge", "quads", "dumbbell", 1, {"knee", "hip"}),
        ("Step-up", "glutes", "dumbbell", 1, {"knee"}),
        ("Bulgarian Split Squat", "quads", "dumbbell", 2, {"knee", "hip"}),
    ],
    "h_push": [
        ("Incline Machine Press", "chest", "machine", 1, {"shoulder"}),
        ("Flat DB Press", "chest", "dumbbell", 1, {"shoulder", "wrist"}),
        ("Push-up", "chest", "bodyweight", 1, {"wrist", "shoulder"}),
        ("Barbell Bench Press", "chest", "barbell", 2, {"shoulder", "wrist"}),
    ],
    "v_push": [
        ("Machine Shoulder Press", "front delts", "machine", 1, {"shoulder", "neck"}),
        ("Seated DB Shoulder Press", "front delts", "dumbbell", 1, {"shoulder", "neck"}),
        ("Landmine Press", "front delts", "barbell", 2, {"wrist"}),
    ],
    "h_pull": [
        ("Seated Cable Row", "mid back", "cable", 1, set()),
        ("Chest-Supported DB Row", "mid back", "dumbbell", 1, set()),
        ("One-arm DB Row", "lats", "dumbbell", 1, {"lower_back"}),
        ("Barbell Row", "mid back", "barbell", 2, {"lower_back"}),
    ],
    "v_pull": [
        ("Lat Pulldown", "lats", "cable", 1, {"shoulder"}),
        ("Neutral-grip Pulldown", "lats", "cable", 1, set()),
        ("Assisted Pull-up", "lats", "machine", 2, {"shoulder", "wrist"}),
    ],
    "quad_iso": [("Leg Extension", "quads", "machine", 1, {"knee"}), ("Wall Sit", "quads", "bodyweight", 1, {"knee"})],
    "ham_iso": [("Seated Leg Curl", "hamstrings", "machine", 1, set()), ("Lying Leg Curl", "hamstrings", "machine", 1, {"lower_back"})],
    "calves": [("Seated Calf Raise", "calves", "machine", 1, set()), ("Standing Calf Raise", "calves", "machine", 1, {"lower_back"})],
    "chest_iso": [("Cable Fly", "chest", "cable", 1, {"shoulder"}), ("Pec Deck", "chest", "machine", 1, {"shoulder"})],
    "side_delt": [("DB Lateral Raise", "side delts", "dumbbell", 1, {"shoulder", "neck"}), ("Cable Lateral Raise", "side delts", "cable", 1, {"neck"})],
    "rear_delt": [("Face Pull", "rear delts", "cable", 1, set()), ("Reverse Pec Deck", "rear delts", "machine", 1, set())],
    "biceps": [("DB Biceps Curl", "biceps", "dumbbell", 1, {"wrist"}), ("Cable Curl", "biceps", "cable", 1, {"wrist"}), ("Hammer Curl", "biceps", "dumbbell", 1, set())],
    "triceps": [("Cable Triceps Pushdown", "triceps", "cable", 1, {"wrist"}), ("Overhead Cable Triceps Extension", "triceps", "cable", 1, {"shoulder"})],
    "core": [("Dead Bug", "core", "bodyweight", 1, set()), ("Plank", "core", "bodyweight", 1, {"shoulder", "wrist"}), ("Pallof Press", "core", "cable", 1, set())],
}

# Patterns whose main lift is a compound movement (gets heavier rep ranges for strength goals).
COMPOUND = {"squat", "hinge", "lunge", "h_push", "v_push", "h_pull", "v_pull"}

DAY_TEMPLATES = {
    "Full body A": ["squat", "h_push", "h_pull", "hinge", "side_delt", "triceps", "calves"],
    "Full body B": ["hinge", "v_pull", "h_push", "lunge", "ham_iso", "biceps", "calves", "core"],
    "Full body C": ["squat", "v_push", "h_pull", "hinge", "chest_iso", "triceps", "ham_iso"],
    "Upper A": ["h_push", "h_pull", "v_push", "v_pull", "side_delt", "biceps", "triceps"],
    "Upper B": ["v_pull", "h_push", "h_pull", "chest_iso", "rear_delt", "triceps", "biceps"],
    "Lower A": ["squat", "hinge", "lunge", "ham_iso", "calves", "core"],
    "Lower B": ["hinge", "squat", "quad_iso", "ham_iso", "calves", "core"],
    "Push": ["h_push", "v_push", "chest_iso", "side_delt", "triceps", "core"],
    "Pull": ["v_pull", "h_pull", "rear_delt", "biceps", "ham_iso", "core"],
    "Legs": ["squat", "hinge", "lunge", "quad_iso", "ham_iso", "calves"],
}

SPLITS = {
    2: ("full body", ["Full body A", "Full body B"]),
    3: ("full body", ["Full body A", "Full body B", "Full body C"]),
    4: ("upper / lower", ["Upper A", "Lower A", "Upper B", "Lower B"]),
    5: ("push / pull / legs + upper / lower", ["Push", "Pull", "Legs", "Upper A", "Lower B"]),
    6: ("push / pull / legs", ["Push", "Pull", "Legs", "Push", "Pull", "Legs"]),
}

# ---------------------------------------------------------------- food
# key -> (amount label, name, kcal, protein, carbs, fat, role, step)
# role: 'protein' items are scaled to reach the protein target, 'carb' items to reach calories.
# step: the smallest sensible change in amount (e.g. half a cup, one roti).

FOODS = {
    "roti": ("", "roti (medium, no ghee)", 85, 3.0, 17, 0.5, "carb", 1),
    "rice": ("cup", "cooked rice", 205, 4.3, 45, 0.4, "carb", 0.5),
    "dal": ("katori", "dal", 120, 7.0, 18, 2.5, "fixed", 1),
    "paneer": ("x 50 g", "paneer", 132, 9.0, 2, 10, "protein", 0.5),
    "curd": ("cup (200 g)", "curd", 120, 7.0, 9, 6, "protein", 0.5),
    "milk": ("glass (250 ml)", "toned milk", 145, 8.0, 12, 7.5, "fixed", 0.5),
    "egg": ("", "whole egg", 75, 6.3, 0.5, 5, "protein", 1),
    "egg_white": ("", "egg white", 17, 3.6, 0.2, 0, "protein", 1),
    "chicken": ("x 100 g", "chicken breast (cooked)", 165, 31.0, 0, 3.6, "protein", 0.5),
    "fish": ("x 100 g", "fish curry, fish only (cooked)", 130, 22.0, 0, 4.5, "protein", 0.5),
    "oats": ("x 40 g", "oats", 150, 5.3, 27, 2.7, "carb", 0.5),
    "banana": ("", "banana", 105, 1.3, 27, 0.4, "carb", 1),
    "fruit": ("", "apple, guava or orange", 80, 1.0, 20, 0.3, "carb", 1),
    "poha": ("plate", "poha", 250, 5.0, 45, 6, "carb", 0.5),
    "idli": ("", "idli", 60, 2.0, 12, 0.4, "carb", 1),
    "sambar": ("katori", "sambar", 90, 4.0, 13, 2.5, "fixed", 1),
    "besan_chilla": ("", "besan chilla", 120, 6.0, 13, 5, "protein", 1),
    "moong_chilla": ("", "moong dal chilla", 110, 7.0, 14, 3, "protein", 1),
    "soya": ("x 30 g (dry)", "soya chunks", 104, 15.6, 10, 0.2, "protein", 0.5),
    "tofu": ("x 100 g", "tofu", 145, 16.0, 3, 8, "protein", 0.5),
    "chole": ("katori", "chole or rajma", 150, 7.0, 22, 4, "fixed", 1),
    "sabzi": ("katori", "vegetable sabzi", 90, 2.0, 10, 5, "fixed", 1),
    "sabzi_jain": ("katori", "sabzi (no onion, garlic or root veg)", 90, 2.0, 10, 5, "fixed", 1),
    "salad": ("bowl", "cucumber-tomato salad", 40, 1.5, 8, 0.2, "fixed", 1),
    "peanuts": ("x 20 g", "roasted peanuts", 115, 5.0, 3, 10, "fixed", 1),
    "sprouts": ("cup", "moong sprouts chaat", 110, 7.0, 18, 1, "protein", 0.5),
    "soy_milk": ("glass (250 ml)", "soy milk", 100, 8.0, 6, 4, "protein", 0.5),
    "buttermilk": ("glass", "buttermilk", 40, 2.0, 5, 1, "fixed", 1),
    "upma": ("plate", "vegetable upma", 230, 6.0, 35, 7, "carb", 0.5),
    "makhana": ("x 25 g", "roasted makhana", 90, 2.4, 19, 0.3, "carb", 1),
}

DIET_LABELS = {
    "veg": "Vegetarian",
    "eggetarian": "Vegetarian + eggs",
    "non_veg": "Non-vegetarian",
    "jain": "Jain",
    "vegan": "Vegan",
}

# diet -> meals -> [(food key, base amount)]
MEAL_TEMPLATES = {
    "veg": [
        ("Breakfast", [("moong_chilla", 2), ("curd", 1)]),
        ("Lunch", [("roti", 2), ("dal", 1), ("sabzi", 1), ("salad", 1)]),
        ("Evening snack", [("sprouts", 1), ("buttermilk", 1)]),
        ("Dinner", [("roti", 2), ("soya", 1), ("paneer", 1), ("salad", 1)]),
    ],
    "eggetarian": [
        ("Breakfast", [("egg", 2), ("egg_white", 2), ("roti", 1), ("fruit", 1)]),
        ("Lunch", [("roti", 2), ("rice", 0.5), ("dal", 1), ("sabzi", 1), ("salad", 1)]),
        ("Evening snack", [("curd", 1), ("makhana", 1)]),
        ("Dinner", [("roti", 2), ("paneer", 2), ("sabzi", 1)]),
    ],
    "non_veg": [
        ("Breakfast", [("egg", 2), ("egg_white", 2), ("oats", 1), ("banana", 1)]),
        ("Lunch", [("rice", 1), ("chicken", 1.5), ("dal", 1), ("salad", 1)]),
        ("Evening snack", [("curd", 1), ("fruit", 1)]),
        ("Dinner", [("roti", 2), ("fish", 1.5), ("sabzi", 1)]),
    ],
    "jain": [
        ("Breakfast", [("moong_chilla", 2), ("curd", 1)]),
        ("Lunch", [("roti", 2), ("rice", 0.5), ("dal", 1), ("sabzi_jain", 1)]),
        ("Evening snack", [("makhana", 1), ("fruit", 1), ("buttermilk", 1)]),
        ("Dinner (before sunset if you follow chauvihar)", [("roti", 2), ("paneer", 2), ("sabzi_jain", 1)]),
    ],
    "vegan": [
        ("Breakfast", [("poha", 1), ("soy_milk", 1)]),
        ("Lunch", [("roti", 2), ("rice", 0.5), ("chole", 1), ("sabzi", 1), ("salad", 1)]),
        ("Evening snack", [("peanuts", 1), ("fruit", 1)]),
        ("Dinner", [("roti", 2), ("tofu", 1.5), ("soya", 1), ("sabzi", 1)]),
    ],
}

GOAL_LABELS = {
    "lose_fat": "Lose fat",
    "build_muscle": "Build muscle",
    "get_stronger": "Get stronger",
    "stay_fit": "Stay fit",
}
