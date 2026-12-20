"""Statistics for a selected sample of saved checks."""
from collections.abc import Sequence
from typing import TypedDict


class HistorySummary(TypedDict):
    total: int
    up: int
    down: int
    up_percent: float | None


def summarize_history(rows: Sequence[dict]) -> HistorySummary:
    """Count checks in the sample without inferring time-based uptime."""
    total = len(rows)
    up = sum(1 for row in rows if row["healthy"])
    return HistorySummary(
        total=total,
        up=up,
        down=total - up,
        up_percent=round(100 * up / total, 2) if total else None,
    )
