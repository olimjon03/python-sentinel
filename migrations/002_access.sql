CREATE TABLE sentinel.memberships (
    workspace_id uuid NOT NULL REFERENCES sentinel.workspaces(id),
    user_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
    PRIMARY KEY (workspace_id, user_id)
);

CREATE INDEX memberships_by_user ON sentinel.memberships (user_id, workspace_id);

CREATE TABLE sentinel.api_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id uuid NOT NULL,
    issued_by uuid NOT NULL,
    digest bytea UNIQUE NOT NULL CHECK (octet_length(digest) = 32),
    scope text NOT NULL CHECK (scope IN ('monitors:read', 'monitors:write', 'results:read')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    revoked_at timestamptz,
    FOREIGN KEY (workspace_id, issued_by)
        REFERENCES sentinel.memberships(workspace_id, user_id) ON DELETE CASCADE
);
CREATE INDEX keys_by_issuer ON sentinel.api_keys (workspace_id, issued_by);
