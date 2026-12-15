"""Read-only dashboard served on loopback; it never runs website checks."""
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .history import read_history


PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>Python Sentinel · History</title>
<style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#17221e;background:#f6f8f6;font-synthesis:none;text-rendering:optimizeLegibility;--muted:#68766f;--line:#dce4df;--green:#16784a;--red:#ad3b3b;--paper:#fff}
*{box-sizing:border-box}body{margin:0;min-height:100vh}.shell{display:grid;grid-template-columns:220px minmax(0,1fr);min-height:100vh}
aside{background:#eef3ef;border-right:1px solid var(--line);padding:28px 18px}.brand{display:flex;gap:11px;align-items:center;font-weight:700;letter-spacing:-.03em}.mark{display:grid;place-items:center;width:34px;height:34px;border:1px solid #a6c3b1;border-radius:10px;color:var(--green);font-weight:800}.nav{margin-top:48px;display:grid;gap:6px}.nav a{padding:11px 12px;border-radius:8px;color:#46554d;text-decoration:none}.nav a[aria-current=page]{color:#145b3b;background:#dcebe1;font-weight:650}.side-note{margin:48px 8px 0;color:var(--muted);font-size:13px;line-height:1.6}
main{padding:52px clamp(22px,5vw,72px);max-width:1440px;width:100%;margin:0 auto}.topline{display:flex;justify-content:space-between;align-items:flex-start;gap:20px}h1{font-size:clamp(28px,3vw,40px);line-height:1.12;letter-spacing:-.045em;margin:0 0 10px}.lede{margin:0;color:var(--muted);line-height:1.55}.refresh{border:1px solid #b9c9bf;background:var(--paper);border-radius:8px;padding:10px 14px;color:#234333;font:inherit;font-size:14px;cursor:pointer}.refresh:hover{background:#f0f6f2}.refresh:focus-visible,a:focus-visible{outline:3px solid #68a881;outline-offset:2px}.summary{margin:38px 0 34px;padding:17px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);display:flex;gap:42px;flex-wrap:wrap}.metric{display:grid;gap:4px}.metric strong{font-size:22px;letter-spacing:-.03em}.metric span{font-size:13px;color:var(--muted)}
.section-head{display:flex;align-items:end;justify-content:space-between;gap:16px;margin-bottom:13px}.section-head h2{font-size:18px;letter-spacing:-.02em;margin:0}.section-head p{margin:0;color:var(--muted);font-size:13px}.table-wrap{background:var(--paper);border:1px solid var(--line);border-radius:12px;overflow:auto}.history-table{border-collapse:collapse;width:100%;min-width:700px;text-align:left}.history-table th{background:#f7f9f7;color:#68766f;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}.history-table th,.history-table td{padding:14px 16px;border-bottom:1px solid #e8eeea}.history-table tbody tr:last-child td{border-bottom:0}.history-table td{font-size:14px}.state{font-weight:650}.state.up{color:var(--green)}.state.down{color:var(--red)}.muted{color:var(--muted)}.empty{padding:48px 24px;text-align:center}.empty h3{margin:0 0 8px;font-size:17px}.empty p{max-width:460px;margin:auto;color:var(--muted);line-height:1.6}.footer{margin-top:22px;color:var(--muted);font-size:12px}
.filters{display:flex;align-items:end;gap:12px;margin:0 0 12px;flex-wrap:wrap}.filter{display:grid;gap:5px;color:#56655d;font-size:12px;font-weight:600}.filter input,.filter select{min-height:38px;min-width:170px;padding:8px 10px;border:1px solid #c9d5ce;border-radius:7px;background:#fff;color:#17221e;font:inherit;font-size:14px}.filter input:focus-visible,.filter select:focus-visible{outline:3px solid #68a881;outline-offset:2px}.shown{margin-left:auto;color:var(--muted);font-size:13px;padding:0 2px 10px}
.sample-chart{background:var(--paper);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:25px}.sample-chart h2{font-size:18px;margin:0}.sample-chart p{font-size:14px;color:var(--muted)}.sample-chart ol{padding-left:22px;margin-bottom:0}.sample-chart li{padding:5px 0}.sample-chart time{display:inline-block;min-width:86px;font-variant-numeric:tabular-nums}.sample-chart meter{width:clamp(48px,22vw,180px)}
@media(max-width:720px){.shell{grid-template-columns:minmax(0,1fr)}aside{display:flex;align-items:center;justify-content:space-between;padding:14px 18px;border-right:0;border-bottom:1px solid var(--line)}.nav{display:flex;margin:0}.side-note{display:none}main{min-width:0;padding:32px 18px}.summary{gap:20px 30px;margin:26px 0}.topline{align-items:center}.section-head{align-items:flex-start;flex-direction:column}.table-wrap{max-width:100%;margin:0 -4px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;transition:none!important}}
</style></head>
<body><div class="shell"><aside><div class="brand"><span class="mark" aria-hidden="true">S</span><span>Python Sentinel</span></div><nav class="nav" aria-label="Main navigation"><a href="/" aria-current="page">History</a><a href="/demo">Sample outage</a></nav><p class="side-note">A local tool for checks you choose to run.</p></aside>
<main><div class="topline"><div><h1>Check history</h1><p class="lede">Review results saved on this computer. This page does not make network requests to monitored sites.</p></div><button class="refresh" id="refresh" type="button">Refresh history</button></div>
<section class="summary" aria-label="History summary"><div class="metric"><strong id="total">—</strong><span>Saved checks</span></div><div class="metric"><strong id="healthy">—</strong><span>Healthy</span></div><div class="metric"><strong id="unhealthy">—</strong><span>Unhealthy</span></div></section>
<section aria-labelledby="history-heading"><div class="section-head"><h2 id="history-heading">Recent results</h2><p>Newest first · up to 100 saved checks</p></div><div class="filters"><label class="filter" for="search">Search website<input id="search" type="search" autocomplete="off" placeholder="example.com"></label><label class="filter" for="state-filter">Result<select id="state-filter"><option value="all">All results</option><option value="up">Healthy (UP)</option><option value="down">Unhealthy (DOWN)</option></select></label><p class="shown" id="shown" aria-live="polite"></p></div><div class="table-wrap" id="results" aria-live="polite"><div class="empty"><h3>Loading local history</h3></div></div></section>
<p class="footer">Local history only · read-only · no background monitoring</p></main></div>
<script src="/dashboard.js" defer></script></body></html>"""

SAMPLE_HISTORY = [
    {"id": 3, "checked_at": "2026-01-01T09:10:00+00:00", "url": "https://demo.invalid", "healthy": True, "status_code": 200, "response_ms": 93, "error": None},
    {"id": 2, "checked_at": "2026-01-01T09:05:00+00:00", "url": "https://demo.invalid", "healthy": False, "status_code": None, "response_ms": 5000, "error": "timeout"},
    {"id": 1, "checked_at": "2026-01-01T09:00:00+00:00", "url": "https://demo.invalid", "healthy": True, "status_code": 200, "response_ms": 87, "error": None},
]


def _sample_chart() -> str:
    """Chart the fixture in chronological order, without treating waits as responses."""
    max_ms = max(row["response_ms"] for row in SAMPLE_HISTORY if row["status_code"] is not None)
    bars = []
    for row in reversed(SAMPLE_HISTORY):
        date_time = escape(row["checked_at"])
        timestamp = date_time[11:16]
        if row["status_code"] is None:
            result = '<span class="state down">DOWN</span> <span>No response (timeout)</span>'
        else:
            latency = row["response_ms"]
            result = (
                '<span class="state up">UP</span> '
                f'<meter min="0" max="{max_ms}" value="{latency}" '
                f'aria-label="{timestamp} UTC response time: {latency} ms"></meter> '
                f'<span>{latency} ms</span>'
            )
        bars.append(f'<li><time datetime="{date_time}">{timestamp} UTC</time> {result}</li>')
    return (
        '<section class="sample-chart" aria-labelledby="chart-heading">'
        '<h2 id="chart-heading">Outage timeline</h2>'
        '<p>Oldest first. Bars show response time; a timeout has no response to chart.</p>'
        f'<ol>{"".join(bars)}</ol></section>'
    )


DEMO_PAGE = (
    PAGE.replace('href="/" aria-current="page"', 'href="/"')
    .replace('href="/demo"', 'href="/demo" aria-current="page"')
    .replace('<h1>Check history</h1>', '<h1>Sample outage and recovery</h1>')
    .replace('Review results saved on this computer. This page does not make network requests to monitored sites.',
             'Simulated data only. No real checks are run or saved.')
    .replace('Saved checks</span>', 'Sample checks</span>')
    .replace('Newest first · up to 100 saved checks', 'Newest first · 3 sample checks')
    .replace('Local history only · read-only · no background monitoring', 'Sample data only · read-only · no background monitoring')
    .replace('Loading local history', 'Loading sample history')
    .replace('<section aria-labelledby="history-heading">',
             _sample_chart() + '<section aria-labelledby="history-heading">')
)


SCRIPT_PATH = Path(__file__).with_name("dashboard.js")


def _loopback_origin(value: str, expected_port: int) -> bool:
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
            and parsed.port == expected_port
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "PythonSentinel"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, format, *args):
        # Request paths can contain user-controlled query strings; keep them out of logs.
        return

    def _local_request(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        if len(hosts) != 1 or len(origins) > 1:
            return False
        try:
            host = urlsplit("//" + hosts[0])
            valid_host = (
                host.hostname in {"127.0.0.1", "localhost"}
                and host.port == self.server.server_port
                and host.username is None
                and host.password is None
            )
        except ValueError:
            return False
        origin = origins[0] if origins else None
        return valid_host and (origin is None or _loopback_origin(origin, self.server.server_port))

    def _send(self, status: int, body: bytes, content_type: str, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._local_request():
            self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        request = urlsplit(self.path)
        if request.path == "/":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return
        if request.path == "/demo":
            self._send(200, DEMO_PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return
        if request.path == "/api/sample-history":
            body = json.dumps(SAMPLE_HISTORY).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
            return
        if request.path == "/dashboard.js":
            try:
                script = SCRIPT_PATH.read_bytes()
            except OSError:
                self._send(500, b"Dashboard script could not be read.", "text/plain; charset=utf-8")
                return
            self._send(200, script, "text/javascript; charset=utf-8")
            return
        if request.path != "/api/history":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            query = parse_qs(request.query, keep_blank_values=True, strict_parsing=True) if request.query else {}
            if set(query) - {"limit"} or len(query.get("limit", [])) > 1:
                raise ValueError
            raw_limit = query.get("limit", ["20"])[0]
            if not raw_limit.isascii() or not raw_limit.isdecimal():
                raise ValueError
            rows = read_history(limit=int(raw_limit))
        except ValueError:
            self._send(400, b"Limit must be an integer from 1 to 100.", "text/plain; charset=utf-8")
            return
        except Exception:
            # Do not expose local paths or database details to the browser.
            self._send(500, b"Local history could not be read.", "text/plain; charset=utf-8")
            return
        body = json.dumps(rows, ensure_ascii=False).encode("utf-8")
        self._send(200, body, "application/json; charset=utf-8")

    def do_POST(self):
        self._send(405, b"Method not allowed", "text/plain; charset=utf-8", {"Allow": "GET"})


def serve_dashboard(port: int = 8765) -> None:
    """Serve the dashboard on IPv4 loopback only."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("Dashboard port must be an integer from 0 to 65535.")
    server = HTTPServer(("127.0.0.1", port), DashboardHandler)
    print(f"Python Sentinel dashboard: http://127.0.0.1:{server.server_port}")
    print("Read-only local history; no monitored-site requests are made from this page.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
