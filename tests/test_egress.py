import socket
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from sentinel.egress import check_monitor, DestinationDenied

HOST = "service.example"
TARGET = "https://" + HOST + "/health"
PUBLIC = "93.184.216.34"


def answer(ip):
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))


class EgressTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.row = self.db.execute.return_value.fetchone
        self.row.return_value = (TARGET,)
        self.args = self.db, uuid4(), uuid4()
        self.allowed = frozenset([PUBLIC])
        self.resolve = self.enterContext(patch("sentinel.egress.socket.getaddrinfo"))
        self.resolve.return_value = [answer(PUBLIC)]
        self.sock = self.enterContext(patch("sentinel.egress.socket.socket"))

    def test_missing_approval_and_invalid_targets_never_resolve(self):
        for row in (None, ("http://service.example",), ("https://localhost",),
                    ("https://127.0.0.1",), (TARGET + "?key=fixture",),
                    (TARGET + "/../admin",), ("https://service.example:443",)):
            self.row.return_value = row
            with self.assertRaises(DestinationDenied):
                check_monitor(*self.args, self.allowed)
        self.row.return_value = (TARGET,)
        with self.assertRaises(DestinationDenied):
            check_monitor(*self.args, frozenset())
        self.resolve.assert_not_called()
        self.sock.assert_not_called()

    def test_mixed_dns_denied_even_when_special_ip_is_listed(self):
        for ip in ("10.0.0.1", "127.0.0.1", "169.254.169.254", "224.0.0.1", "100.64.0.1"):
            self.resolve.return_value = [answer(PUBLIC), answer(ip)]
            with self.assertRaises(DestinationDenied):
                check_monitor(*self.args, self.allowed | {ip})
        self.resolve.return_value = [answer("8.8.8.8")]
        with self.assertRaises(DestinationDenied):
            check_monitor(*self.args, self.allowed)
        self.sock.assert_not_called()

    @patch("sentinel.egress.ssl.create_default_context")
    def test_redirect_uses_one_pinned_connection_with_original_hostname(self, context):
        from io import BytesIO
        tls = context.return_value.wrap_socket.return_value
        tls.getpeercert.return_value = {"notAfter": "Jan  1 00:00:00 2030 GMT"}
        tls.makefile.return_value = BytesIO(
            b"HTTP/1.1 302 Found\r\nLocation: https://other.example/\r\nContent-Length: 0\r\n\r\n")
        result = check_monitor(*self.args, self.allowed)
        self.assertEqual(result.status_code, 302)
        self.assertEqual(result.tls_expires_at.isoformat(), "2030-01-01T00:00:00+00:00")
        self.resolve.assert_called_once()
        self.sock.return_value.connect.assert_called_once_with((PUBLIC, 443))
        context.return_value.wrap_socket.assert_called_once_with(self.sock.return_value, server_hostname=HOST)
        self.assertIn(b"Host: service.example\r\n", tls.sendall.call_args.args[0])

    def test_timeout_closes_socket(self):
        self.sock.return_value.connect.side_effect = TimeoutError()
        self.assertEqual(check_monitor(*self.args, self.allowed).error, "timeout")
        self.sock.return_value.close.assert_called_once()

    def test_missing_or_malformed_expiry_is_unknown(self):
        from sentinel.egress import certificate_expiry
        sock = Mock()
        for cert in ({}, {"notAfter": "invalid"}):
            sock.getpeercert.return_value = cert
            self.assertIsNone(certificate_expiry(sock))

    @patch("sentinel.egress.ssl.create_default_context")
    def test_failed_handshake_never_reports_a_verified_expiry(self, context):
        import ssl
        context.return_value.wrap_socket.side_effect = ssl.SSLError("fixture")
        result = check_monitor(*self.args, self.allowed)
        self.assertIsNone(result.tls_expires_at)
        self.assertEqual(result.error, "tls_error")
        self.assertFalse(result.healthy)
