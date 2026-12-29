import os
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg

from sentinel.checker import CheckResult
from sentinel.postgres import acknowledge_incident, create_workspace, create_monitor, record_result


class AcknowledgementTests(unittest.TestCase):
    def test_retry_does_not_rewrite_incident(self):
        db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        for path in sorted((Path(__file__).resolve().parents[1] / "migrations").glob("00[1-9]_*.sql")):
            db.execute(path.read_text())
        ws = create_workspace(db, "Fixture")
        url = "https://demo.example"
        monitor = create_monitor(db, ws, url)
        record_result(db, ws, monitor, CheckResult(url, False, 503, 3.0, "http_error"))
        incident, = db.execute("SELECT id FROM sentinel.incidents").fetchone()
        self.assertIsNone(acknowledge_incident(db, uuid4(), monitor, incident))
        self.assertIsNone(acknowledge_incident(db, ws, uuid4(), incident))
        stamp = acknowledge_incident(db, ws, monitor, incident)
        self.assertIsNotNone(stamp)
        query = "SELECT ctid FROM sentinel.incidents WHERE id=%s"
        version = db.execute(query, (incident,)).fetchone()
        self.assertEqual(acknowledge_incident(db, ws, monitor, incident), stamp)
        self.assertEqual(db.execute(query, (incident,)).fetchone(), version)
        record_result(db, ws, monitor, CheckResult(url, True, 200, 3.0, None))
        self.assertIsNone(acknowledge_incident(db, ws, monitor, incident))
        self.assertEqual(db.execute("SELECT acknowledged_at FROM sentinel.incidents").fetchone(), (stamp,))
