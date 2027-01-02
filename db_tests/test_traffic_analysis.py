from contextlib import nullcontext
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg

from sentinel.checker import CheckResult
from sentinel.postgres import create_monitor, create_workspace, record_result
from sentinel.workspace_api import install_routes


class TrafficAnalysis(unittest.TestCase):
    def test_completed_minutes_and_probe_failures(self):
        db = psycopg.connect(os.environ["SENTINEL_TEST_DSN"])
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        for path in sorted((Path(__file__).resolve().parents[1] / "migrations").glob("*.sql")):
            db.execute(path.read_text())
        ws = create_workspace(db, "Traffic fixture")
        url = "https://demo.example"
        monitor = create_monitor(db, ws, url)
        base = f"/workspaces/{ws}/monitors/{monitor}"
        app = FastAPI()
        with patch.dict(os.environ, SENTINEL_DATABASE_URL="dbname=postgres",
                        SENTINEL_SUPABASE_URL="https://fixture.supabase.co",
                        SENTINEL_SUPABASE_PUBLISHABLE_KEY="sb_publishable_fixture"):
            install_routes(app)
        self.enterContext(patch("sentinel.workspace_api.psycopg.connect", return_value=nullcontext(db)))
        self.enterContext(patch("sentinel.workspace_api.require_key"))
        client = self.enterContext(TestClient(app, headers={"Authorization": "Bearer snt_fixture"}))
        # Keep one transaction so the minute boundary cannot move during the test.
        now, = db.execute("SELECT floor(extract(epoch FROM transaction_timestamp())/60)::bigint").fetchone()

        def put(age, count, status=200):
            response = client.put(base + "/traffic", json={"minute": now - age, "requests": count})
            self.assertEqual(response.status_code, status, response.text)

        def signals():
            response = client.get(base + "/analysis")
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()["anomalies"]

        for ms in [100.0] * 20 + [350.0] * 5:
            record_result(db, ws, monitor, CheckResult(url, True, 200, ms, None))
        put(0, 10, 422)
        put(61, 10, 422)
        for age in range(26, 0, -1):
            if age != 3:
                put(age, 100 if age > 5 else 0)
        partial = signals()
        self.assertIsNone(partial["requests_per_minute"])
        self.assertEqual(partial["latency_ms"]["direction"], "high")
        self.assertEqual(partial["failure_risk"]["level"], "low")

        put(3, 0)
        put(3, 0)
        put(3, 500, 409)
        drop = {"baseline": 100, "recent": 0, "direction": "low"}
        self.assertEqual(signals()["requests_per_minute"], drop)
        for level in ("elevated", "elevated", "high"):
            record_result(db, ws, monitor, CheckResult(url, False, 503, 5.0, "http_error"))
            report = signals()
            self.assertEqual(report["failure_risk"]["level"], level)
            self.assertIsNone(report["latency_ms"])
            self.assertEqual(report["requests_per_minute"], drop)
