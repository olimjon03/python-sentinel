# Optional monitoring worker

Apply migrations 001 through 005 in order to the dedicated PostgreSQL database.
Install requirements-worker.txt. Use a private Redis broker dedicated to Sentinel.
Set SENTINEL_DATABASE_URL and SENTINEL_REDIS_URL for workers and Beat.
Set SENTINEL_ALLOWED_IPV4 to the operator-approved comma-separated IPv4 addresses.
An empty list disables dispatch. Restrict network egress independently at deployment.

Run one Beat process and a prefork worker in separate terminals.

```sh
celery -A sentinel.worker:app beat
celery -A sentinel.worker:app worker --pool=prefork --concurrency=2
```

With monitors:write, PUT /workspaces/{workspace}/monitors/{monitor}/paused?paused=false
enables a previously approved monitor. Use paused=true to stop future runs.
An in-flight check may finish first. Pausing does not erase history.

Beat polls every five seconds for up to 100 eligible monitors. Intervals are
minimum gaps between starts, subject to queue and worker capacity. A row lock
prevents concurrent checks. A worker crash rolls back the timestamp and result,
so a later tick can repeat a request. No exactly-once network guarantee is made.
