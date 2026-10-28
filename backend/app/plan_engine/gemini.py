"""
Gemini plan engine (Pro tier).

The numbers that must be right (calories, protein, carbs, fat) come from the rules engine. Gemini only
chooses the exercises and the Indian meals around those targets. Its answer is validated strictly, and
anything doubtful falls back to the rules engine, so a bad or slow AI reply never reaches a member.

Privacy: only the anonymous profile (age, sex, height, weight, goal, experience, days, diet, health and
pain flags) is sent. Never names, phone numbers or the gym.
"""
import json
import logging
import re

import requests
from pydantic import BaseModel, Field, ValidationError

from ..config import settings
from . import rules
from .library import CONDITIONS, DIET_LABELS, GOAL_LABELS, PAINS

log = logging.getLogger("veltrix.plans.gemini")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

FORBIDDEN = {
    "veg": ["chicken", "fish", "egg", "mutton", "prawn", "meat", "tuna", "salmon"],
    "eggetarian": ["chicken", "fish", "mutton", "prawn", "meat", "tuna", "salmon"],
    "jain": ["chicken", "fish", "egg", "mutton", "prawn", "meat", "onion", "garlic", "potato", "carrot", "beetroot", "radish", "ginger"],
    "vegan": ["chicken", "fish", "egg", "mutton", "prawn", "meat", "paneer", "curd", "milk", "ghee", "butter", "whey", "cheese", "yogurt", "dahi", "lassi", "buttermilk"],
    "non_veg": [],
}


