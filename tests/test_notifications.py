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

    def test_optional_channels(self):
        for event in ("opened", "recovered"):
            text = preview("slack", event, "demo")["text"]
            discord = preview("discord", event, "demo")
            self.assertEqual(discord["content"], text)
            self.assertEqual(discord["allowed_mentions"]["parse"], [])
            self.assertEqual(preview("web_push", event, "demo")["body"], text)
