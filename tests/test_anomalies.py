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
