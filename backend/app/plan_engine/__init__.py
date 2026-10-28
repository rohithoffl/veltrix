"""
Plan engines by tier:
- free: rules.generate_basic, a safe starter template with no targets or meals.
- pro:  Gemini when GEMINI_API_KEY is set (targets from the rules engine, exercises and meals from Gemini,
        strictly validated); otherwise, or if Gemini fails, the full rules engine.
"""
from . import gemini, rules


def generate(profile: dict, tier: str = "pro") -> tuple[dict, list[str], str]:
    if tier != "pro":
        plan, flags = rules.generate_basic(profile)
        return plan, flags, rules.BASIC_ENGINE_NAME
    ai = gemini.generate(profile)
    if ai is not None:
        return ai
    plan, flags = rules.generate(profile)
    return plan, flags, rules.ENGINE_NAME