class AIExercise(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    muscle: str = Field("", max_length=30)
    equipment: str = Field("", max_length=30)
    sets: int = Field(..., ge=1, le=6)
    reps: str = Field(..., min_length=1, max_length=20)


class AIDay(BaseModel):
    title: str = Field(..., min_length=2, max_length=60)
    exercises: list[AIExercise] = Field(..., min_length=3, max_length=10)


class AITraining(BaseModel):
    split_name: str = Field(..., max_length=50)
    note: str = Field("", max_length=600)
    days: list[AIDay]


class AIItem(BaseModel):
    amount: str = Field(..., max_length=40)
    name: str = Field(..., min_length=2, max_length=80)


class AIMeal(BaseModel):
    name: str = Field(..., max_length=40)
    items: list[AIItem] = Field(..., min_length=1, max_length=8)
    kcal: int = Field(..., ge=50, le=1500)
    protein_g: int = Field(..., ge=0, le=150)


class AIPlan(BaseModel):
    training: AITraining
    meals: list[AIMeal] = Field(..., min_length=3, max_length=6)
    meal_note: str = Field("", max_length=600)


def _prompt(p: dict, t: dict) -> str:
    conditions = [CONDITIONS[c] for c in p.get("conditions") or []]
    pains = [PAINS[x] for x in p.get("pains") or []]
    return f"""You are an experienced Indian gym coach writing a plan for a member. Reply with JSON only.

Member: {p['age']} years, {p['sex']}, {float(p['height_cm']):g} cm, {float(p['weight_kg']):g} kg.
Goal: {GOAL_LABELS[p['goal']]}. Experience: {p['experience']}. Trains {p['days_per_week']} days a week in a commercial gym.
Diet: {DIET_LABELS[p['diet']]}. Health conditions: {', '.join(conditions) or 'none'}. Pain right now: {', '.join(pains) or 'none'}.

Daily targets (fixed, do not change): {t['calories']} kcal, {t['protein_g']} g protein, {t['carbs_g']} g carbs, {t['fat_g']} g fat.

Rules:
- Exactly {p['days_per_week']} training days. Each day 5 to 8 exercises, common gym exercises with standard names.
- Sets 2 to 5. Reps as a range like "8 to 12". Beginners: machines and dumbbells, no heavy barbell lifts.
- Avoid any exercise that loads a painful area. Be conservative with health conditions.
- 4 or 5 meals of home-style Indian food that fit the diet strictly
  (veg: no meat, fish or egg; eggetarian: eggs allowed, no meat or fish; jain: also no onion, garlic or root vegetables;
  vegan: no dairy, eggs, meat or fish).
- Meal kcal must add up to within 5% of {t['calories']}, and protein to at least {int(t['protein_g'] * 0.85)} g.
- Amounts in household measures (katori, cup, roti count, grams).

JSON shape:
{{"training": {{"split_name": str, "note": str, "days": [{{"title": "Day 1: <name>", "exercises": [{{"name": str, "muscle": str, "equipment": str, "sets": int, "reps": str}}]}}]}},
 "meals": [{{"name": str, "items": [{{"amount": str, "name": str}}], "kcal": int, "protein_g": int}}],
 "meal_note": str}}"""


def _check(plan: AIPlan, p: dict, t: dict) -> None:
    if len(plan.training.days) != int(p["days_per_week"]):
        raise ValueError(f"expected {p['days_per_week']} days, got {len(plan.training.days)}")
    kcal = sum(m.kcal for m in plan.meals)
    protein = sum(m.protein_g for m in plan.meals)
    if abs(kcal - t["calories"]) > t["calories"] * 0.12:
        raise ValueError(f"meals total {kcal} kcal, target {t['calories']}")
    if protein < t["protein_g"] * 0.75:
        raise ValueError(f"meals protein {protein} g, target {t['protein_g']}")
    banned = FORBIDDEN[p["diet"]]
    for m in plan.meals:
        for it in m.items:
            words = it.name.lower()
            for b in banned:
                if re.search(rf"\b{b}", words) and not (b == "egg" and "eggplant" in words):
                    raise ValueError(f"'{it.name}' is not allowed for diet {p['diet']}")


def generate(p: dict) -> tuple[dict, list[str], str] | None:
    """Returns (plan, flags, engine_name), or None so the caller falls back to the rules engine."""
    if not settings.gemini_api_key:
        return None
    t = rules.targets(p)
    # GEMINI_MODEL may list several models, comma-separated: if Google retires one (404), the next is tried.
    models = [m.strip() for m in settings.gemini_model.split(",") if m.strip()]
    plan, used = None, None
    for model in models:
        try:
            resp = requests.post(
                API.format(model=model),
                headers={"x-goog-api-key": settings.gemini_api_key, "content-type": "application/json"},
                json={
                    "contents": [{"role": "user", "parts": [{"text": _prompt(p, t)}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6, "maxOutputTokens": 4096},
                },
                timeout=settings.gemini_timeout_seconds,
            )
            if resp.status_code == 404:
                log.warning("gemini model %s not found; trying the next one", model)
                continue
            if resp.status_code == 429:
                log.warning("gemini rate limit reached on %s; using rules engine", model)
                return None
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            plan = AIPlan.model_validate(json.loads(text))
            _check(plan, p, t)
            used = model
            break
        except (requests.RequestException, KeyError, IndexError, ValueError, ValidationError) as e:
            log.warning("gemini plan rejected (%s): %s; using rules engine", type(e).__name__, str(e)[:200])
            return None
    if plan is None:
        log.warning("no Gemini model in GEMINI_MODEL is available (%s); using rules engine", settings.gemini_model)
        return None

    base, flags = rules.generate(p)
    training = plan.training.model_dump()
    training["skipped_patterns"] = []
    meals = [m.model_dump() for m in plan.meals]
    kcal = sum(m["kcal"] for m in meals)
    prot = sum(m["protein_g"] for m in meals)
    note = f"These meals come to about {kcal} kcal and {prot} g protein. {plan.meal_note}".strip()
    data = {
        **base,
        "training": training,
        "meals": {"diet_label": DIET_LABELS[p["diet"]], "meals": meals, "kcal": kcal, "protein_g": prot, "note": note},
        "ai": True,
    }
    return data, flags, f"gemini:{used}"
