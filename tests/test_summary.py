import unittest

from sentinel.summary import summarize_history


class SummaryTests(unittest.TestCase):
    def test_empty_sample(self):
        self.assertEqual(summarize_history([]), dict(total=0, up=0, down=0, up_percent=None))

    def test_mixed_sample_rounds_and_omits_private_fields(self):
        rows = [{"healthy": state, "url": "private"} for state in (True, False, True)]
        self.assertEqual(summarize_history(rows), dict(total=3, up=2, down=1, up_percent=66.67))

    def test_all_up_or_down(self):
        for state in (False, True):
            self.assertEqual(summarize_history([{"healthy": state}])["up_percent"], 100 if state else 0)
