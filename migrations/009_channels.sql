ALTER TABLE sentinel.notification_outbox
    DROP CONSTRAINT notification_outbox_channel_check,
    DROP CONSTRAINT notification_outbox_state_check,
    ADD CHECK (channel IN ('telegram','email','slack','discord','web_push')),
    ADD CHECK (state IN ('pending','simulated','failed','cancelled'));

CREATE TABLE sentinel.notification_preferences (
    workspace_id uuid NOT NULL,
    monitor_id uuid NOT NULL,
    channel text NOT NULL CHECK (channel IN ('telegram','email','slack','discord','web_push')),
    enabled boolean NOT NULL,
    cooldown_seconds integer NOT NULL CHECK (cooldown_seconds BETWEEN 0 AND 86400),
    PRIMARY KEY (workspace_id, monitor_id, channel),
    FOREIGN KEY (workspace_id, monitor_id) REFERENCES sentinel.monitors(workspace_id,id)
);

CREATE FUNCTION sentinel.cancel_pending() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE sentinel.notification_outbox q SET state='cancelled'
    FROM sentinel.incidents i WHERE i.id=q.incident_id AND i.workspace_id=NEW.workspace_id
      AND i.monitor_id=NEW.monitor_id AND q.channel=NEW.channel AND q.state='pending';
    RETURN NEW;
END;
$$;
CREATE TRIGGER cancel_pending AFTER INSERT OR UPDATE ON sentinel.notification_preferences
    FOR EACH ROW WHEN (NOT NEW.enabled) EXECUTE FUNCTION sentinel.cancel_pending();

CREATE OR REPLACE FUNCTION sentinel.queue_incident() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO sentinel.notification_outbox(incident_id, channel, event)
        SELECT NEW.id, c.name, 'opened'
        FROM (VALUES ('telegram'),('email'),('slack'),('discord'),('web_push')) c(name)
        LEFT JOIN sentinel.notification_preferences p
          ON p.workspace_id=NEW.workspace_id AND p.monitor_id=NEW.monitor_id AND p.channel=c.name
        WHERE coalesce(p.enabled, c.name IN ('telegram','email'))
          AND NOT EXISTS (
            SELECT 1 FROM sentinel.incidents i JOIN sentinel.notification_outbox q ON q.incident_id=i.id
            WHERE i.workspace_id=NEW.workspace_id AND i.monitor_id=NEW.monitor_id
              AND q.channel=c.name AND q.event='opened' AND q.state<>'cancelled'
              AND i.opened_at > NEW.opened_at - make_interval(secs => p.cooldown_seconds)
          );
    ELSIF OLD.recovered_at IS NULL AND NEW.recovered_at IS NOT NULL THEN
        INSERT INTO sentinel.notification_outbox(incident_id, channel, event)
        SELECT NEW.id, q.channel, 'recovered' FROM sentinel.notification_outbox q
        LEFT JOIN sentinel.notification_preferences p
          ON p.workspace_id=NEW.workspace_id AND p.monitor_id=NEW.monitor_id AND p.channel=q.channel
        WHERE q.incident_id=NEW.id AND q.event='opened' AND q.state<>'cancelled'
          AND coalesce(p.enabled, true)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$;
