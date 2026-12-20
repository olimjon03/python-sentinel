# Sentinel AI delivery plan

20 December 2026 through 8 January 2027 (Asia/Seoul). Keep the standard-library CLI usable independently. Each row lists implementation, integration, and verification in order.

| Day | Build | Integrate | Verify |
|---|---|---|---|
| 01 | Extract reusable history statistics | CLI text and JSON | Empty, mixed and filtered samples |
| 02 | FastAPI service and settings | Health and version routes | Startup and error tests |
| 03 | PostgreSQL workspace, monitor and result tables | Migrations and repositories | Round trip and rollback on disposable DB |
| 04 | Supabase Auth and Google sign-in adapter | Workspace roles, teams and scoped API keys | Denied cross-workspace access |
| 05 | Monitor CRUD | Ownership allowlist, SSRF controls, quotas and egress policy | Reject unsafe destinations before dispatch |
| 06 | Redis and Celery scheduler | 30s, 1m, 5m, 10m intervals and pause | Duplicate jobs, timeouts and restart |
| 07 | HTTP, TLS expiry and domain expiry checks | API assertions and configured DB health | Fixture failures and redaction |
| 08 | Next.js TypeScript dashboard | Sign-in and monitor management | Responsive and accessible layouts |
| 09 | WebSocket result updates | Latency charts and availability windows | Reconnect, gaps and empty data |
| 10 | Incident lifecycle | Timeline, acknowledgement and recovery | Simulated outage and deduplication |
| 11 | Notification outbox | Telegram and email adapters | Dry-run retries and recovery |
| 12 | Slack, Discord and web push adapters | Preferences and cooldowns | Mock deliveries and opt-out |
| 13 | AI analyst with offline fallback | Redacted evidence and OpenAI/DeepSeek adapters | Missing keys, unsupported claims and timeouts |
| 14 | Anomaly detection | Latency, traffic and failure risk estimates | Held-out synthetic evaluation and insufficient data |
| 15 | Opt-in public status page | Component states and incident history | No private targets or logs exposed |
| 16 | Team and admin controls | Audit events, key rotation and retention | Role matrix and revocation |
| 17 | Docker Compose | Prometheus metrics and Grafana | Clean boot and persistence |
| 18 | End-to-end suite and CI | Synthetic outage through recovery | Load bounds, access controls and regression fixes |
| 19 | Release candidate | Setup, demo, backup and deployment guide | Restore and smoke test from a clean checkout |
| 20 | Fix remaining blockers | Verify release on main | Record tested features, limitations and rollback steps |

A release requires a reproducible local start and a tested monitor → result → incident → recovery flow. Report any unverified integrations explicitly. Use synthetic fixtures for delivery and provider tests. Public hosting, real notifications and paid calls require separate configuration and authorization.
