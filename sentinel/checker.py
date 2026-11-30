"""One-shot HTTP checks. No retries, scheduler, or paid services."""
from dataclasses import asdict, dataclass
import socket
import ssl
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


@dataclass(frozen=True)
class CheckResult:
    url: str
    healthy: bool
    status_code: int | None
    response_ms: float
    error: str | None

    def to_dict(self) -> dict:
        return asdict(self)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ValueError("Enter a valid HTTP or HTTPS URL.") from None
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or any(c.isspace() or ord(c) < 32 for c in url)
        or port == 0
    ):
        raise ValueError("Use an HTTP(S) URL without credentials or whitespace.")
    return url


def check_url(url: str, timeout: float = 10) -> CheckResult:
    validate_url(url)
    if not 0 < timeout <= 60:
        raise ValueError("Timeout must be greater than 0 and at most 60 seconds.")
    parts = urlsplit(url)
    # Query strings can contain tokens: never include them in results or errors.
    display_url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    request = Request(url, headers={"User-Agent": "Python-Sentinel/0.1"}, method="GET")
    started = perf_counter()
    status = None
    error = None
    try:
        with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            status = response.status
    except HTTPError as exc:
        status = exc.code
        exc.close()
        error = "http_error" if status >= 400 else None
    except (TimeoutError, socket.timeout):
        error = "timeout"
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            error = "timeout"
        elif isinstance(exc.reason, ssl.SSLError):
            error = "tls_error"
        else:
            error = "connection_error"
    except ssl.SSLError:
        error = "tls_error"
    except OSError:
        error = "connection_error"
    return CheckResult(
        url=display_url,
        healthy=status is not None and 200 <= status < 400,
        status_code=status,
        response_ms=round((perf_counter() - started) * 1000, 2),
        error=error,
    )
