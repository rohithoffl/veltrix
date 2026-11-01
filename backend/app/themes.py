"""Gym colour schemes. Colours live in the frontend (src/lib/theme.js); the backend only validates keys."""
import re

from fastapi import HTTPException

PRESETS = ("veltrix", "ocean", "forest", "sunset", "royal", "rose", "citrus", "mono")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_theme(theme: str, a: str | None, b: str | None) -> dict:
    theme = (theme or "veltrix").strip().lower()
    if theme == "custom":
        if not (a and HEX.match(a) and b and HEX.match(b)):
            raise HTTPException(422, "A custom scheme needs two colours, like #ff7a45")
        return {"theme": "custom", "theme_a": a.lower(), "theme_b": b.lower()}
    if theme not in PRESETS:
        raise HTTPException(422, f"Unknown colour scheme '{theme}'")
    return {"theme": theme, "theme_a": "", "theme_b": ""}


def theme_out(row) -> dict:
    return {"key": row["theme"], "a": row["theme_a"] or None, "b": row["theme_b"] or None}
