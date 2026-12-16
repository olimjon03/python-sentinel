"""Opt-in local check history. No connection to another project's database."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from statistics import median
from urllib.parse import urlsplit, urlunsplit
from .checker import CheckResult, validate_url

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / ".sentinel" / "history.sqlite3"


def _stored_url(url: str) -> str:
    parts = urlsplit(validate_url(url))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def save_result(result: CheckResult, *, database: Path = DEFAULT_DATABASE) -> int:
    """Append one result atomically; callers must opt in before invoking this."""
    safe_url = _stored_url(result.url)
    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database, timeout=5)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS checks (
                    id INTEGER PRIMARY KEY,
                    checked_at TEXT NOT NULL,
                    url TEXT NOT NULL,
                    healthy INTEGER NOT NULL CHECK (healthy IN (0, 1)),
                    status_code INTEGER,
                    response_ms REAL NOT NULL,
                    error TEXT
                )
            """)
            cursor = connection.execute(
                "INSERT INTO checks (checked_at, url, healthy, status_code, response_ms, error) VALUES (?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), safe_url, int(result.healthy),
                 result.status_code, result.response_ms, result.error),
            )
            return cursor.lastrowid
    finally:
        connection.close()


def read_history(*, limit: int = 20, healthy: bool | None = None,
                 target: str | None = None, database: Path = DEFAULT_DATABASE) -> list[dict]:
    """Read newest matching checks without creating or changing the database."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("History limit must be an integer from 1 to 100.")
    if healthy is not None and not isinstance(healthy, bool):
        raise ValueError("History health filter must be a boolean or None.")
    safe_target = None if target is None else _stored_url(target)
    database = Path(database)
    if not database.is_file():
        return []
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        connection.row_factory = sqlite3.Row
        query = "SELECT id, checked_at, url, healthy, status_code, response_ms, error FROM checks"
        filters, parameters = [], []
        if healthy is not None:
            filters.append("healthy = ?")
            parameters.append(int(healthy))
        if safe_target is not None:
            filters.append("url = ?")
            parameters.append(safe_target)
        if filters:
            query += " WHERE " + " AND ".join(filters)
        rows = connection.execute(query + " ORDER BY id DESC LIMIT ?", (*parameters, limit)).fetchall()
        return [{**dict(row), "healthy": bool(row["healthy"])} for row in rows]
    finally:
        connection.close()


def summarize_history(rows: list[dict]) -> dict:
    """Summarize the selected saved rows, not a continuous uptime period."""
    up = sum(row["healthy"] for row in rows)
    response_times = [row["response_ms"] for row in rows if row["status_code"] is not None]
    return {
        "sample_count": len(rows),
        "up": up,
        "down": len(rows) - up,
        "http_response_count": len(response_times),
        "median_http_response_ms": round(median(response_times), 2) if response_times else None,
    }
