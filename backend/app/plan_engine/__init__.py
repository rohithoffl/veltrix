"""
Plan engines. 'rules' is the default and has no running cost. An AI engine can be added later by
implementing generate(profile) -> (plan, flags) and setting PLAN_ENGINE=ai; until then any other
value falls back to the rules engine.
"""
import logging

from ..config import settings
from . import rules

log = logging.getLogger("veltrix.plans")


def generate(profile: dict) -> tuple[dict, list[str], str]:
    if settings.plan_engine != "rules":
        log.warning("PLAN_ENGINE=%s is not available yet; using the rules engine", settings.plan_engine)
    plan, flags = rules.generate(profile)
    return plan, flags, rules.ENGINE_NAME
