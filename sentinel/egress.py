"""Worker-only HTTPS checks. No proxy, redirects, or hostname re-resolution."""
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
import re
import socket
import ssl
from time import perf_counter
from uuid import UUID

from .checker import CheckResult

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_TARGET = re.compile(rf"https://((?:{_LABEL}\.)+[a-z]{{2,63}})(/[a-zA-Z0-9_./~-]*)?")
_SPECIAL = IPv4Network("192.0.0.0/24"), IPv4Network("192.88.99.0/24")


@dataclass(frozen=True)
class HTTPSResult(CheckResult):
    tls_expires_at: datetime | None = None


def certificate_expiry(sock) -> datetime | None:
    """Only inspect the leaf certificate of an already verified TLS connection."""
    expiry = sock.getpeercert().get("notAfter")
    if not isinstance(expiry, str):
        return None
    try:
        return datetime.fromtimestamp(ssl.cert_time_to_seconds(expiry), timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


class DestinationDenied(PermissionError):
    """No check should be dispatched or retried for a policy denial."""


def _destination(target, allowed_ips):
    match = _TARGET.fullmatch(target)
    if not match or len(target) > 1024 or len(match[1]) > 253 or not allowed_ips:
        raise DestinationDenied()
    host, path = match[1], match[2] or "/"
    if path.startswith("//") or any(part in (".", "..") for part in path.split("/")):
        raise DestinationDenied()
    answers = socket.getaddrinfo(host + ".", 443, socket.AF_INET, socket.SOCK_STREAM)
    if not answers:
        raise DestinationDenied()
    for answer in answers:
        ip = IPv4Address(answer[4][0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or any(ip in subnet for subnet in _SPECIAL) or str(ip) not in allowed_ips):
            raise DestinationDenied()
    return host, path, answers[0][4][0]


class _PinnedHTTPS(HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, port=443, timeout=10, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            raw.connect((self.address, 443))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def check_monitor(db, workspace: UUID, monitor: UUID, allowed_ips: frozenset[str]) -> HTTPSResult:
    """Use operator-supplied IPs and a fresh database approval for every job."""
    row = db.execute(
        """SELECT m.target FROM sentinel.monitors m
           JOIN sentinel.approved_targets a ON a.workspace_id=m.workspace_id AND a.target=m.target
           WHERE m.workspace_id=%s AND m.id=%s AND NOT m.paused AND m.archived_at IS NULL""",
        (workspace, monitor),
    ).fetchone()
    if not row:
        raise DestinationDenied()
    target = row[0]
    started = perf_counter()
    status = error = expiry = None
    try:
        host, path, address = _destination(target, allowed_ips)
        connection = _PinnedHTTPS(host, address)
        try:
            connection.connect()
            expiry = certificate_expiry(connection.sock)
            connection.request("GET", path, headers={"Connection": "close"})
            with connection.getresponse() as response:
                status = response.status
                if status >= 400:
                    error = "http_error"
        finally:
            connection.close()
    except DestinationDenied:
        raise
    except TimeoutError:
        error = "timeout"
    except ssl.SSLError:
        error = "tls_error"
    except (HTTPException, OSError):
        error = "connection_error"
    return HTTPSResult(target, status is not None and 200 <= status < 400, status,
                       round((perf_counter() - started) * 1000, 2), error, expiry)
