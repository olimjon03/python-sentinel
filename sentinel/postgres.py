"""Internal storage for trusted callers. The caller owns the transaction and authorization."""
from uuid import UUID
from urllib.parse import urlsplit, urlunsplit

from psycopg import Connection
from psycopg.rows import dict_row

from .checker import CheckResult, validate_url


def create_workspace(db: Connection, name: str) -> UUID:
    return db.execute(
        "INSERT INTO sentinel.workspaces (name) VALUES (%s) RETURNING id", (name,)
    ).fetchone()[0]


def create_monitor(db: Connection, workspace: UUID, target: str, interval: int = 60) -> UUID:
    validate_url(target)
    if "?" in target or "#" in target:
        raise ValueError("Monitor targets must omit query strings and fragments.")
    parts = urlsplit(target)
    target = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return db.execute(
        """INSERT INTO sentinel.monitors (workspace_id, target, interval_seconds)
           VALUES (%s, %s, %s) RETURNING id""",
        (workspace, target, interval),
    ).fetchone()[0]


def record_result(db: Connection, workspace: UUID, monitor: UUID, result: CheckResult) -> int:
    row = db.execute(
        """INSERT INTO sentinel.results
               (workspace_id, monitor_id, healthy, status_code, response_ms, error, tls_expires_at)
           SELECT workspace_id, id, %s, %s, %s, %s, %s FROM sentinel.monitors
           WHERE workspace_id = %s AND id = %s AND target = %s RETURNING id""",
        (result.healthy, result.status_code, result.response_ms, result.error,
         getattr(result, "tls_expires_at", None), workspace, monitor, result.url),
    ).fetchone()
    if row is None:
        raise ValueError("No matching monitor in workspace.")
    return row[0]


def recent_results(db: Connection, workspace: UUID, monitor: UUID, limit: int = 20) -> list[dict]:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Expected a limit from 1 to 100.")
    with db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            """SELECT id, checked_at, healthy, status_code, response_ms, error, tls_expires_at
               FROM sentinel.results WHERE workspace_id = %s AND monitor_id = %s
               ORDER BY checked_at DESC, id DESC LIMIT %s""",
            (workspace, monitor, limit),
        ).fetchall()


def acknowledge_incident(db: Connection, workspace: UUID, monitor: UUID, incident: UUID):
    """Serialize with recovery and avoid rewriting an already acknowledged row."""
    keys = (workspace, monitor, incident)
    row = db.execute(
        """SELECT acknowledged_at FROM sentinel.incidents
           WHERE workspace_id=%s AND monitor_id=%s AND id=%s
             AND recovered_at IS NULL FOR UPDATE""", keys,
    ).fetchone()
    if row is None or row[0] is not None:
        return None if row is None else row[0]
    return db.execute(
        """UPDATE sentinel.incidents SET acknowledged_at=clock_timestamp()
           WHERE workspace_id=%s AND monitor_id=%s AND id=%s
           RETURNING acknowledged_at""", keys,
    ).fetchone()[0]
