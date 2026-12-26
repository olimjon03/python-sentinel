-- Completed UTC minutes only. No request paths, addresses or client identifiers.
CREATE TABLE sentinel.traffic_minutes (
    workspace_id uuid NOT NULL,
    monitor_id uuid NOT NULL,
    minute bigint NOT NULL CHECK (minute >= 0),
    requests bigint NOT NULL CHECK (requests BETWEEN 0 AND 1000000000000),
    PRIMARY KEY (workspace_id, monitor_id, minute),
    FOREIGN KEY (workspace_id, monitor_id) REFERENCES sentinel.monitors(workspace_id, id)
);
