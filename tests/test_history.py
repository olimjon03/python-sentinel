from concurrent.futures import ThreadPoolExecutor
import contextlib
from datetime import datetime
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from sentinel.checker import CheckResult
from sentinel.history import save_result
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
