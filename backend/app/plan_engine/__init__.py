"""
Plan engines by tier:
- free: rules.generate_basic, a safe starter template with no targets or meals.
- pro:  Gemini when GEMINI_API_KEY is set (targets from the rules engine, exercises and meals from Gemini,
        strictly validated); otherwise, or if Gemini fails, the full rules engine.

Plans run for 30 days. `cycle` is the plan number for this member (0 for the first plan), so each new plan
picks different exercises from the library instead of repeating the last one. Members aged 40 and over get
the same plan written in plain, everyday words (see plain.py).
"""
from . import gemini, plain, rules

SIMPLE_FROM_AGE = 40


def generate(profile: dict, tier: str = "pro", cycle: int = 0) -> tuple[dict, list[str], str]:
    if tier != "pro":
        plan, flags = rules.generate_basic(profile, cycle)
        engine = rules.BASIC_ENGINE_NAME
    else:
        ai = gemini.generate(profile)
        if ai is not None:
            plan, flags, engine = ai
        else:
            plan, flags = rules.generate(profile, cycle)
            engine = rules.ENGINE_NAME
    if int(profile["age"]) >= SIMPLE_FROM_AGE:
        plan = plain.simplify(plan)
    return plan, flags, engine
