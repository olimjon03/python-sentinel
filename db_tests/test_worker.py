from contextlib import nullcontext
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import psycopg

from sentinel.checker import CheckResult
from sentinel.postgres import create_workspace, create_monitor, recent_results
from sentinel.worker import run_check, tick


class WorkerTests(unittest.TestCase):
    def setUp(self):
        db = self.db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        root = Path(__file__).resolve().parents[1] / "migrations"
        for path in sorted(root.glob("00[1-5]_*.sql")):
            db.execute(path.read_text())
        self.enterContext(patch.dict(os.environ, SENTINEL_ALLOWED_IPV4="93.184.216.34"))
        self.enterContext(patch("sentinel.worker.connect", return_value=nullcontext(db)))
        self.send = self.enterContext(patch.object(run_check, "apply_async"))
        self.ws = create_workspace(db, "Test")
        self.url = "https://service.example"
        db.execute("INSERT INTO sentinel.approved_targets(workspace_id,target) VALUES (%s,%s)",
                   (self.ws, self.url))
        self.check = self.enterContext(patch("sentinel.worker.check_monitor"))
        self.check.return_value = CheckResult(self.url, False, None, 10000, "timeout")

    def test_intervals_and_duplicate_delivery(self):
        for seconds in (30, 60, 300, 600):
            monitor = create_monitor(self.db, self.ws, self.url, seconds)
            args = str(self.ws), str(monitor)
            self.assertEqual(run_check(*args), "skipped")
            self.db.execute("UPDATE sentinel.monitors SET paused=false WHERE id=%s", (monitor,))
            self.assertEqual(tick(), 1)
            self.send.assert_called_with(args=args, expires=25)
            self.assertEqual(run_check(*args), "saved")
            self.assertEqual(run_check(*args), "skipped")
            self.assertEqual(tick(), 0)
            rows = recent_results(self.db, self.ws, monitor)
            self.assertEqual([r["error"] for r in rows], ["timeout"])
            self.db.execute("""UPDATE sentinel.monitors SET last_started_at =
                now() - make_interval(secs => interval_seconds + 1) WHERE id=%s""", (monitor,))
            self.assertEqual(tick(), 1)
            self.db.execute("UPDATE sentinel.monitors SET paused=true WHERE id=%s", (monitor,))
            self.assertEqual(run_check(*args), "skipped")
        self.assertEqual(self.check.call_count, 4)

    def test_empty_allowlist_disables_dispatch(self):
        with patch.dict(os.environ, SENTINEL_ALLOWED_IPV4=""):
            self.assertEqual(tick(), 0)
            self.assertEqual(run_check(str(self.ws), str(self.ws)), "disabled")
        self.send.assert_not_called()
        self.check.assert_not_called()
