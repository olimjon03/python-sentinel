-- Apply once in a single transaction to a dedicated Sentinel database.
CREATE SCHEMA sentinel;

CREATE TABLE sentinel.workspaces (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sentinel.monitors (
    workspace_id uuid NOT NULL REFERENCES sentinel.workspaces(id),
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    target text NOT NULL CHECK (target ~ '^https?://[^/?#@[:space:]]+(/[^?#[:space:]]*)?$'),
    interval_seconds integer NOT NULL CHECK (interval_seconds IN (30, 60, 300, 600)),
    paused boolean NOT NULL DEFAULT true,
    PRIMARY KEY (workspace_id, id)
);

CREATE TABLE sentinel.results (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id uuid NOT NULL,
    monitor_id uuid NOT NULL,
    checked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    healthy boolean NOT NULL,
    status_code smallint CHECK (status_code BETWEEN 100 AND 599),
    response_ms double precision NOT NULL CHECK (response_ms >= 0 AND response_ms < 'Infinity'),
    error text CHECK (error IN ('timeout','tls_error','connection_error','http_error')),
    FOREIGN KEY (workspace_id, monitor_id) REFERENCES sentinel.monitors(workspace_id, id),
    CHECK (healthy = coalesce(status_code BETWEEN 200 AND 399, false)),
    CHECK (status_code IS NOT NULL OR error IS NOT NULL),
    CHECK (NOT healthy OR error IS NULL)
);

CREATE INDEX results_latest ON sentinel.results
    (workspace_id, monitor_id, checked_at DESC, id DESC);
