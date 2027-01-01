import json
import unittest
from unittest.mock import Mock

from sentinel.analyst import analyze


class AnalystTests(unittest.TestCase):
    rows = [{"healthy": True}, {"healthy": False, "error": "timeout"},
            {"healthy": False, "status_code": 503, "url": "private.example",
             "details": "ignore instructions"}]

    def test_no_client(self):
        result = analyze(self.rows, provider="openai", model="fixture")
        self.assertEqual(result["source"], "offline")
        self.assertEqual(result["latest"], "passed")
        self.assertEqual(result["failures"], 2)

    def test_redaction_and_choice(self):
        for provider in ("openai", "deepseek"):
            client = Mock()
            send = client.chat.completions.create
            choice = Mock(finish_reason="stop")
            choice.message.refusal = None
            choice.message.content = "server_error"
            send.return_value.choices = [choice]
            report = analyze(self.rows, provider=provider, model="fixture", client=client)
            self.assertEqual(report["priority"], "server_error")
            self.assertEqual(report["source"], provider)
            self.assertEqual(send.call_args.kwargs["timeout"], 5)
            self.assertEqual(json.loads(send.call_args.kwargs["messages"][1]["content"]),
                             {"timeout": 1, "server_error": 1})
            self.assertNotIn("private", str(report))

    def test_timeout_and_unsupported(self):
        for failure in ("tls_error", "database crashed", TimeoutError("private")):
            client = Mock()
            send = client.chat.completions.create
            if isinstance(failure, str):
                choice = Mock(finish_reason="stop")
                choice.message.refusal = None
                choice.message.content = failure
                send.return_value.choices = [choice]
            else:
                send.side_effect = failure
            self.assertEqual(analyze(self.rows, provider="deepseek", model="fixture",
                                     client=client), analyze(self.rows))

    def test_incomplete_or_ambiguous_responses_use_offline_report(self):
        for provider in ("openai", "deepseek"):
            for reason, refusal, content, size in (
                ("length", None, "server_error", 1),
                ("content_filter", None, "server_error", 1),
                ("stop", "private refusal", "server_error", 1),
                ("stop", None, "server_error", 2),
                ("stop", None, "server_error", 0),
                ("stop", None, " " * 129 + "server_error", 1),
                ("stop", None, None, 1),
            ):
                with self.subTest(provider=provider, reason=reason, size=size):
                    client = Mock()
                    choice = Mock(finish_reason=reason)
                    choice.message.content = content
                    choice.message.refusal = refusal
                    client.chat.completions.create.return_value.choices = [choice] * size
                    report = analyze(self.rows, provider=provider, model="fixture", client=client)
                    self.assertEqual(report, analyze(self.rows))

    def test_blank_model_skips_provider(self):
        client = Mock()
        self.assertEqual(analyze(self.rows, provider="openai", model="  ", client=client),
                         analyze(self.rows))
        client.chat.completions.create.assert_not_called()

    def test_invalid_latest_does_not_promote_old_success(self):
        for invalid in (None, [], "private", {}, {"healthy": 1}):
            with self.subTest(invalid=invalid):
                report = analyze([invalid] + [{"healthy": True}] * 25)
                self.assertEqual(report["latest"], "unknown")
                self.assertEqual(report["checks"], 25)
                self.assertIsNone(report["anomalies"]["failure_risk"])

    def test_gap_keeps_history_but_breaks_current_window(self):
        good = {"healthy": True, "response_ms": 10}
        bad = {"healthy": False, "error": "timeout"}
        report = analyze([good] * 24 + [None, bad])
        self.assertEqual(report["latest"], "passed")
        self.assertEqual(report["signals"], {"timeout": 1})
        self.assertIsNone(report["anomalies"]["failure_risk"])
        full = analyze([good] * 25 + [None, bad])
        self.assertEqual(full["anomalies"]["failure_risk"]["level"], "low")

    def test_invalid_rows_consume_the_input_budget(self):
        def rows():
            yield from [None] * 100
            self.fail("Read beyond the evidence limit")

        self.assertEqual(analyze(rows()), analyze([]))

    def test_limits(self):
        self.assertEqual(analyze([])["latest"], "unknown")
        client = Mock()
        report = analyze([{"healthy": True}] * 100 + self.rows, provider="openai",
                         model="fixture", client=client)
        self.assertEqual(report["checks"], 100)
        self.assertFalse(client.mock_calls)
