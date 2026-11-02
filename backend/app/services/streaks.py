"""
Streak rules, kept free of the database so they are easy to test.

A streak counts days with a counted workout. Members get rest days: in any 7 days in a row, up to the
gym's rest-day allowance (default 2) may be missed, on any days, together or apart. Missing one more
breaks the streak, unless a streak freeze covers it.

Freezes: every 14 counted days in a streak earn one freeze (at most 2 banked). A freeze is used up
automatically on a day that would otherwise break the streak.

State (stored on member_streaks):
  current, longest   counted days in the current / best streak
  last               last counted day
  start              first day of the current streak
  freezes, progress  freezes banked, counted days towards the next one
  recent             counted and frozen days of the last 14 days, as [[iso date, "hit" | "frozen"], ...]
  keep_by            the last day the member can train and keep the streak (if they stop training now)
  freeze_from        the first day a freeze would be used (if they stop training now), or None
"""
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

FREEZE_EVERY = 14
MAX_FREEZES = 2
WINDOW = 7


@dataclass
class Streak:
    current: int = 0
    longest: int = 0
    last: date | None = None
    start: date | None = None
    freezes: int = 0
    progress: int = 0
    recent: dict = field(default_factory=dict)  # date -> "hit" | "frozen"
    keep_by: date | None = None
    freeze_from: date | None = None
    froze: int = 0  # freezes used by the latest counted day (not stored)

    @classmethod
    def from_row(cls, row) -> "Streak":
        if not row or not row.get("last_qualified_on"):
            return cls(freezes=(row or {}).get("freezes") or 0)
        recent = {date.fromisoformat(d): k for d, k in (row.get("recent") or [])}
        return cls(current=row["current_streak"], longest=row["longest_streak"], last=row["last_qualified_on"],
                   start=row.get("start_on") or row["last_qualified_on"], freezes=row.get("freezes") or 0,
                   progress=row.get("freeze_progress") or 0, recent=recent, keep_by=row.get("keep_by"),
                   freeze_from=row.get("freeze_from"))

    def to_row(self) -> dict:
        return {"current_streak": self.current, "longest_streak": self.longest, "last_qualified_on": self.last,
                "start_on": self.start, "freezes": self.freezes, "freeze_progress": self.progress,
                "recent": [[d.isoformat(), k] for d, k in sorted(self.recent.items())],
                "keep_by": self.keep_by, "freeze_from": self.freeze_from}


def _misses(marks: dict, start: date, day: date) -> int:
    """Missed days in the 7-day window ending on `day`, counting only days since the streak started."""
    lo = max(start, day - timedelta(days=WINDOW - 1))
    return sum(1 for i in range((day - lo).days + 1) if (lo + timedelta(days=i)) not in marks)


def _walk_misses(marks: dict, start: date, first: date, last: date, rest: int, freezes: int):
    """
    Goes through missed days first..last (inclusive). Returns (ok, marks, freezes_left, first_freeze_day,
    break_day): break_day is the first day that broke the streak, if any.
    """
    marks = dict(marks)
    first_freeze = None
    d = first
    while d <= last:
        if _misses(marks, start, d) > rest:
            if freezes > 0:
                freezes -= 1
                marks[d] = "frozen"
                first_freeze = first_freeze or d
            else:
                return False, marks, freezes, first_freeze, d
        d += timedelta(days=1)
    return True, marks, freezes, first_freeze, None


def _plan_ahead(s: Streak, rest: int) -> tuple[date, date | None]:
    """If the member stops training after s.last: the last day they can train to keep it, and the first freeze day."""
    _, _, _, first_freeze, broke = _walk_misses(s.recent, s.start, s.last + timedelta(days=1),
                                                 s.last + timedelta(days=60), rest, s.freezes)
    return broke or s.last + timedelta(days=61), first_freeze


def count_day(s: Streak, day: date, rest: int) -> Streak:
    """The streak after `day` becomes a counted day."""
    if s.last is not None and day <= s.last:
        return s
    s = replace(s, recent=dict(s.recent), froze=0)
    alive = False
    if s.last is not None and s.current > 0:
        ok, marks, freezes_left, _, _ = _walk_misses(s.recent, s.start, s.last + timedelta(days=1),
                                                     day - timedelta(days=1), rest, s.freezes)
        if ok:
            alive = True
            s.froze = s.freezes - freezes_left
            s.recent, s.freezes = marks, freezes_left
    if alive:
        s.current += 1
    else:
        s.current, s.start, s.recent, s.progress = 1, day, {}, 0
    s.recent[day] = "hit"
    s.last = day
    s.longest = max(s.longest, s.current)
    s.progress += 1
    if s.progress >= FREEZE_EVERY:
        s.progress = 0
        s.freezes = min(MAX_FREEZES, s.freezes + 1)
    cutoff = day - timedelta(days=2 * WINDOW)
    s.recent = {d: k for d, k in s.recent.items() if d > cutoff}
    s.keep_by, s.freeze_from = _plan_ahead(s, rest)
    return s


def streak_state(s: Streak, today: date, rest: int) -> dict:
    """
    What the member's streak looks like today.

    status: 'done' (today counts), 'resting' (alive, today can be a rest day), 'frozen' (a freeze is
    covering today), 'due' (train today or lose it), 'none' (no streak, or it broke).
    """
    base = {"freezes": s.freezes, "freeze_progress": s.progress, "freeze_every": FREEZE_EVERY,
            "rest_days_allowed": rest, "longest": s.longest}
    if not s.last or s.current <= 0 or (s.keep_by and today > s.keep_by):
        return {**base, "current": 0, "status": "none", "keep_by": None, "rest_days_left": rest}
    if s.last >= today:
        status = "done"
    elif s.keep_by == today:
        status = "due"
    elif s.freeze_from and s.freeze_from <= today:
        status = "frozen"
    else:
        status = "resting"
    # Rest days still free in the 7 days ending today (if today is skipped too, it counts).
    window_start = max(s.start, today - timedelta(days=WINDOW - 1))
    missed = sum(1 for i in range((today - window_start).days) if (window_start + timedelta(days=i)) not in s.recent)
    return {**base, "current": s.current, "status": status, "keep_by": s.keep_by.isoformat() if s.keep_by else None,
            "rest_days_left": max(0, rest - missed)}
