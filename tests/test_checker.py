import contextlib
import io
import ssl
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from sentinel.checker import NoRedirect, check_url, validate_url
from sentinel.__main__ import main


class CheckerTests(unittest.TestCase):
    def opener(self, status=200, error=None):
        mock = MagicMock()
        mock.open.return_value.__enter__.return_value.status = status
        if error:
            mock.open.side_effect = error
        return mock

    def test_success_and_no_body_read(self):
        opener = self.opener()
        with patch("sentinel.checker.build_opener", return_value=opener):
            result = check_url("https://example.com/health", timeout=3)
        self.assertTrue(result.healthy)
        self.assertEqual(result.status_code, 200)
        self.assertGreaterEqual(result.response_ms, 0)
        opener.open.assert_called_once()
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 3)
        opener.open.return_value.__enter__.return_value.read.assert_not_called()

    def test_http_failure_is_closed_and_not_retried(self):
        body = io.BytesIO()
        error = HTTPError("https://example.com", 503, "Unavailable", {}, body)
        opener = self.opener(error=error)
        with patch("sentinel.checker.build_opener", return_value=opener):
            result = check_url("https://example.com")
        self.assertFalse(result.healthy)
        self.assertEqual(result.error, "http_error")
        self.assertEqual(result.status_code, 503)
        self.assertTrue(body.closed)
        opener.open.assert_called_once()

    def test_redirect_is_reported_without_following(self):
        error = HTTPError("https://example.com", 302, "Found", {}, None)
        with patch("sentinel.checker.build_opener", return_value=self.opener(error=error)):
            result = check_url("https://example.com")
        self.assertEqual(result.status_code, 302)
        self.assertTrue(result.healthy)
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "http://other"))

    def test_timeouts(self):
        for error in (TimeoutError("secret"), URLError(TimeoutError("secret"))):
            with self.subTest(error=type(error).__name__):
                with patch("sentinel.checker.build_opener", return_value=self.opener(error=error)):
                    result = check_url("https://example.com")
                self.assertEqual(result.error, "timeout")
                self.assertFalse(result.healthy)

    def test_tls_error(self):
        with patch("sentinel.checker.build_opener", return_value=self.opener(error=URLError(ssl.SSLError("private")))):
            self.assertEqual(check_url("https://example.com").error, "tls_error")

    def test_connection_errors_are_sanitized(self):
        with patch("sentinel.checker.build_opener", return_value=self.opener(error=URLError("private-token"))):
            result = check_url("https://example.com?key=secret#fragment")
        self.assertEqual(result.url, "https://example.com")
        self.assertEqual(result.error, "connection_error")
        self.assertNotIn("secret", str(result.to_dict()))
        self.assertNotIn("private-token", str(result.to_dict()))

    def test_invalid_urls_never_open_network(self):
        urls = ["file:///etc/passwd", "ftp://example.com", "https://", "https://user:pass@example.com", "https://example.com:bad", "https://example.com:0", "https://exam ple.com", "https://example.com\n"]
        with patch("sentinel.checker.build_opener") as opener:
            for url in urls:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    validate_url(url)
            opener.assert_not_called()

    def test_invalid_timeouts_never_open_network(self):
        with patch("sentinel.checker.build_opener") as opener:
            for timeout in (0, -1, 61, float("nan")):
                with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                    check_url("https://example.com", timeout)
            opener.assert_not_called()

    def test_cli_json_success(self):
        output = io.StringIO()
        with patch("sentinel.checker.build_opener", return_value=self.opener()), contextlib.redirect_stdout(output):
            code = main(["https://example.com", "--json"])
        self.assertEqual(code, 0)
        self.assertIn('"healthy": true', output.getvalue())

    def test_cli_failure_exit_code(self):
        with patch("sentinel.checker.build_opener", return_value=self.opener(error=TimeoutError())), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["https://example.com"]), 1)


if __name__ == "__main__":
    unittest.main()
