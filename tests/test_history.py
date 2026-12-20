from concurrent.futures import ThreadPoolExecutor
import contextlib
from datetime import datetime
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from sentinel.checker import CheckResult
from sentinel.history import read_history, save_result
from sentinel.__main__ import main


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "local" / "history.sqlite3"
        self.result = CheckResult("https://example.com/health", True, 200, 12.5, None)

    def rows(self):
        with sqlite3.connect(self.database) as connection:
            return connection.execute("SELECT * FROM checks ORDER BY id").fetchall()

    def test_append_survives_connection_reopen(self):
        self.assertEqual(save_result(self.result, database=self.database), 1)
        failure = CheckResult(self.result.url, False, None, 50, "timeout")
        self.assertEqual(save_result(failure, database=self.database), 2)
        rows = self.rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][2:], (self.result.url, 1, 200, 12.5, None))
        self.assertEqual(rows[1][3:], (0, None, 50, "timeout"))
        self.assertEqual(datetime.fromisoformat(rows[0][1]).utcoffset().total_seconds(), 0)

    def test_read_missing_history_does_not_create_files(self):
        self.assertEqual(read_history(database=self.database), [])
        self.assertFalse(self.database.parent.exists())

    def test_read_newest_first_with_limit_and_no_writes(self):
        save_result(self.result, database=self.database)
        save_result(CheckResult(self.result.url, False, 503, 20, "http_error"), database=self.database)
        before = self.database.read_bytes()
        rows = read_history(database=self.database, limit=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], 2)
        self.assertIs(rows[0]["healthy"], False)
        self.assertEqual(self.database.read_bytes(), before)

    def test_filter_is_applied_before_newest_first_limit(self):
        down = CheckResult(self.result.url, False, 503, 20, "http_error")
        for outcome in (down, self.result, down, self.result):
            save_result(outcome, database=self.database)
        before = self.database.read_bytes()
        rows = read_history(database=self.database, healthy=False, limit=2)
        self.assertEqual([row["id"] for row in rows], [3, 1])
        rows = read_history(database=self.database, healthy=True, limit=1)
        self.assertEqual([row["id"] for row in rows], [4])
        self.assertEqual(self.database.read_bytes(), before)

    def test_target_filter_is_exact_and_combines_with_status(self):
        target = "https://example.com/health"
        for url, healthy in [(target + "?ignored=a", False), (target + "/child", False),
                             (target, True), ("https://other.example.com/health", False)]:
            save_result(CheckResult(url, healthy, 200 if healthy else 503, 20, None),
                        database=self.database)
        self.assertEqual(
            [row["id"] for row in read_history(database=self.database, target=target, limit=2)],
            [3, 1],
        )
        self.assertEqual(
            [row["id"] for row in read_history(database=self.database, healthy=False, limit=1,
                                               target=target + "?ignored=b#fragment")],
            [1],
        )

    def test_invalid_target_is_rejected_even_without_saved_history(self):
        with self.assertRaises(ValueError):
            read_history(database=self.database, target="not a url")
        self.assertFalse(self.database.parent.exists())

    def test_filtered_history_cli_keeps_no_match_distinct_from_no_history(self):
        output = io.StringIO()
        with patch("sentinel.__main__.read_history", return_value=[]) as read, contextlib.redirect_stdout(output):
            self.assertEqual(main(["--history", "--status", "down"]), 0)
        read.assert_called_once_with(limit=20, healthy=False, target=None)
        self.assertIn("No saved checks match status DOWN.", output.getvalue())

    def test_invalid_read_limits_do_not_create_database(self):
        for limit in (0, 101, -1, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                read_history(database=self.database, limit=limit)
        self.assertFalse(self.database.exists())

    def test_corrupt_database_is_unchanged(self):
        self.database.parent.mkdir()
        self.database.write_bytes(b"not a sqlite database")
        before = self.database.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            read_history(database=self.database)
        self.assertEqual(self.database.read_bytes(), before)

    def test_summary_uses_selected_rows_only(self):
        save_result(self.result, database=self.database)
        save_result(CheckResult(self.result.url, False, 503, 10, None), database=self.database)
        save_result(CheckResult("https://other.example", True, 200, 1, None), database=self.database)
        output = io.StringIO()
        with patch("sentinel.__main__.read_history", side_effect=lambda **kw: read_history(database=self.database, **kw)), \
                patch("sentinel.__main__.check_url") as check, contextlib.redirect_stdout(output):
            args = ["--history", "--summary", "--target", self.result.url]
            self.assertEqual(main(args + ["--limit", "1", "--json"]), 0)
            self.assertEqual(json.loads(output.getvalue()), {"total": 1, "up": 0, "down": 1, "up_percent": 0})
            self.assertEqual(main(args), 0)
            self.assertIn("2 selected | 1 UP | 1 DOWN | 50.00% UP", output.getvalue())
            check.assert_not_called()

    def test_empty_summary_has_no_percentage(self):
        output = io.StringIO()
        with patch("sentinel.__main__.read_history", return_value=[]), contextlib.redirect_stdout(output):
            self.assertEqual(main(["--history", "--summary", "--json"]), 0)
        self.assertIsNone(json.loads(output.getvalue())["up_percent"])

    def test_invalid_mode_options_fail_before_io(self):
        with patch("sentinel.__main__.serve_dashboard") as serve, patch("sentinel.__main__.read_history") as read, \
                patch("sentinel.__main__.check_url") as check, contextlib.redirect_stderr(io.StringIO()):
            for args in (["--history", "--timeout", "1"], ["--dashboard", "--timeout", "0"],
                         ["--history", ""], ["--dashboard", ""], [self.result.url, "--summary"]):
                with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)
            serve.assert_not_called()
            read.assert_not_called()
            check.assert_not_called()

    def test_history_cli_never_checks_network_or_saves(self):
        output = io.StringIO()
        with patch("sentinel.__main__.check_url") as check, patch("sentinel.__main__.save_result") as save, patch("sentinel.__main__.read_history", return_value=[]) as read, contextlib.redirect_stdout(output):
            self.assertEqual(main(["--history", "--json", "--limit", "5"]), 0)
        check.assert_not_called()
        save.assert_not_called()
        read.assert_called_once_with(limit=5, healthy=None, target=None)
        self.assertEqual(output.getvalue().strip(), "[]")

    def test_history_cli_conflicts_are_rejected_without_network(self):
        for args in (["--history", self.result.url], ["--history", "--save"], [self.result.url, "--limit", "2"], [self.result.url, "--status", "down"],
                     ["--dashboard", "--status", "up"], [self.result.url, "--target", self.result.url], []):
            with self.subTest(args=args), patch("sentinel.__main__.check_url") as check, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(args)
                self.assertEqual(caught.exception.code, 2)
                check.assert_not_called()

    def test_history_cli_error_does_not_expose_database_details(self):
        output = io.StringIO()
        with patch("sentinel.__main__.read_history", side_effect=sqlite3.DatabaseError("private path")), contextlib.redirect_stderr(output):
            self.assertEqual(main(["--history"]), 2)
        self.assertNotIn("private path", output.getvalue())
        self.assertIn("could not be read", output.getvalue())

    def test_history_cli_text_shows_saved_result(self):
        save_result(self.result, database=self.database)
        output = io.StringIO()
        with patch("sentinel.__main__.read_history", return_value=read_history(database=self.database)), contextlib.redirect_stdout(output):
            self.assertEqual(main(["--history"]), 0)
        self.assertIn("UP https://example.com/health", output.getvalue())

    def test_query_and_fragment_are_not_stored(self):
        result = CheckResult("https://example.com/path?token=secret#private", True, 200, 1, None)
        save_result(result, database=self.database)
        self.assertEqual(self.rows()[0][2], "https://example.com/path")
        self.assertNotIn(b"secret", self.database.read_bytes())

    def test_invalid_credentials_do_not_create_database(self):
        result = CheckResult("https://user:secret@example.com", False, None, 1, None)
        with self.assertRaises(ValueError):
            save_result(result, database=self.database)
        self.assertFalse(self.database.exists())

    def test_concurrent_appends_preserve_all_rows(self):
        save_result(self.result, database=self.database)
        with ThreadPoolExecutor(max_workers=4) as executor:
            ids = list(executor.map(lambda _: save_result(self.result, database=self.database), range(8)))
        self.assertEqual(len(set(ids)), 8)
        self.assertEqual(len(self.rows()), 9)

    def test_failed_write_preserves_existing_history(self):
        save_result(self.result, database=self.database)
        with patch("sentinel.history.sqlite3.connect", side_effect=sqlite3.OperationalError("private details")):
            with self.assertRaises(sqlite3.OperationalError):
                save_result(self.result, database=self.database)
        self.assertEqual(len(self.rows()), 1)

    def test_cli_without_save_has_no_storage_side_effect(self):
        with patch("sentinel.__main__.check_url", return_value=self.result), patch("sentinel.__main__.save_result") as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([self.result.url]), 0)
            save.assert_not_called()
        self.assertFalse(self.database.exists())

    def test_cli_save_failure_is_sanitized_and_not_retried(self):
        error = io.StringIO()
        with patch("sentinel.__main__.check_url", return_value=self.result) as check, patch("sentinel.__main__.save_result", side_effect=sqlite3.OperationalError("private details")), contextlib.redirect_stderr(error):
            self.assertEqual(main([self.result.url, "--save"]), 2)
        check.assert_called_once()
        self.assertIn("not retried", error.getvalue())
        self.assertNotIn("private details", error.getvalue())

    def test_cli_save_success_keeps_json_format(self):
        output = io.StringIO()
        with patch("sentinel.__main__.check_url", return_value=self.result), patch("sentinel.__main__.save_result") as save, contextlib.redirect_stdout(output):
            self.assertEqual(main([self.result.url, "--save", "--json"]), 0)
            save.assert_called_once_with(self.result)
        self.assertIn('"healthy": true', output.getvalue())


if __name__ == "__main__":
    unittest.main()
