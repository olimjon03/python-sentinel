"""Newest-first, count-based windows. No customer traffic inferred from probes."""
from datetime import datetime, timezone
from math import isfinite, ulp
from statistics import median


def shift(values, floor):
    """Compare five held-out values against the previous twenty."""
    if len(values) != 25 or any(type(x) not in (int, float) or not 0 <= x <= 1e15
                                or not isfinite(x) for x in values):
        return None
    recent, history = values[:5], values[5:]
    base = median(history)
    change = median(recent) - base
    mad = median(abs(x - base) for x in history)
    threshold = max(floor, 0.5 * base, 6 * mad)
    # Subtraction can round a decimal boundary just below the inclusive cutoff.
    meets_threshold = abs(change) >= threshold - 2 * ulp(threshold)
    direction = ("high" if change > 0 else "low") if meets_threshold and change else "stable"
    return {"baseline": round(base, 3), "recent": round(median(recent), 3),
            "direction": direction}


def detect(samples):
    window = samples[:25]
    latency = shift([r.get("response_ms") if r["healthy"] else None for r in window], 20)
    traffic = shift([r.get("requests_per_minute") for r in window], 1)
    times = [r.get("checked_at") for r in samples[:26]]
    cadence = None
    if len(times) == 26 and all(isinstance(t, datetime) and t.utcoffset() is not None for t in times):
        # Wall time can skip or repeat an hour across daylight saving transitions.
        times = [t.astimezone(timezone.utc) for t in times]
        gaps = [(a - b).total_seconds() for a, b in zip(times, times[1:])]
        if min(gaps) > 0:
            cadence = shift([60 / gap for gap in gaps], 0.05)
    risk = None
    if len(window) == 25:
        recent = sum(not r["healthy"] for r in window[:5])
        previous = sum(not r["healthy"] for r in window[5:])
        risk = {"recent_failures": recent, "previous_failures": previous,
                "level": "high" if recent >= 3 else "elevated" if recent else "low"}
    return {"latency_ms": latency, "requests_per_minute": traffic,
            "probes_per_minute": cadence, "failure_risk": risk}
