# Local release candidate

## Start from a clean checkout

Use a new directory with Git, Python 3.12, Node 22 or 24, Bash, curl and Docker Compose v2.
Record the commit for every rehearsal.

```sh
git clone https://github.com/olimjon03/python-sentinel.git
cd python-sentinel
git rev-parse HEAD
python -m sentinel --help
python -m unittest discover -s tests
node --test tests/test_*.mjs
cd web
npm ci
NEXT_TELEMETRY_DISABLED=1 npm run build
npm start
```

Leave public workspace settings unset for the fixture demo. Open http://127.0.0.1:3000,
select History, acknowledge the sample incident, then reset the demo and verify that
the acknowledgement clears. The demo keeps changes in memory. Stop it with Ctrl+C.

## Verify the backend separately

From the repository root, use a fresh Compose project on a trusted local machine.
Ports 8000, 9090 and 3001 must be free. This test creates synthetic databases.
Use a unique name each time. Named volumes remain after shutdown.

```sh
export COMPOSE_PROJECT_NAME="sentinelcheck$(date +%s)"
bash ops/smoke.sh
docker compose down
```

The [sandbox](LOCAL_STACK.md) checks aggregate metrics, dashboard provisioning,
database restart and restore. The restore check copies schema only into an empty
fixture database, inserts a failure, streams a custom archive into another empty
database and records recovery there. It checks incident identity, sequences,
notification rows and source isolation. The CI PostgreSQL tests also exercise
the API and worker in process with simulated identity, dispatch and probes.

## Backup and rollback

For a dedicated local sandbox, use a protected directory outside the checkout.
Run the following from the repository root with the intended Compose project up.
Use a fresh shell. Stop if the dump fails. Only restore trusted archives.

```sh
set -euo pipefail
umask 077
archive=$(mktemp "$HOME/sentinel-backup.XXXXXXXX")
docker compose exec -T db pg_dump -U postgres -Fc -d postgres > "$archive"
docker compose exec -T db pg_restore --list < "$archive" > /dev/null
target="sentinel_restore_$(date +%s)"
docker compose exec -T db createdb -U postgres -T template0 "$target"
docker compose exec -T db pg_restore -U postgres --single-transaction --exit-on-error --no-owner --no-acl -d "$target" < "$archive"
docker compose exec -T db psql -U postgres -d "$target" -c 'SELECT count(*) FROM sentinel.incidents'
```

Protect backups as sensitive data. Encrypt retained copies and verify access separately.
This covers the application database only. Preserve role definitions, deployment
settings, authentication configuration and observability data separately.
Before switching, pause writers, reconcile counts and test the restored database
in isolation. Keep the original database intact. Roll back by routing the previous
compatible build to its matching database snapshot after reconciling newer writes.

## Deployment boundaries

The sandbox uses local trust and viewer access. Keep it on loopback. For a separate
workspace installation, use a dedicated database, least-privilege roles, TLS and
private Redis. Apply migrations 001 through 012 in order once on an empty database.
Install requirements-api.txt and requirements-worker.txt in an isolated environment.
Start the API with `uvicorn sentinel.api:create_app --factory --host 127.0.0.1`.
Follow [workspace setup](../web/README.md) for identity and the UI. Configure
approved targets and worker egress before enabling schedules. Run a single beat
scheduler and separate Celery workers using sentinel.worker:app.

Live Google sign-in, external delivery, paid model calls, public hosting and
production-scale load remain unverified. Notification workers simulate delivery.
Review origin restrictions, credentials, socket proxying, backups and retention
before any separately authorized deployment.
