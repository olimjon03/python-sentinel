from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StaticDemoTests(unittest.TestCase):
    def test_demo_assets_are_local_and_fixture_matches(self):
        demo = ROOT / 'docs' / 'demo'
        self.assertEqual((demo / 'demo_history.mjs').read_bytes(),
                         (ROOT / 'sentinel' / 'demo_history.mjs').read_bytes())
        page = (demo / 'index.html').read_text()
        self.assertIn('src="./app.mjs"', page)
        self.assertIn('synthetic', page)
        self.assertIn("from './demo_history.mjs'", (demo / 'app.mjs').read_text())
        self.assertNotIn('fetch(', (demo / 'app.mjs').read_text())
