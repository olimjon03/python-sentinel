"""Opt-in periodic checks. Queue messages contain IDs only."""
from ipaddress import IPv4Address
import os
from uuid import UUID

from celery import Celery
import psycopg

from .egress import check_monitor, DestinationDenied
from .postgres import record_result

app = Celery("sentinel", broker=os.getenv("SENTINEL_REDIS_URL", "redis://127.0.0.1:6379/0"))
app.conf.update(
    accept_content=["json"], task_serializer="json", task_ignore_result=True,
    task_default_queue="sentinel", worker_prefetch_multiplier=1,
    beat_schedule={"due": {"task": "sentinel.tick", "schedule": 5.0,
                           "options": {"expires": 5}}},
)

DUE = """
    FROM sentinel.monitors m JOIN sentinel.approved_targets a
      ON a.workspace_id=m.workspace_id AND a.target=m.target
    WHERE NOT m.paused AND m.archived_at IS NULL
      AND (m.last_started_at IS NULL OR
           m.last_started_at + make_interval(secs => m.interval_seconds) <= statement_timestamp())
"""


def allowed_ips():
    return frozenset(str(IPv4Address(ip.strip())) for ip in
                     os.getenv("SENTINEL_ALLOWED_IPV4", "").split(",") if ip.strip())


def connect():
    return psycopg.connect(os.environ["SENTINEL_DATABASE_URL"], connect_timeout=3)


@app.task(name="sentinel.tick", time_limit=10)
def tick():
    if not allowed_ips():
        return 0
    with connect() as db:
        rows = db.execute("SELECT m.workspace_id, m.id " + DUE + """
            ORDER BY m.last_started_at NULLS FIRST, m.workspace_id, m.id LIMIT 100
        """).fetchall()
    for workspace, monitor in rows:
        run_check.apply_async(args=(str(workspace), str(monitor)), expires=25)
    return len(rows)


@app.task(name="sentinel.check", time_limit=25)
def run_check(workspace_id, monitor_id):
    workspace, monitor = UUID(workspace_id), UUID(monitor_id)
    ips = allowed_ips()
    if not ips:
        return "disabled"
    with connect() as db:
        # Recheck eligibility under lock. A crash rolls back both schedule and result.
        row = db.execute("SELECT m.id " + DUE + """
            AND m.workspace_id=%s AND m.id=%s FOR UPDATE OF m SKIP LOCKED
        """, (workspace, monitor)).fetchone()
        if not row:
            return "skipped"
        db.execute("""UPDATE sentinel.monitors SET last_started_at=clock_timestamp()
                      WHERE workspace_id=%s AND id=%s""", (workspace, monitor))
        try:
            result = check_monitor(db, workspace, monitor, ips)
        except DestinationDenied:
            return "denied"
        record_result(db, workspace, monitor, result)
        return "saved"


@app.task(name="sentinel.notification_preview", time_limit=10)
def notification_preview():
    from .notifications import simulate_batch

    if os.getenv("SENTINEL_NOTIFICATION_PREVIEW") != "1":
        return 0
    with connect() as db:
        return simulate_batch(db)


if os.getenv("SENTINEL_NOTIFICATION_PREVIEW") == "1":
    app.conf.beat_schedule["notification_preview"] = {
        "task": "sentinel.notification_preview", "schedule": 15.0,
        "options": {"expires": 15},
    }
