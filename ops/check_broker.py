"""Run only under pg_virtualenv with a disposable local Redis container."""
import os
from pathlib import Path
import re
import time

from celery.contrib.testing.worker import start_worker
import psycopg

from sentinel.checker import CheckResult
from sentinel.notifications import simulate_batch
from sentinel.postgres import create_monitor, create_workspace, record_result


def check_contention(db, ws, monitor):
    # Roll back both sessions so the broker must reclaim the original fixture.
    with psycopg.connect("dbname=postgres") as peer:
        with db.transaction(force_rollback=True), peer.transaction(force_rollback=True):
            peer.execute("SET LOCAL lock_timeout = '2s'")
            if simulate_batch(db) != 2:
                raise AssertionError("Expected two opening claims")
            if simulate_batch(peer) != 0:
                raise AssertionError("Duplicate claim or premature recovery")

        with db.transaction(force_rollback=True), peer.transaction(force_rollback=True):
            peer.execute("SET LOCAL lock_timeout = '2s'")
            db.execute("""INSERT INTO sentinel.notification_preferences
                          VALUES (%s, %s, 'telegram', false, 0)""", (ws, monitor))
            cancelled = db.execute("""SELECT count(*) FROM sentinel.notification_outbox
                WHERE channel='telegram' AND state='cancelled' AND attempts=0""").fetchone()
            if cancelled != (2,):
                raise AssertionError("Opt-out must cancel both pending transitions")
            seen = []
            for expected in (1, 1, 0):
                if simulate_batch(peer, lambda *args: seen.append(args)) != expected:
                    raise AssertionError("Unexpected batch during opt-out")
            if seen != [("email", event, monitor) for event in ("opened", "recovered")]:
                raise AssertionError(f"Unexpected previews during opt-out: {seen}")


def main():
    if not re.fullmatch(r"redis://127\.0\.0\.1:[0-9]+/0", os.environ["SENTINEL_REDIS_URL"]):
        raise ValueError("Expected disposable local broker")
    os.environ.update(SENTINEL_DATABASE_URL="dbname=postgres", SENTINEL_ALLOWED_IPV4="",
                      SENTINEL_NOTIFICATION_PREVIEW="1")
    from sentinel.worker import app, notification_preview

    with psycopg.connect("dbname=postgres", autocommit=True) as db:
        # Refuse to write fixtures into a cluster with existing Sentinel data.
        with db.transaction():
            if db.execute("SELECT to_regnamespace('sentinel')").fetchone()[0]:
                raise RuntimeError("Expected fresh cluster")
            for path in sorted(Path("migrations").glob("00[1-9]_*.sql")):
                db.execute(path.read_text())
            ws = create_workspace(db, "Broker fixture")
            url = "https://demo.example"
            monitor = create_monitor(db, ws, url)
            for ok in (False, False, True, True):
                record_result(db, ws, monitor, CheckResult(
                    url, ok, 200 if ok else 503, 3.0, None if ok else "http_error"))

        check_contention(db, ws, monitor)
        app.conf.update(task_always_eager=False, broker_connection_retry_on_startup=False)
        with start_worker(app, pool="solo", perform_ping_check=False, shutdown_timeout=15):
            expected = []
            for event in ("opened", "recovered"):
                expected.extend([(event, 1)] * 2)
                notification_preview.delay()
                deadline = time.monotonic() + 15
                while True:
                    rows = db.execute("""SELECT event, attempts
                        FROM sentinel.notification_outbox
                        WHERE state='simulated' ORDER BY event""").fetchall()
                    if rows == expected:
                        break
                    if time.monotonic() >= deadline:
                        raise AssertionError(f"Expected {expected}, got {rows}")
                    time.sleep(0.1)
            count = db.execute("SELECT count(*) FROM sentinel.notification_outbox").fetchone()
            if count != (4,):
                raise AssertionError(f"Unexpected outbox size: {count}")


if __name__ == "__main__":
    main()
