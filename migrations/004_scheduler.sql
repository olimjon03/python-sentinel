ALTER TABLE sentinel.monitors ADD COLUMN last_started_at timestamptz;
CREATE INDEX active_monitor_schedule ON sentinel.monitors (last_started_at NULLS FIRST)
    WHERE NOT paused AND archived_at IS NULL;
