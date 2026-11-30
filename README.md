# Python Sentinel

A small website and API monitoring project, built in useful daily increments.

**Current milestone:** a working Python CLI for a single HTTP health check. Dashboard, persistence and hosted monitoring are planned; they are not implemented yet.

[한국어](README.ko.md) · [Roadmap](docs/ROADMAP.md)

## Run locally

Requires Python 3.11+. No third-party packages or paid APIs are required.

```sh
python3 -m sentinel --help
python3 -m sentinel https://example.com --timeout 10
python3 -m sentinel https://example.com --json
```

Run commands from the repository root. Only check websites you own or are authorized to monitor. Each invocation makes one GET request and closes the response without reading the body. No background monitoring or automatic retries are enabled.

## What a check reports

- HTTP status, response-header latency, and UP/DOWN state.
- Sanitized timeout, TLS and connection errors.
- Exit codes: `0` for HTTP 2xx/3xx, `1` for unhealthy results, `2` for invalid CLI input.
- Redirects are reported but not followed. A healthy redirect does not verify its destination.
- Query strings and fragments are omitted from results. Do not put secrets in paths or command-line arguments.

This is a local operator tool, not a public URL-fetching API. Loopback/private targets are not blocked. A public monitoring server will require authentication, SSRF controls, egress restrictions and resource limits before accepting untrusted targets. HTTP status alone does not establish application correctness or uptime history. The timeout applies to blocking socket operations, not a guaranteed total wall-clock deadline.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

All tests use mocked networking. They do not contact monitored websites, require credentials or modify other projects. GitHub Actions runs the same checks on Python 3.11 and 3.12.

## Development

One meaningful change at a time: implement, test, open a pull request, then merge only when checks pass. No empty or backdated commits are used to manufacture activity. Deployment begins after a safe dashboard exists; no deployment or continuous monitor is currently running.
