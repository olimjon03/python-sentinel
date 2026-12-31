import os
from pathlib import Path
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentinel.workspace_api import install_routes

import psycopg

from sentinel.checker import CheckResult
from sentinel.notifications import simulate_batch
from sentinel.postgres import create_workspace, create_monitor, record_result


class OutboxTests(unittest.TestCase):
    def setUp(self):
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
        self.db = db
        self.ws, self.monitor, self.url = ws, monitor, url

    def test_channel_roundtrip_and_opt_out(self):
        app = FastAPI()
        with patch.dict(os.environ, SENTINEL_DATABASE_URL="dbname=postgres",
                        SENTINEL_SUPABASE_URL="https://fixture.supabase.co",
                        SENTINEL_SUPABASE_PUBLISHABLE_KEY="sb_publishable_fixture"):
            install_routes(app)
        self.enterContext(patch("sentinel.workspace_api.psycopg.connect",
                                return_value=nullcontext(self.db)))
        self.enterContext(patch("sentinel.workspace_api.require_key"))
        client = self.enterContext(TestClient(app, headers={"Authorization": "Bearer snt_fixture"}))
        base = f"/workspaces/{self.ws}/monitors/{self.monitor}/notifications"

        def save(channel, enabled, seconds):
            body = {"enabled": enabled, "cooldown_seconds": seconds}
            response = client.put(f"{base}/{channel}", json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), body)

        for channel in ("email", "telegram"):
            save(channel, False, 0)
        save("slack", True, 86400)
        save("discord", True, 60)
        save("web_push", True, 0)
        version = "SELECT ctid FROM sentinel.notification_preferences WHERE channel='slack'"
        before = self.db.execute(version).fetchone()
        save("slack", True, 86400)
        self.assertEqual(self.db.execute(version).fetchone(), before)

        for ok in (False, True, False, True):
            record_result(self.db, self.ws, self.monitor, CheckResult(
                self.url, ok, 200 if ok else 503, 3.0, None if ok else "http_error"))
        save("discord", False, 60)
        prefs = {p["channel"]: (p["enabled"], p["cooldown_seconds"])
                 for p in client.get(base).json()}
        self.assertEqual(prefs, {"email": (False, 0), "telegram": (False, 0),
                                 "slack": (True, 86400), "discord": (False, 60),
                                 "web_push": (True, 0)})
        sink = Mock()
        self.assertEqual(simulate_batch(self.db, sink), 3)
        self.assertEqual(simulate_batch(self.db, sink), 3)
        self.assertEqual(simulate_batch(self.db, sink), 0)
        self.assertCountEqual([call.args[:2] for call in sink.call_args_list],
                              [(channel, event) for channel in ("slack", "web_push", "web_push")
                               for event in ("opened", "recovered")])

    def test_reenable_does_not_replay_cancelled_retries(self):
        db = self.db
        channels = ("slack", "discord", "web_push")
        for channel in (*channels, "email", "telegram"):
            db.execute("""INSERT INTO sentinel.notification_preferences
                          VALUES (%s, %s, %s, %s, 86400)""",
                       (self.ws, self.monitor, channel, channel in channels))

        def check(ok):
            record_result(db, self.ws, self.monitor, CheckResult(
                self.url, ok, 200 if ok else 503, 3.0, None if ok else "http_error"))

        check(False)
        self.assertEqual(simulate_batch(db, Mock(side_effect=TimeoutError)), 3)
        for enabled in (False, True):
            db.execute("""UPDATE sentinel.notification_preferences SET enabled=%s
                          WHERE monitor_id=%s AND channel IN ('slack','discord','web_push')""",
                       (enabled, self.monitor))
        check(True)
        # Advance the cancelled retries past their deadlines. No orphan recovery.
        db.execute("UPDATE sentinel.notification_outbox SET due_at=now()")
        sink = Mock()
        self.assertEqual(simulate_batch(db, sink), 0)
        sink.assert_not_called()
        self.assertCountEqual(db.execute("""
            SELECT channel, event, state, attempts FROM sentinel.notification_outbox
            WHERE channel IN ('slack','discord','web_push')
        """).fetchall(), [(c, "opened", "cancelled", 1) for c in channels])

        # Cancelled attempts must not consume the next incident's cooldown.
        for ok in (False, False, True, True):
            check(ok)
        for count in (3, 3, 0):
            self.assertEqual(simulate_batch(db, sink), count)
        self.assertCountEqual([call.args for call in sink.call_args_list],
                              [(c, event, self.monitor) for c in channels
                               for event in ("opened", "recovered")])

    def test_invalid_preview_does_not_block_other_channel(self):
        def render(channel, event, monitor):
            if channel == "telegram" and event == "opened":
                raise ValueError("Invalid fixture")

        self.assertEqual(simulate_batch(self.db, render), 2)
        self.assertEqual(simulate_batch(self.db, render), 2)
        self.assertEqual(simulate_batch(self.db, render), 0)
        self.assertEqual(self.db.execute("""
            SELECT channel, event, state, attempts FROM sentinel.notification_outbox
            ORDER BY channel, event
        """).fetchall(), [
            ("email", "opened", "simulated", 1),
            ("email", "recovered", "simulated", 1),
            ("telegram", "opened", "failed", 1),
            ("telegram", "recovered", "simulated", 1),
        ])

    def test_only_transient_failures_reschedule(self):
        db = self.db

        def render(channel, event, monitor):
            if channel == "telegram" and event == "opened":
                raise TimeoutError

        opening = """SELECT due_at FROM sentinel.notification_outbox
                     WHERE channel='telegram' AND event='opened'"""
        for attempt, seconds in enumerate((30, 60, 120), start=1):
            before = db.execute("SELECT clock_timestamp()").fetchone()[0]
            self.assertEqual(simulate_batch(db, render), 2 if attempt == 1 else 1)
            due = db.execute(opening).fetchone()[0]
            after = db.execute("SELECT clock_timestamp()").fetchone()[0]
            self.assertGreaterEqual((due - before).total_seconds(), seconds)
            self.assertLessEqual((due - after).total_seconds(), seconds)
            if attempt == 1:
                # Email can recover while Telegram waits.
                self.assertEqual(simulate_batch(db, render), 1)
            self.assertEqual(simulate_batch(db, render), 0)
            db.execute("""UPDATE sentinel.notification_outbox SET due_at=now()
                          WHERE channel='telegram' AND event='opened'""")

        last_due = db.execute(opening).fetchone()[0]
        self.assertEqual(simulate_batch(db, render), 1)
        self.assertEqual(db.execute(opening).fetchone()[0], last_due)
        self.assertEqual(simulate_batch(db, render), 1)
        self.assertEqual(simulate_batch(db, render), 0)

    def test_retry_limit(self):
        render = Mock(side_effect=ConnectionError)
        for attempt in range(4):
            self.db.execute("UPDATE sentinel.notification_outbox SET due_at=now()")
            self.assertEqual(simulate_batch(self.db, render), 2)
        self.assertEqual(self.db.execute("""
            SELECT attempts FROM sentinel.notification_outbox WHERE state='failed'
        """).fetchall(), [(4,), (4,)])
        self.assertEqual(simulate_batch(self.db), 2)
        self.assertEqual(simulate_batch(self.db), 0)

    def test_retry_and_recovery_order(self):
        db = self.db
        ws, monitor = db.execute("SELECT workspace_id, id FROM sentinel.monitors").fetchone()
        url = "https://demo.example"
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
