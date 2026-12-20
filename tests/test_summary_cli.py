"""Run the real CLI against disposable project-local history."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from sentinel.checker import CheckResult
from sentinel.history import save_result


class SummaryCommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = Path(__file__).resolve().parents[1] / "sentinel"
        package = self.root / "sentinel"
        package.mkdir()
        for module in source.glob("*.py"):
            shutil.copyfile(module, package / module.name)
        self.database = self.root / ".sentinel" / "history.sqlite3"

    def summary(self, *args):
        result = subprocess.run(
            [sys.executable, "-E", "-S", "-m", "sentinel", "--history", "--summary", *args],
            cwd=self.root, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout.strip()

    def test_empty_summary_never_initializes_storage(self):
        self.assertEqual(self.summary(), "No saved checks match the selection.")
        self.assertEqual(json.loads(self.summary("--json")),
                         dict(total=0, up=0, down=0, up_percent=None))
        self.assertFalse(self.database.parent.exists())

    def test_filtered_formats_agree_and_preserve_database(self):
        target = "https://service.example/health"
        for url, code in [(target, 200), (target, 503), (target, 204),
                          ("https://other.example", 503)]:
            save_result(CheckResult(url, code < 400, code, 12.0, None), database=self.database)
        before = self.database.read_bytes()
        args = ("--target", target + "?ignored=1#fragment", "--limit", "2")
        self.assertEqual(self.summary(*args), "2 selected | 1 UP | 1 DOWN | 50.00% UP")
        self.assertEqual(json.loads(self.summary(*args, "--json")),
                         dict(total=2, up=1, down=1, up_percent=50.0))
        self.assertEqual(self.summary(*args, "--status", "down"),
                         "1 selected | 0 UP | 1 DOWN | 0.00% UP")
        self.assertEqual(self.database.read_bytes(), before)
