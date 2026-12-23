"""Use a disposable database. Every test rolls back its own schema and data."""
import os
from pathlib import Path
import unittest

import psycopg

from sentinel.checker import CheckResult
from sentinel.postgres import create_monitor, create_workspace, recent_results, record_result

MIGRATION = Path(__file__).resolve().parents[1] / "migrations/001_monitoring.sql"
TARGET = "https://demo.example/health"


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        for path in sorted(MIGRATION.parent.glob("00[1-5]_*.sql")):
            self.db.execute(path.read_text())
        self.workspace = create_workspace(self.db, "Demo")
        self.monitor = create_monitor(self.db, self.workspace, TARGET)
        self.up = CheckResult(TARGET, True, 200, 3.0, None)

    def test_round_trip(self):
        args = self.db, self.workspace, self.monitor
        self.assertTrue(self.db.execute("SELECT paused FROM sentinel.monitors").fetchone()[0])
        record_result(*args, self.up)
        last = record_result(*args, CheckResult(TARGET, False, None, 42.5, "timeout"))
        rows = recent_results(*args, limit=1)
        self.assertEqual([row["id"] for row in rows], [last])
        self.assertEqual(rows[0]["error"], "timeout")
        self.assertEqual([r["healthy"] for r in recent_results(*args)], [False, True])

    def test_workspace_boundary(self):
        other = create_workspace(self.db, "Other")
        record_result(self.db, self.workspace, self.monitor, self.up)
        self.assertEqual(recent_results(self.db, other, self.monitor), [])
        with self.assertRaises(ValueError):
            record_result(self.db, other, self.monitor, self.up)
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            self.db.execute(
                """INSERT INTO sentinel.results
                   (workspace_id, monitor_id, healthy, status_code, response_ms)
                   VALUES (%s, %s, true, 200, 1)""", (other, self.monitor))

    def test_invalid_inputs_and_rollback(self):
        with self.assertRaises(ValueError):
            create_monitor(self.db, self.workspace, TARGET + "?key=fixture")
        with self.assertRaises(psycopg.errors.CheckViolation):
            create_monitor(self.db, self.workspace, TARGET, 17)
        self.db.rollback()
        self.assertIsNone(self.db.execute("SELECT to_regnamespace('sentinel')").fetchone()[0])
