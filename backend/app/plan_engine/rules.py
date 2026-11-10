"""
Rule-based plan engine.

- Calories: Mifflin-St Jeor BMR x activity factor from training days, adjusted for the goal, never
  below BMR (and never below 1200 kcal for women / 1500 for men).
- Protein: g per kg (goal dependent); for BMI above 27 it uses the weight at BMI 25, which avoids
  oversized targets. Fat: 25% of calories. Carbs: the rest.
- Training: a split chosen from days per week; each slot picks an exercise suited to the member's
  experience that doesn't load a joint they report pain in.
- Any health condition or pain sends the plan to a coach for review instead of straight to the member.
"""
from __future__ import annotations

import math

from .library import (
    COMPOUND, CONDITIONS, DAY_TEMPLATES, DIET_LABELS, EXERCISES, FOODS, GOAL_LABELS, MEAL_TEMPLATES, PAINS, SPLITS,
)

ENGINE_NAME = "rules-v1"
LEVEL = {"beginner": 1, "intermediate": 2, "advanced": 3}
DISCLAIMER = ("General fitness guidance, not medical advice. If you have a health condition, are pregnant, "
              "or feel pain or dizziness while training, stop and check with a doctor.")


def bmr(p: dict) -> float:
    base = 10 * float(p["weight_kg"]) + 6.25 * float(p["height_cm"]) - 5 * int(p["age"])
    return base + (5 if p["sex"] == "male" else -161)


def targets(p: dict) -> dict:
    b = bmr(p)
    activity = 1.2 + 0.05 * int(p["days_per_week"])
    tdee = b * activity
    factor = {"lose_fat": 0.80, "build_muscle": 1.08, "get_stronger": 1.05, "stay_fit": 1.0}[p["goal"]]
    floor = max(b, 1200 if p["sex"] == "female" else 1500)
    kcal = max(tdee * factor, floor)
    kcal = int(round(kcal / 5) * 5)

    h_m = float(p["height_cm"]) / 100
    weight = float(p["weight_kg"])
    bmi = weight / (h_m * h_m)
    ref_weight = min(weight, 25 * h_m * h_m) if bmi > 27 else weight
    per_kg = {"lose_fat": 1.8, "build_muscle": 1.8, "get_stronger": 1.7, "stay_fit": 1.4}[p["goal"]]
    protein = int(round(ref_weight * per_kg))
    fat = int(round(kcal * 0.25 / 9))
    carbs = max(0, int(round((kcal - protein * 4 - fat * 9) / 4)))
    return {
        "calories": kcal,
        "bmr": int(round(b)),
        "tdee": int(round(tdee)),
        "protein_g": protein,
        "protein_range_g": [int(round(ref_weight * 1.6)), int(round(ref_weight * 2.2))],
        "fat_g": fat,
        "carbs_g": carbs,
        "bmi": round(bmi, 1),
        "note": (f"Calories {kcal} kcal (BMR {int(round(b))}, maintenance about {int(round(tdee))}). "
                 f"Protein {protein} g (range {int(round(ref_weight * 1.6))} to {int(round(ref_weight * 2.2))} g). "
                 f"Fat {fat} g (25% of calories). Carbs {carbs} g."),
    }


def _reps(goal: str, pattern: str) -> str:
    if goal == "get_stronger" and pattern in COMPOUND:
        return "4 to 6"
    if goal == "lose_fat" or goal == "stay_fit":
        return "10 to 15"
    return "8 to 12"


def _sets(experience: str, pattern: str, slot: int) -> int:
    lvl = LEVEL[experience]
    if pattern in COMPOUND and slot < 3:
        return {1: 3, 2: 4, 3: 4}[lvl]
    return {1: 2, 2: 3, 3: 3}[lvl]


def _pick(pattern: str, level: int, pains: set, variant: int, used: set):
    options = [e for e in EXERCISES[pattern] if e[3] <= level and not (e[4] & pains)]
    if not options:
        return None
    fresh = [e for e in options if e[0] not in used] or options
    return fresh[variant % len(fresh)]


