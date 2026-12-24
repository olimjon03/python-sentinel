-- Start tracking new checks only. Existing samples stay untouched.
CREATE TABLE sentinel.incidents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id uuid NOT NULL,
    monitor_id uuid NOT NULL,
    opened_at timestamptz NOT NULL,
    acknowledged_at timestamptz,
    recovered_at timestamptz,
    failures bigint NOT NULL DEFAULT 1 CHECK (failures > 0),
    FOREIGN KEY (workspace_id, monitor_id) REFERENCES sentinel.monitors(workspace_id, id)
);
CREATE UNIQUE INDEX incidents_one_open ON sentinel.incidents
    (workspace_id, monitor_id) WHERE recovered_at IS NULL;
CREATE INDEX incidents_history ON sentinel.incidents
    (workspace_id, monitor_id, opened_at DESC);

CREATE FUNCTION sentinel.track_incident() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    -- Serialize writers per monitor in the same transaction as the sample.
    PERFORM 1 FROM sentinel.monitors
        WHERE workspace_id = NEW.workspace_id AND id = NEW.monitor_id FOR NO KEY UPDATE;
    IF NEW.healthy THEN
        UPDATE sentinel.incidents SET recovered_at = clock_timestamp()
        WHERE workspace_id = NEW.workspace_id AND monitor_id = NEW.monitor_id
          AND recovered_at IS NULL;
    ELSE
        INSERT INTO sentinel.incidents AS current_incident (workspace_id, monitor_id, opened_at)
        VALUES (NEW.workspace_id, NEW.monitor_id, clock_timestamp())
        ON CONFLICT (workspace_id, monitor_id) WHERE recovered_at IS NULL
        DO UPDATE SET failures = current_incident.failures + 1;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER track_incident AFTER INSERT ON sentinel.results
    FOR EACH ROW EXECUTE FUNCTION sentinel.track_incident();
