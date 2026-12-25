-- Only newly opened incidents participate. No addresses or credentials.
CREATE TABLE sentinel.notification_outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES sentinel.incidents(id),
    channel text NOT NULL CHECK (channel IN ('telegram','email')),
    event text NOT NULL CHECK (event IN ('opened','recovered')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 4),
    due_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','simulated','failed')),
    UNIQUE (incident_id, channel, event)
);
CREATE INDEX notification_due ON sentinel.notification_outbox(due_at, id)
    WHERE state='pending';

CREATE FUNCTION sentinel.queue_incident() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO sentinel.notification_outbox(incident_id, channel, event)
        VALUES (NEW.id, 'telegram', 'opened'), (NEW.id, 'email', 'opened');
    ELSIF OLD.recovered_at IS NULL AND NEW.recovered_at IS NOT NULL THEN
        INSERT INTO sentinel.notification_outbox(incident_id, channel, event)
        SELECT NEW.id, channel, 'recovered' FROM sentinel.notification_outbox
        WHERE incident_id=NEW.id AND event='opened'
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER queue_incident AFTER INSERT OR UPDATE OF recovered_at ON sentinel.incidents
    FOR EACH ROW EXECUTE FUNCTION sentinel.queue_incident();