def training(p: dict, cycle: int = 0) -> dict:
    days = int(p["days_per_week"])
    split_name, day_names = SPLITS[days]
    level = LEVEL[p["experience"]]
    pains = set(p.get("pains") or [])
    out, skipped = [], set()
    seen_titles: dict[str, int] = {}
    for i, name in enumerate(day_names):
        variant = seen_titles.get(name, 0)
        seen_titles[name] = variant + 1
        used: set = set()
        exercises = []
        for slot, pattern in enumerate(DAY_TEMPLATES[name]):
            ex = _pick(pattern, level, pains, variant + slot // 4 + cycle, used)
            if ex is None:
                skipped.add(pattern)
                continue
            used.add(ex[0])
            exercises.append({
                "name": ex[0], "muscle": ex[1], "equipment": ex[2],
                "sets": _sets(p["experience"], pattern, slot), "reps": _reps(p["goal"], pattern),
            })
        out.append({"title": f"Day {i + 1}: {name}", "exercises": exercises})

    cardio = {
        "lose_fat": "Walk 8,000 to 10,000 steps a day. Add 20 to 30 minutes of brisk walking or cycling after 2 sessions a week.",
        "build_muscle": "Keep cardio light: 2 sessions of 20 minutes a week for heart health.",
        "get_stronger": "Rest 2 to 3 minutes between heavy sets. Light cardio twice a week.",
        "stay_fit": "Add 2 sessions of 20 to 30 minutes of cardio or a sport you enjoy each week.",
    }[p["goal"]]
    note = (f"{_reps(p['goal'], 'squat')} reps per set on main lifts. Leave 1 to 3 reps in reserve. "
            f"Add weight when you hit the top of the range on every set. {cardio}")
    if pains:
        note += " Exercises that load the joints you mentioned were left out."
    return {"split_name": split_name, "days": out, "note": note, "skipped_patterns": sorted(skipped)}


# Countable foods (no unit) read naturally in the plural: "3 whole eggs", "2 rotis".
PLURALS = {
    "roti": "rotis (medium, no ghee)", "egg": "whole eggs", "egg_white": "egg whites", "banana": "bananas",
    "fruit": "apples, guavas or oranges", "idli": "idlis", "besan_chilla": "besan chillas", "moong_chilla": "moong dal chillas",
}


def _round_step(x: float, step: float) -> float:
    return max(step, round(x / step) * step)


def meals(p: dict, t: dict) -> dict:
    template = MEAL_TEMPLATES[p["diet"]]
    amounts = [[(k, float(a)) for k, a in items] for _, items in template]

    def sums(role: str, idx: int) -> float:
        return sum(FOODS[k][idx] * a for meal in amounts for k, a in meal if FOODS[k][6] == role)

    # Calories and protein are linear in two multipliers: mp for protein foods, mc for carb foods.
    #   kcal = Kp*mp + Kc*mc + Kf      prot = Pp*mp + Pc*mc + Pf
    # Solve for both targets, clamp to sensible portions, and let calories win when they conflict.
    Kp, Kc, Kf = sums("protein", 2), sums("carb", 2), sums("fixed", 2)
    Pp, Pc, Pf = sums("protein", 3), sums("carb", 3), sums("fixed", 3)
    K, P = t["calories"], t["protein_g"]
    det = Kp * Pc - Kc * Pp
    if abs(det) > 1e-6:
        mp = ((K - Kf) * Pc - Kc * (P - Pf)) / det
    else:
        mp = 1.0
    mp = max(0.5, min(2.5, mp))
    mc = (K - Kf - Kp * mp) / Kc if Kc else 1.0
    mc = max(0.3, min(2.5, mc))
    over = Kp * mp + Kc * mc + Kf - K * 1.05
    if over > 0 and Kp:
        mp = max(0.5, mp - over / Kp)
    amounts = [[(k, a * (mp if FOODS[k][6] == "protein" else mc if FOODS[k][6] == "carb" else 1)) for k, a in meal]
               for meal in amounts]

    # Round to real-world portions, then nudge one portion at a time until calories are within 5%.
    amounts = [[[k, _round_step(a, FOODS[k][7])] for k, a in meal] for meal in amounts]

    def total_kcal():
        return sum(FOODS[k][2] * a for meal in amounts for k, a in meal)

    for _ in range(30):
        diff = total_kcal() - K
        if abs(diff) <= K * 0.05:
            break
        if diff > 0:  # too much: remove a step from the biggest carb portion, else the biggest protein portion
            pool = [x for meal in amounts for x in meal if FOODS[x[0]][6] == "carb" and x[1] > FOODS[x[0]][7]]
            pool = pool or [x for meal in amounts for x in meal if FOODS[x[0]][6] == "protein" and x[1] > FOODS[x[0]][7]]
            if not pool:
                break
            target = max(pool, key=lambda x: FOODS[x[0]][2] * x[1])
            target[1] -= FOODS[target[0]][7]
        else:  # too little: add a step to the smallest carb portion
            pool = [x for meal in amounts for x in meal if FOODS[x[0]][6] == "carb"]
            if not pool:
                break
            target = min(pool, key=lambda x: FOODS[x[0]][2] * x[1])
            target[1] += FOODS[target[0]][7]

    out_meals, day_kcal, day_prot = [], 0.0, 0.0
    for (meal_name, _), meal in zip(template, amounts):
        items, mk, mp = [], 0.0, 0.0
        for k, a in meal:
            unit, name, kc, pr, *_rest, step = FOODS[k]
            mk += kc * a
            mp += pr * a
            qty = f"{a:g}"
            if not unit and a != 1:
                name = PLURALS.get(k, name)
            items.append({"key": k, "amount": f"{qty} {unit}".strip(), "name": name})
        out_meals.append({"name": meal_name, "items": items, "kcal": int(round(mk)), "protein_g": int(round(mp))})
        day_kcal += mk
        day_prot += mp

    gap = t["protein_g"] - day_prot
    note = f"These meals come to about {int(round(day_kcal))} kcal and {int(round(day_prot))} g protein."
    if gap > 10:
        extra = {
            "veg": "an extra cup of curd or 30 g of soya chunks",
            "eggetarian": "3 more egg whites or an extra cup of curd",
            "non_veg": "another 100 g of chicken or fish",
            "jain": "an extra cup of curd or 50 g of paneer",
            "vegan": "30 g more soya chunks or 100 g tofu",
        }[p["diet"]]
        note += f" You're about {int(round(gap))} g short of your protein target: add {extra}, or ask your coach about a protein supplement."
    note += " Swap foods freely within the same meal; amounts are approximate. Cook with 2 to 3 teaspoons of oil per meal."
    return {"diet_label": DIET_LABELS[p["diet"]], "meals": out_meals, "kcal": int(round(day_kcal)),
            "protein_g": int(round(day_prot)), "note": note}


def flags_for(p: dict) -> list[str]:
    flags = [f"Health: {CONDITIONS.get(c, c)}" for c in (p.get("conditions") or [])]
    flags += [f"Pain: {PAINS.get(x, x)}" for x in (p.get("pains") or [])]
    if int(p["age"]) < 18:
        flags.append("Under 18")
    if int(p["age"]) >= 60:
        flags.append("Aged 60 or over")
    return flags


def generate(p: dict, cycle: int = 0) -> tuple[dict, list[str]]:
    t = targets(p)
    plan = {
        "about": (f"{p['age']} y, {p['sex']}, {float(p['height_cm']):g} cm, {float(p['weight_kg']):g} kg, BMI {t['bmi']}, "
                  f"{p['experience']}, {p['days_per_week']} days/week, {DIET_LABELS[p['diet']].lower()}, "
                  f"goal: {GOAL_LABELS[p['goal']].lower()}"),
        "targets": t,
        "training": training(p, cycle),
        "meals": meals(p, t),
        "coach_notes": "",
        "disclaimer": DISCLAIMER,
    }
    return plan, flags_for(p)


BASIC_ENGINE_NAME = "basic-v1"
BASIC_DAYS = {
    2: ["Full body A", "Full body B"],
    3: ["Full body A", "Full body B", "Full body A"],
    4: ["Full body A", "Full body B", "Full body A", "Full body B"],
}


def generate_basic(p: dict, cycle: int = 0) -> tuple[dict, list[str]]:
    """
    Free tier: the same safe starter template for everyone at a level, 2 to 4 days of full-body training.
    No calorie targets or meals. Painful joints are still respected, because that's a safety matter.
    """
    pains = set(p.get("pains") or [])
    days_n = min(max(int(p["days_per_week"]), 2), 4)
    days = []
    for i, name in enumerate(BASIC_DAYS[days_n]):
        exercises, used = [], set()
        for pattern in DAY_TEMPLATES[name][:6]:
            ex = _pick(pattern, 1, pains, cycle, used)
            if ex is None:
                continue
            used.add(ex[0])
            exercises.append({"name": ex[0], "muscle": ex[1], "equipment": ex[2], "sets": 3, "reps": "10 to 12"})
        days.append({"title": f"Day {i + 1}: {name}", "exercises": exercises})
    flags = flags_for(p)
    note = ("A starter plan: 3 sets of 10 to 12 reps, resting 60 to 90 seconds. Add a little weight when all sets feel "
            "easy. Walk 7,000+ steps on the other days.")
    if flags:
        note += f" You mentioned: {', '.join(flags)}. Talk to a trainer before you start."
    plan = {
        "about": f"{days_n} days a week, starter level.",
        "targets": None,
        "training": {"split_name": "full body (starter)", "days": days, "note": note, "skipped_patterns": []},
        "meals": None,
        "coach_notes": "",
        "disclaimer": DISCLAIMER,
        "basic": True,
    }
    return plan, flags
