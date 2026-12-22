ALTER TABLE sentinel.monitors ADD COLUMN archived_at timestamptz;
ALTER TABLE sentinel.monitors ADD CHECK (archived_at IS NULL OR paused);

-- Only trusted operators populate this table after verifying ownership.
CREATE TABLE sentinel.approved_targets (
    workspace_id uuid REFERENCES sentinel.workspaces(id),
    id uuid DEFAULT gen_random_uuid(),
    target text NOT NULL CHECK (length(target) <= 1024 AND target ~ '^https://[a-z0-9.-]+(/[a-zA-Z0-9_./~-]*)?$'),
    PRIMARY KEY (workspace_id, id),
    UNIQUE (workspace_id, target)
);
