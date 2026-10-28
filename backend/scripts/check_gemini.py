"""
Checks that GEMINI_API_KEY and GEMINI_MODEL work, by building one sample plan.

    python -m scripts.check_gemini

Prints which engine produced the plan. "gemini:..." means the AI is working. "rules-v1" means it fell back:
read the warning printed above it (wrong model name, bad key, or rate limit).
"""
import logging

from app import plan_engine
from app.config import settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

SAMPLE = {"age": 27, "sex": "female", "height_cm": 162, "weight_kg": 64, "goal": "lose_fat", "experience": "beginner",
          "days_per_week": 3, "diet": "veg", "conditions": [], "pains": []}

if __name__ == "__main__":
    print(f"Model: {settings.gemini_model}. Key set: {'yes' if settings.gemini_api_key else 'NO'}")
    plan, flags, engine = plan_engine.generate(SAMPLE, "pro")
    print(f"Engine used: {engine}")
    for d in plan["training"]["days"]:
        print(" ", d["title"], "-", ", ".join(e["name"] for e in d["exercises"]))
    for m in plan["meals"]["meals"]:
        print(" ", m["name"], "-", ", ".join(f"{i['amount']} {i['name']}" for i in m["items"]))
