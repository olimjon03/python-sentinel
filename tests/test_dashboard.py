from functools import partial
from http.client import HTTPConnection
import json
import contextlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from sentinel.checker import CheckResult
from sentinel.dashboard import DashboardHandler, HTTPServer
from sentinel.history import read_history, save_result
from sentinel.__main__ import main


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), DashboardHandler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path="/", *, method="GET", headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        result = response.status, {key.lower(): value for key, value in response.getheaders()}, response.read()
        connection.close()
        return result

    def test_dashboard_is_local_read_only_page(self):
        status, headers, body = self.request()
        self.assertEqual(status, 200)
        self.assertIn(b"Check history", body)
        self.assertIn(b"does not make network requests", body)
        self.assertIn(b"Search website", body)
        self.assertIn(b"id=\"state-filter\"", body)
        self.assertIn(b"Show outage demo", body)
        self.assertIn(b"Six sample checks show an outage followed by recovery", body)
        self.assertIn(b'src="/dashboard.js"', body)
        self.assertNotIn(b"<script>", body)
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])
        self.assertIn("script-src 'self'", headers["content-security-policy"])
        self.assertNotIn("script-src 'unsafe-inline'", headers["content-security-policy"])

    def test_serves_dashboard_javascript_from_same_origin(self):
        status, headers, body = self.request("/dashboard.js")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "text/javascript; charset=utf-8")
        self.assertIn(b"addEventListener('click'", body)
        self.assertIn(b"createDemoHistory", body)

    def test_serves_synthetic_demo_module(self):
        status, headers, body = self.request("/demo-history.mjs")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "text/javascript; charset=utf-8")
        self.assertIn(b"Synthetic outage and recovery rows", body)

    def test_api_reads_local_history_only(self):
        expected = [{"id": 1, "url": "https://example.com", "healthy": True}]
        with patch("sentinel.dashboard.read_history", return_value=expected) as read:
            status, headers, body = self.request("/api/history?limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), expected)
        self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
        read.assert_called_once_with(limit=5)

    def test_missing_history_is_an_empty_list(self):
        with patch("sentinel.dashboard.read_history", return_value=[]):
            status, _, body = self.request("/api/history")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), [])

    def test_reports_latest_sqlite_results_without_changing_history(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "history.sqlite3"
            older = save_result(CheckResult("https://example.test/old", True, 200, 10, None), database=database)
            down = save_result(CheckResult("https://example.test/health", False, None, 25, "Timed out"), database=database)
            recovered = save_result(CheckResult("https://example.test/health", True, 200, 15, None), database=database)
            baseline = database.read_bytes()
            with patch("sentinel.dashboard.read_history", new=partial(read_history, database=database)):
                status, _, body = self.request("/api/history?limit=2")
            self.assertEqual(status, 200)
            rows = json.loads(body)
            self.assertEqual([row["id"] for row in rows], [recovered, down])
            self.assertEqual([row["healthy"] for row in rows], [True, False])
            self.assertEqual(rows[1]["error"], "Timed out")
            self.assertEqual(database.read_bytes(), baseline)
            self.assertEqual([row["id"] for row in read_history(database=database)], [recovered, down, older])

    def test_corrupt_sqlite_history_returns_a_read_error(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "history.sqlite3"
            database.write_bytes(b"not a SQLite database")
            with patch("sentinel.dashboard.read_history", new=partial(read_history, database=database)):
                status, _, body = self.request("/api/history")
            self.assertEqual(status, 500)
            self.assertEqual(body, b"Local history could not be read.")
            self.assertEqual(database.read_bytes(), b"not a SQLite database")

    def test_rejects_foreign_host_and_origin(self):
        status, _, _ = self.request("/api/history", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)
        origin = f"http://evil.example:{self.server.server_port}"
        status, _, _ = self.request("/api/history", headers={"Origin": origin})
        self.assertEqual(status, 403)

    def test_rejects_ambiguous_or_out_of_range_limits(self):
        for query in ("limit=0", "limit=101", "limit=1&limit=2", "other=1", "limit=abc"):
            with self.subTest(query=query):
                status, _, _ = self.request(f"/api/history?{query}")
                self.assertEqual(status, 400)

    def test_post_is_not_supported(self):
        status, headers, _ = self.request("/api/history", method="POST")
        self.assertEqual(status, 405)
        self.assertEqual(headers["allow"], "GET")

    def test_unknown_routes_are_not_served(self):
        status, _, _ = self.request("/private")
        self.assertEqual(status, 404)

    def test_cli_starts_dashboard_with_configured_port(self):
        with patch("sentinel.__main__.serve_dashboard") as serve:
            self.assertEqual(main(["--dashboard", "--port", "0"]), 0)
        serve.assert_called_once_with(0)

    def test_dashboard_cli_conflicts_are_rejected(self):
        for arguments in (("--dashboard", "https://example.com"), ("--dashboard", "--history")):
            with self.subTest(arguments=arguments), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as result:
                    main(list(arguments))
                self.assertEqual(result.exception.code, 2)

    def test_port_requires_dashboard_mode(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            main(["--port", "8765"])
        self.assertEqual(result.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
