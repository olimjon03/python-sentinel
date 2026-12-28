#!/bin/bash
set -euo pipefail
docker compose up -d --build --wait --wait-timeout 150
sql() { docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 -Atc "$1"; }
sql "INSERT INTO sentinel.workspaces(name) VALUES ('Persistence fixture')"
curl --retry 20 --retry-connrefused --retry-delay 2 -fsS http://127.0.0.1:8000/metrics | grep '^sentinel_active_monitors 0$'
for attempt in {1..40}; do
  if curl -fsS 'http://127.0.0.1:9090/api/v1/query?query=sentinel_open_incidents' | grep -q '"__name__":"sentinel_open_incidents"' &&
     curl -fsS http://127.0.0.1:3001/api/dashboards/uid/sentinel | grep -q 'Sentinel overview'; then
    break
  fi
  if [ "$attempt" = 40 ]; then docker compose ps; exit 1; fi
  sleep 2
done
docker compose restart db
docker compose up -d --wait --wait-timeout 90
test "$(sql "SELECT count(*) FROM sentinel.workspaces WHERE name='Persistence fixture'")" = 1
curl -fsS http://127.0.0.1:8000/metrics | grep '^sentinel_open_incidents 0$'
bash ops/restore-check.sh
