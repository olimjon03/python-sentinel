CREATE TABLE sentinel.status_pages (
    workspace_id uuid PRIMARY KEY REFERENCES sentinel.workspaces(id),
    public_id uuid UNIQUE NOT NULL DEFAULT gen_random_uuid()
);
CREATE TABLE sentinel.status_components (
    workspace_id uuid REFERENCES sentinel.status_pages(workspace_id),
    monitor_id uuid,
    label text NOT NULL CHECK (label IN ('Website','API','Payments','Search','Sign in','Storage')),
    PRIMARY KEY (workspace_id,monitor_id),
    UNIQUE (workspace_id,label),
    FOREIGN KEY (workspace_id,monitor_id) REFERENCES sentinel.monitors(workspace_id,id)
);
