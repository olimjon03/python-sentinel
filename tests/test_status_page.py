import unittest

from sentinel.status_page import render


class StatusTests(unittest.TestCase):
    def test_snapshot(self):
        page = render([("Website", "Operational", []), ("API", "Disrupted", ["Ongoing"])])
        self.assertEqual(page.count("<section>"), 2)
        self.assertIn("No incidents recorded", page)
        self.assertIn("Ongoing", page)

    def test_escape(self):
        page = render([("<script>", '"><script>', ["<script>"])])
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
