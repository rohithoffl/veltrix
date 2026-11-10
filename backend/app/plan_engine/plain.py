"""
Plain-language version of a plan, for members aged 40 and over (and anyone who prefers it).

Nothing is removed that matters for safety. Jargon (BMR, TDEE, "reps in reserve", "compound") is replaced by
short everyday sentences, sets and reps are written the way people say them, and the plan is marked
`simple` so the app can show it in large type with one day at a time.
"""
import copy
import re

# "8 to 12" -> "8 to 12 times"; the plan engine always writes ranges this way.
_RANGE = re.compile(r"^\s*(\d+)\s*(?:to|-)\s*(\d+)\s*$")


def _times(reps: str) -> str:
    m = _RANGE.match(str(reps))
    return f"{m.group(1)} to {m.group(2)} times" if m else f"{reps} times"


def simplify(plan: dict) -> dict:
    out = copy.deepcopy(plan)
    out["simple"] = True
    out["about"] = "Your plan for the next 30 days. Go slowly, breathe normally and stop if anything hurts."

    tg = out.get("targets")
    if tg:
        tg["note"] = (f"Try to eat about {tg['calories']} calories a day, with about {tg['protein_g']} grams of protein "
                      f"(dal, curd, paneer, eggs, chicken or fish). You do not need to count every day: "
                      f"follow the meals below and you will be close.")

    training = out.get("training") or {}
    training["note"] = ("Do each exercise slowly. Rest for about a minute between rounds. Pick a weight that feels "
                        "a little tough but never painful. When it feels easy, add a little weight. "
                        "On other days, a 30 minute walk is enough.")
    for day in training.get("days", []):
        day["title"] = day["title"].replace("Full body", "Whole body")
        for ex in day.get("exercises", []):
            ex["how"] = f"{ex['sets']} rounds of {_times(ex['reps'])}"
    out["training"] = training

    meals = out.get("meals")
    if meals:
        meals["note"] = ("These meals give you about the right food for the day. You can swap one food for another "
                         "in the same meal. Drink enough water. If you have sugar, blood pressure or a heart "
                         "problem, show this plan to your doctor.")

    out["disclaimer"] = ("This is general advice, not medical advice. If you feel dizzy, short of breath or any pain "
                         "in the chest, stop and see a doctor.")
    return out
