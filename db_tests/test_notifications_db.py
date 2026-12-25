import os
from pathlib import Path
import unittest
from unittest.mock import Mock

import psycopg

from sentinel.checker import CheckResult
from sentinel.notifications import simulate_batch
from sentinel.postgres import create_workspace, create_monitor, record_result


class OutboxTests(unittest.TestCase):
    def test_retry_and_recovery_order(self):
        db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        for path in sorted((Path(__file__).resolve().parents[1] / "migrations").glob("00[1-9]_*.sql")):
            db.execute(path.read_text())
        ws = create_workspace(db, "Fixture")
        url = "https://demo.example"
        monitor = create_monitor(db, ws, url)
        for ok in (False, False, True, True):
            record_result(db, ws, monitor, CheckResult(
                url, ok, 200 if ok else 503, 3.0, None if ok else "http_error"))
        table = "sentinel.notification_outbox"
        self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone(), (4,))
        render = Mock(side_effect=TimeoutError)
        self.assertEqual(simulate_batch(db, render), 2)
        self.assertEqual(simulate_batch(db), 0)
        db.execute(f"UPDATE {table} SET due_at=now()")
        self.assertEqual(simulate_batch(db), 2)
        self.assertEqual(simulate_batch(db), 2)
        self.assertEqual(simulate_batch(db), 0)
        self.assertEqual(db.execute(f"""SELECT event, attempts, count(*) FROM {table}
            WHERE state='simulated' GROUP BY event, attempts ORDER BY event""").fetchall(),
            [("opened", 2, 2), ("recovered", 1, 2)])

        for channel in ("telegram", "email", "discord", "web_push", "slack"):
            db.execute("""INSERT INTO sentinel.notification_preferences
                          VALUES (%s,%s,%s,%s,600)""",
                       (ws, monitor, channel, channel not in ("telegram", "email")))
        for ok in (False, True, False, True):
            record_result(db, ws, monitor, CheckResult(
                url, ok, 200 if ok else 503, 3.0, None if ok else "http_error"))
        db.execute("""UPDATE sentinel.notification_preferences SET enabled=false
                      WHERE channel='discord'""")
        self.assertEqual(db.execute(f"SELECT count(*) FROM {table} WHERE state='cancelled'").fetchone(), (2,))
        sink = Mock()
        self.assertEqual(simulate_batch(db, sink), 2)
        self.assertEqual(simulate_batch(db, sink), 2)
        self.assertEqual(simulate_batch(db, sink), 0)
        self.assertCountEqual([call.args[:2] for call in sink.call_args_list],
                              [(channel, event) for channel in ("slack", "web_push")
                               for event in ("opened", "recovered")])
