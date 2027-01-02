from datetime import datetime, timedelta, timezone
from random import Random
import unittest

from sentinel.analyst import analyze


class Anomalies(unittest.TestCase):
    def test_synthetic_holdout(self):
        rng = Random(142)
        for scale, expected in [(1, "stable"), (3, "high"), (0.2, "low")]:
            for _ in range(30):
                baseline = [rng.uniform(90, 110) for _ in range(20)]
                held_out = [rng.uniform(90, 110)*scale for _ in range(5)]
                rows = [dict(healthy=True, response_ms=x, requests_per_minute=x)
                        for x in held_out + baseline]
                signals = analyze(rows)["anomalies"]
                for key in ("latency_ms", "requests_per_minute"):
                    self.assertEqual(signals[key]["direction"], expected)
                    self.assertTrue(90 <= signals[key]["baseline"] <= 110)

    def test_probe_gap_is_not_application_traffic(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = [dict(healthy=i >= 3, checked_at=start-timedelta(minutes=i+2*min(i, 5)))
                for i in range(26)]
        result = analyze(rows)["anomalies"]
        self.assertEqual(result["probes_per_minute"]["direction"], "low")
        self.assertIsNone(result["requests_per_minute"])
        self.assertEqual(result["failure_risk"]["level"], "high")

    def test_sparse_and_invalid(self):
        self.assertFalse(any(analyze([{"healthy": True}]*24)["anomalies"].values()))
        rows = [{"healthy": True, "response_ms": float("nan")}] * 25
        self.assertIsNone(analyze(rows)["anomalies"]["latency_ms"])

    def test_probe_cadence_across_clock_changes(self):
        from zoneinfo import ZoneInfo

        zone = ZoneInfo("America/New_York")
        for month, day, hour in ((3, 8, 7), (11, 1, 6)):
            with self.subTest(month=month):
                start = datetime(2026, month, day, hour, 2, tzinfo=timezone.utc)
                rows = [{"healthy": True, "checked_at": (start - timedelta(minutes=i)).astimezone(zone)}
                        for i in range(26)]
                cadence = analyze(rows)["anomalies"]["probes_per_minute"]
                self.assertEqual(cadence, {"baseline": 1, "recent": 1, "direction": "stable"})

    def test_invalid_probe_order_keeps_other_metrics(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        for timestamp in (start, start + timedelta(seconds=1), start.replace(tzinfo=None)):
            rows = [{"healthy": True, "response_ms": 100, "checked_at": start - timedelta(minutes=i)}
                    for i in range(26)]
            rows[1]["checked_at"] = timestamp
            result = analyze(rows)["anomalies"]
            self.assertIsNone(result["probes_per_minute"])
            self.assertEqual(result["latency_ms"]["direction"], "stable")

    def test_decimal_latency_boundary(self):
        for ms, direction in ((60.149, "stable"), (60.15, "high"),
                              (20.051, "stable"), (20.05, "low")):
            with self.subTest(ms=ms):
                rows = [{"healthy": True, "response_ms": x}
                        for x in [ms] * 5 + [40.1] * 20]
                result = analyze(rows)["anomalies"]["latency_ms"]
                self.assertEqual(result["direction"], direction)

    def test_short_bursts_and_variable_history(self):
        for recent, history, expected in (
            ([10000, 10000, 100, 100, 100], [100] * 20, "stable"),
            ([0, 0, 100, 100, 100], [100] * 20, "stable"),
            ([150] * 5, [90, 110] * 10, "stable"),
            ([160] * 5, [90, 110] * 10, "high"),
            ([40] * 5, [90, 110] * 10, "low"),
        ):
            with self.subTest(recent=recent):
                rows = [{"healthy": True, "response_ms": x, "requests_per_minute": x}
                        for x in recent + history]
                result = analyze(rows)["anomalies"]
                for metric in ("latency_ms", "requests_per_minute"):
                    self.assertEqual(result[metric]["direction"], expected)
