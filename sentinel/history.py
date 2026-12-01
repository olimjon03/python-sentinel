"""Opt-in local check history. No connection to another project's database."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit, urlunsplit
from .checker import CheckResult, validate_url

DEFAULT_DATABASE = Path(__file__).resolve().parents[1] / ".sentinel" / "history.sqlite3"


def save_result(result: CheckResult, *, database: Path = DEFAULT_DATABASE) -> int:
    """Append one result atomically; callers must opt in before invoking this."""
    validate_url(result.url)
    parts = urlsplit(result.url)
    safe_url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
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
