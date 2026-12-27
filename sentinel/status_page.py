"""Local HTML snapshot. Only preset labels, service states and incident times."""
from html import escape

QUERY = """
SELECT c.label,
       CASE WHEN m.paused THEN 'Paused'
            WHEN r.checked_at IS NULL OR r.checked_at < now() - make_interval(secs => 3*m.interval_seconds)
                THEN 'Unknown'
            WHEN r.healthy THEN 'Operational' ELSE 'Disrupted' END,
       ARRAY(SELECT to_char(i.opened_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI')
                    || ' → ' || coalesce(to_char(i.recovered_at AT TIME ZONE 'UTC',
                                                   'YYYY-MM-DD HH24:MI'),'Ongoing')
             FROM sentinel.incidents i WHERE i.workspace_id=c.workspace_id AND i.monitor_id=c.monitor_id
             ORDER BY i.opened_at DESC LIMIT 5)
FROM sentinel.status_pages p JOIN sentinel.status_components c USING (workspace_id)
JOIN sentinel.monitors m ON m.workspace_id=c.workspace_id AND m.id=c.monitor_id
LEFT JOIN LATERAL (
    SELECT checked_at, healthy FROM sentinel.results
    WHERE workspace_id=c.workspace_id AND monitor_id=c.monitor_id
    ORDER BY checked_at DESC, id DESC LIMIT 1
) r ON true
WHERE p.public_id=%s AND m.archived_at IS NULL ORDER BY c.label
"""


def render(rows):
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Service status</title><style>
body{font:16px/1.6 system-ui;color:#153348;background:#eef4f7;margin:5vh auto;padding:1rem;max-width:44rem}
section{background:white;border-radius:1rem;padding:1rem 1.5rem;margin:1rem 0}
h2{margin:0}strong{color:#536676}.Operational{color:#08724d}.Disrupted{color:#af3324}
summary{cursor:pointer;margin-top:1rem}ul{padding-left:1rem}</style>
<main><h1>Service status</h1><p>Times in UTC · Reload for the latest snapshot</p>"""
    for label, state, incidents in rows:
        history = "".join(f"<li>{escape(line)}</li>" for line in incidents)
        html += (f'<section><h2>{escape(label)}</h2><strong class="{escape(state)}">'
                 f'{escape(state)}</strong><details><summary>Recent incidents</summary>'
                 + (f"<ul>{history}</ul>" if history else "<p>No incidents recorded.</p>")
                 + "</details></section>")
    return html + "</main></html>"
