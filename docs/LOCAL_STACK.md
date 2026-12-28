# Local observability sandbox

Run `docker compose up --build -d --wait` from a fresh checkout with Docker Compose v2.
Open Grafana at http://127.0.0.1:3001/d/sentinel and allow a minute for provisioning.
Prometheus is at http://127.0.0.1:9090 and the aggregate metrics at http://127.0.0.1:8000/metrics.
API health is available at /health. Use `docker compose down` to stop and retain named volumes.

Use only synthetic data on a trusted workstation. The sandbox runs the API in health
and metrics mode without workspace credentials, worker, scheduler or frontend.
Postgres has no network and trusts the shared local socket. Grafana allows local
viewer access. Keep all ports on loopback. The metrics endpoint is disabled by
default outside Compose and aggregates across workspaces. Never expose it publicly.

SQL initialization runs on the first boot of an empty volume only.
Existing databases need separate migration review. CI runs ops/smoke.sh in a
fresh project, inserts one fixture, verifies scraping and dashboard provisioning,
and checks persistence after a database restart. Use only disposable projects for that test.
