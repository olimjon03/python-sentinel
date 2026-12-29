# Python Sentinel

Website and API monitoring with a standalone Python CLI, a Next.js dashboard and a PostgreSQL-backed workspace API.

**[Live web demo](https://python-sentinel.vercel.app)** — interactive synthetic monitoring dashboard hosted on Vercel. No live checks, workspace login or outbound notifications are enabled. The deployment is a verified source snapshot from `7b57b68`; automatic GitHub-to-Vercel deployment requires separately enabling the GitHub integration.

Start with the [local release guide](docs/RELEASE.md) for the offline demo, observability sandbox, backup and restore checks. The CLI instructions below work independently.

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

This is a local operator tool, not a public URL-fetching API. Loopback/private check targets are not blocked. A public monitoring server will require authentication, SSRF controls, egress restrictions and resource limits before accepting untrusted targets. HTTP status alone does not establish application correctness or uptime history. The timeout applies to blocking socket operations, not a guaranteed total wall-clock deadline.

## Local history (opt-in)

```sh
python3 -m sentinel https://example.com --json --save
```

`--save` appends both healthy and unhealthy results to `.sentinel/history.sqlite3` inside this project. Without it, no history directory or database is created. Each row includes a unique ID, UTC save timestamp, sanitized URL, status, response-header latency and error category. Existing rows survive later invocations. Data is local and excluded from Git; query strings and fragments are not stored. Do not put credentials in URL paths.

A storage failure exits with code `2` and a sanitized error; it never retries the website request. SQLite waits up to five seconds for a database lock. CLI storage is fixed to this project; this feature never opens other projects' databases. There is no automatic deletion or retention policy.

### Read saved checks without network access

```sh
python3 -m sentinel --history
python3 -m sentinel --history --summary --limit 50 --json
python3 -m sentinel --history --limit 5 --json
python3 -m sentinel --history --status down --limit 10
python3 -m sentinel --history --target https://example.com/health --status down
```

Use `--summary` with `--history` to count UP and DOWN results after filtering and limiting. JSON returns `total`, `up`, `down` and `up_percent` (null for an empty selection). The percentage describes only those rows. For example, filtering to DOWN yields 0% UP for any nonempty selection. It does not measure time-based uptime. The `--timeout` option applies only to live URL checks.

History is read newest-first through a read-only SQLite connection. Use `--status up` or `--status down` to select a result before applying the 1–100 row limit (default 20). Add `--target` to match the saved URL exactly, ignoring its query and fragment. Missing history returns an empty list without creating files. History mode cannot be combined with a URL or `--save`; it never starts a website request. Invalid or unreadable databases return a sanitized error and exit code `2`, without repair or reset.

### Local read-only dashboard

Start the dashboard from the repository root:

```sh
python3 -m sentinel --dashboard
```

Open <http://127.0.0.1:8765>. Stop the server with `Ctrl+C`. To use a different local port, pass `--port 9000`.

The dashboard shows up to the latest 100 saved rows, with local search and UP/DOWN filters. **Show outage demo** switches to six synthetic rows and a small availability chart; the same sample remains available in the table, and no monitored site is contacted. It reads the project-local SQLite database without creating it or changing its rows. The server binds only to IPv4 loopback, validates Host and Origin headers, accepts GET only, and does not make checks or run in the background. Keep this process local; it is not an internet-facing monitoring service. An empty database stays empty until you run an authorized CLI check with `--save`.

### Static demo

Run `python3 -m http.server 8080 --bind 127.0.0.1 --directory docs/demo` and open `http://127.0.0.1:8080`. The demo uses synthetic data only. The `docs/demo` directory can be served by a static host; it does not run the Python checker.

## One-shot batch checks

For authorized targets, import `check_batch` from `sentinel.batch`. Pass up to 100 URLs, `workers` from 1 to 8, and an optional `threading.Event` as `stop`. Iterate results as they finish. Setting the event stops new submissions. Requests already in flight finish using the socket timeout. This API does not schedule checks or save history automatically.

## Optional local API

The CLI still runs with standard Python alone. To start the API in a separate environment from the project root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-api.txt
python -m unittest discover -s api_tests -v
python -m uvicorn sentinel.api:create_app --factory --host 127.0.0.1 --port 8000
```

GET `/health` checks only the running process. GET `/version` reports the API version. Set `SENTINEL_API_SCHEMA=1` to enable `/openapi.json` locally. The default is `0`. Other values stop startup. By default only service metadata is available. Keep it on loopback.

### Optional protected results

Apply migrations 001 through 006 in order on a dedicated PostgreSQL database. Set all three server settings together before startup.

- `SENTINEL_DATABASE_URL` — database connection string
- `SENTINEL_SUPABASE_URL` — hosted project origin (https://PROJECT.supabase.co)
- `SENTINEL_SUPABASE_PUBLISHABLE_KEY` — publishable project key

GET `/workspaces/{workspace}/monitors/{monitor}/results?limit=20` accepts a Supabase access token or a Sentinel results:read key as a Bearer credential. Use UUIDs and a limit from 1 to 100. Provision membership separately using the verified Supabase user ID. Never place credentials in URLs. The health and version endpoints remain public.

Results include `tls_expires_at` for the verified HTTPS leaf certificate. A null value means no verified expiration was recorded. Certificate dates are collected on the same connection as the HTTP check.

### Readiness and saved checks

With workspace settings enabled, GET `/ready` checks that PostgreSQL can read the expected schema. It returns 503 without database details on failure. Keep this unauthenticated probe local. GET `/health` checks the process independently.

GET `/workspaces/{workspace}/monitors/{monitor}/assertions?expected_status=200&max_ms=1000` requires results:read. It compares the latest saved check to the requested status and latency ceiling. Inspect checked_at for freshness. No sample yields a null verdict. This endpoint never contacts the target.

The operator may set `domain_expires_at` on each approved target using its registrar record. Update it after renewal. The monitor list reports unknown when missing, expired at or after expiration, due_soon within 30 days, and valid otherwise. Dates are independent of TLS certificates. No automatic registrar lookup runs.

### Monitor management

Use `/workspaces/{workspace}/monitors` with a member session or the indicated key scope.

- GET with `monitors:read` lists up to 100 current monitors.
- POST with `monitors:write` accepts `{"target_id":"<uuid>","interval_seconds":60}`. Only an operator can populate `sentinel.approved_targets` after verifying ownership for that workspace. New monitors are paused. The limit is 100 unarchived monitors per workspace.
- PATCH on `/{monitor}` with `monitors:write` changes the interval to 30, 60, 300 or 600 seconds. Targets stay fixed.
- DELETE on `/{monitor}` with `monitors:write` pauses and archives the monitor while preserving result history.

These routes never dispatch checks. A future worker must recheck approval and network destination policy before connecting.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

CLI tests use mocked website requests. API tests use an ephemeral loopback port. They do not contact monitored websites, require credentials or modify other projects. GitHub Actions runs the same checks on Python 3.11 and 3.12.

## Development

One meaningful change at a time: implement, test, open a pull request, then merge only when checks pass. No empty or backdated commits are used to manufacture activity. The public Vercel demo is deployed with synthetic data only. No hosted monitoring backend or continuous monitor is currently running.
