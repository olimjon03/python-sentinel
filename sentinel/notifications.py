"""Transactional dry runs only. No recipient lookup or network transport."""
from email.message import EmailMessage


def preview(channel, event, monitor):
    if event not in ("opened", "recovered"):
        raise ValueError("Unknown incident transition")
    text = f"Sentinel incident {event} for monitor {monitor}"
    if channel == "discord":
        return {"content": text, "allowed_mentions": {"parse": []}}
    if channel == "web_push":
        return {"title": "Sentinel", "body": text}
    if channel in ("telegram", "slack"):
        return {"text": text}
    if channel == "email":
        message = EmailMessage()
        message["Subject"] = f"Sentinel incident {event}"
        message.set_content(text)
        return message
    raise ValueError("Unknown channel")


def simulate_batch(db, render=preview):
    """Caller owns the transaction. A worker crash releases all claims."""
    rows = db.execute("""
        SELECT q.id, q.channel, q.event, i.monitor_id, q.attempts
        FROM sentinel.notification_outbox q
        JOIN sentinel.incidents i ON i.id=q.incident_id
        WHERE q.state='pending' AND q.due_at <= statement_timestamp()
          AND (q.event='opened' OR EXISTS (
              SELECT 1 FROM sentinel.notification_outbox prior
              WHERE prior.incident_id=q.incident_id AND prior.channel=q.channel
                AND prior.event='opened' AND prior.state IN ('simulated','failed')))
        ORDER BY q.due_at, q.id LIMIT 50 FOR UPDATE OF q SKIP LOCKED
    """).fetchall()
    for key, channel, event, monitor, attempts in rows:
        try:
            render(channel, event, monitor)
            state = "simulated"
        except ValueError:
            # Invalid preview data will not improve with retries. Keep other channels moving.
            state = "failed"
        except (TimeoutError, ConnectionError):
            state = "failed" if attempts >= 3 else "pending"
        db.execute("""
            UPDATE sentinel.notification_outbox SET state=%s, attempts=attempts+1,
                due_at=CASE WHEN %s THEN clock_timestamp() + make_interval(secs => %s)
                            ELSE due_at END
            WHERE id=%s
        """, (state, state == "pending", 30 * 2**attempts, key))
    return len(rows)
