#!/usr/bin/env bash
# Run only in a disposable Compose project. No existing database is overwritten.
set -euo pipefail
pg() { docker compose exec -T db "$@"; }
source_db="fixture_${BASHPID}_${RANDOM}"
copy_db="restore_${BASHPID}_${RANDOM}"
query() { pg psql -X -U postgres -d "$1" -v ON_ERROR_STOP=1 -Atc "$2"; }
pg createdb -U postgres -T template0 "$source_db"
pg pg_dump -U postgres -d postgres --schema=sentinel --schema-only --no-owner --no-acl |
    pg psql -X -U postgres -d "$source_db" -v ON_ERROR_STOP=1 -q
query "$source_db" "
INSERT INTO sentinel.workspaces(name) VALUES ('Restore fixture');
INSERT INTO sentinel.monitors(workspace_id,target,interval_seconds)
SELECT id,'https://fixture.example',60 FROM sentinel.workspaces;
INSERT INTO sentinel.results(workspace_id,monitor_id,healthy,status_code,response_ms,error)
SELECT workspace_id,id,false,503,95,'http_error' FROM sentinel.monitors;"
pg createdb -U postgres -T template0 "$copy_db"
pg pg_dump -U postgres -Fc -d "$source_db" |
    pg pg_restore -U postgres --single-transaction --exit-on-error --no-owner --no-acl -d "$copy_db"

fingerprint="SELECT w.id,m.id,r.id,i.id,i.opened_at,r.status_code,
                    (SELECT count(*) FROM sentinel.notification_outbox)
             FROM sentinel.workspaces w JOIN sentinel.monitors m ON w.id=m.workspace_id
             JOIN sentinel.results r ON r.monitor_id=m.id AND r.workspace_id=w.id
             JOIN sentinel.incidents i ON i.monitor_id=m.id AND i.workspace_id=w.id
             WHERE i.recovered_at IS NULL"
before=$(query "$source_db" "$fingerprint")
[[ "$before" == *'|503|2' && "$before" == "$(query "$copy_db" "$fingerprint")" ]]
query "$copy_db" "INSERT INTO sentinel.results(workspace_id,monitor_id,healthy,status_code,response_ms)
                  SELECT workspace_id,id,true,200,15 FROM sentinel.monitors"
test "$(query "$copy_db" "SELECT count(*) FROM sentinel.incidents WHERE recovered_at IS NOT NULL")" = 1
test "$(query "$copy_db" "SELECT count(*) FROM sentinel.notification_outbox WHERE event='recovered'")" = 2
test "$before" = "$(query "$source_db" "$fingerprint")"
echo 'Restore verified: open incident preserved, recovery queued only in restored database.'
