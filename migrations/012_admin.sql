CREATE TABLE sentinel.admin_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES sentinel.workspaces(id),
    actor uuid NOT NULL,
    action text NOT NULL CHECK (action IN ('viewer','editor','rotate','revoke','retention')),
    subject uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX admin_recent ON sentinel.admin_events(workspace_id, occurred_at DESC);
CREATE TABLE sentinel.audit_policy (
    workspace_id uuid PRIMARY KEY REFERENCES sentinel.workspaces(id),
    visible_days integer NOT NULL CHECK (visible_days BETWEEN 1 AND 365)
);
