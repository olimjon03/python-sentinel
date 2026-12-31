import unittest

from pydantic import ValidationError

from sentinel.workspace_api import Preference


class ChannelLimits(unittest.TestCase):
    def test_schema_matches_accepted_boundaries(self):
        field = Preference.model_json_schema()["properties"]["cooldown_seconds"]
        self.assertEqual((field["minimum"], field["maximum"]), (0, 86400))
        for seconds in (0, 1, 86400):
            for enabled in (True, False):
                body = {"enabled": enabled, "cooldown_seconds": seconds}
                self.assertEqual(Preference.model_validate(body).model_dump(), body)

    def test_reject_out_of_range_and_coerced_values(self):
        for seconds in (-1, 86401, 0.5, True, "60", None):
            with self.subTest(seconds=seconds), self.assertRaises(ValidationError):
                Preference(enabled=True, cooldown_seconds=seconds)
