import unittest
from sentinel.notifications import preview


class PreviewTests(unittest.TestCase):
    def test_telegram_and_email(self):
        for event in ("opened", "recovered"):
            body = preview("telegram", event, "demo")["text"]
            message = preview("email", event, "demo")
            self.assertEqual(message.get_content().strip(), body)
            self.assertIn(event, message["Subject"])
            self.assertIsNone(message["To"])

    def test_unknown(self):
        for pair in [("sms", "opened"), ("email", "unknown")]:
            with self.assertRaises(ValueError):
                preview(*pair, "demo")
