"""
Usage counters, uptime checks and security events for the Veltrix team.

Requests are counted in memory per (gym, day) and written to `usage_daily` in one batch about once a
minute, so monitoring never adds a database write to a member's request. If the process restarts between
flushes at most a minute of counters is lost, which is fine for monitoring (billing never reads them).
"""
import logging
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from ..config import settings

log = logging.getLogger("veltrix.monitoring")
IST = ZoneInfo("Asia/Kolkata")


class UsageAggregator:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[tuple[str, str], list[int]] = {}
        self._last_flush = time.monotonic()
        self._flushing = False

    def record(self, tenant_id: str | None, status: int, ms: float) -> None:
        if not tenant_id:
            return
        day = datetime.now(IST).date().isoformat()
        with self._lock:
            row = self._data.setdefault((tenant_id, day), [0, 0, 0, 0, 0])  # requests, errors, slow, total_ms, max_ms
            row[0] += 1
            row[1] += 1 if status >= 500 else 0
            row[2] += 1 if ms >= settings.slow_request_ms else 0
            row[3] += int(ms)
            row[4] = max(row[4], int(ms))

    def due(self) -> bool:
        return (settings.usage_flush_seconds > 0 and not self._flushing
                and time.monotonic() - self._last_flush >= settings.usage_flush_seconds)

    def flush(self) -> int:
        """Writes the counters. Returns how many (gym, day) rows were written."""
        from ..db import SessionLocal

        with self._lock:
            if self._flushing or not self._data:
                self._last_flush = time.monotonic()
                return 0
            batch, self._data, self._flushing = self._data, {}, True
        written = 0
        try:
            with SessionLocal() as db:
                for (tenant_id, day), (req, err, slow, total, mx) in batch.items():
                    try:
                        with db.begin_nested():
                            db.execute(text("""
                                insert into usage_daily (tenant_id, day, requests, errors, slow, total_ms, max_ms)
                                values (:t, :d, :r, :e, :s, :tm, :mx)
                                on conflict (tenant_id, day) do update set
                                  requests = usage_daily.requests + excluded.requests,
                                  errors = usage_daily.errors + excluded.errors,
                                  slow = usage_daily.slow + excluded.slow,
                                  total_ms = usage_daily.total_ms + excluded.total_ms,
                                  max_ms = greatest(usage_daily.max_ms, excluded.max_ms)
                            """), {"t": tenant_id, "d": day, "r": req, "e": err, "s": slow, "tm": total, "mx": mx})
                        written += 1
                    except Exception:  # a gym deleted mid-day must not stop the others
                        log.warning("could not store usage for %s", tenant_id)
                db.commit()
        except Exception:
            log.exception("usage flush failed")
        finally:
            with self._lock:
                self._flushing = False
                self._last_flush = time.monotonic()
        return written


usage = UsageAggregator()


def flush_in_background() -> None:
    threading.Thread(target=usage.flush, daemon=True, name="usage-flush").start()


def security_event(db, kind: str, *, tenant_id=None, ip: str = "", detail: str = "") -> None:
    """Records something worth a second look (failed sign-ins, lock-outs, support access). Never raises."""
    try:
        with db.begin_nested():
            db.execute(
                text("insert into security_events (tenant_id, kind, ip, detail) values (:t, :k, :ip, :d)"),
                {"t": tenant_id, "k": kind, "ip": (ip or "")[:64], "d": (detail or "")[:300]},
            )
    except Exception:
        log.warning("could not store security event %s", kind)


def record_uptime(db, ok: bool, latency_ms: int | None, detail: str = "") -> None:
    db.execute(
        text("insert into uptime_checks (ok, latency_ms, detail) values (:o, :l, :d)"),
        {"o": ok, "l": latency_ms, "d": detail[:200]},
    )
    db.execute(text("delete from uptime_checks where checked_at < now() - interval '60 days'"))
    db.execute(text("delete from security_events where created_at < now() - interval '180 days'"))
    db.commit()


def uptime_summary(db, days: int = 30) -> dict:
    """
    The pinger runs every 10 minutes. A gap of more than 25 minutes between successful checks (inside the
    hours it runs) counts as downtime, and so does any failed check. Free hosting that sleeps shows up here
    as short gaps, which is exactly what members experience.
    """
    rows = db.execute(text("""
        select checked_at, ok, latency_ms from uptime_checks
        where checked_at > now() - make_interval(days => :d) order by checked_at
    """), {"d": days}).mappings().all()
    if not rows:
        return {"checks": 0, "uptime_pct": None, "avg_ms": None, "outages": []}
    good = [r for r in rows if r["ok"]]
    outages = []
    prev = None
    for r in rows:
        if not r["ok"]:
            outages.append({"at": r["checked_at"], "minutes": None, "kind": "failed_check"})
        elif prev is not None:
            gap = (r["checked_at"] - prev).total_seconds() / 60
            local = prev.astimezone(IST)
            if gap > 25 and 5 <= local.hour <= 23:
                outages.append({"at": prev, "minutes": round(gap), "kind": "gap"})
        if r["ok"]:
            prev = r["checked_at"]
    bad_checks = len(rows) - len(good)
    uptime = round(100 * len(good) / len(rows), 2)
    lat = [r["latency_ms"] for r in good if r["latency_ms"] is not None]
    return {
        "checks": len(rows), "failed": bad_checks, "uptime_pct": uptime,
        "avg_ms": round(sum(lat) / len(lat)) if lat else None,
        "outages": outages[-20:],
    }
