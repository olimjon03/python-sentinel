from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class StaticDemoTests(unittest.TestCase):
    def test_export_starts_in_demo_mode_and_preserves_an_existing_export(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / "demo"
            command = [sys.executable, "-m", "sentinel.static_demo", str(output)]
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual({p.name for p in output.iterdir()},
                             {"index.html", "dashboard.js", "demo-history.mjs"})
            page = (output / "index.html").read_text()
            self.assertIn("<body data-static-demo>", page)
            self.assertIn("Synthetic sample only", page)
            self.assertIn("connect-src 'none'", page)
            self.assertIn('src="./dashboard.js"', page)
            self.assertNotIn('id="refresh"', page)
            self.assertNotIn('id="demo-toggle"', page)
            self.assertFalse((output / ".sentinel").exists())
            (output / "index.html").write_text("keep")
            duplicate = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(duplicate.returncode, 2)
            self.assertIn("already exists", duplicate.stderr)
            self.assertEqual((output / "index.html").read_text(), "keep")
