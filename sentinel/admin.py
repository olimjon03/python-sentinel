"""Owner-only workspace controls. Audit rows share the mutation transaction."""
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request, Response
from psycopg.rows import dict_row

from .access import issue_key


def install(app, authorized):
    base = "/workspaces/{workspace}/admin"

    def audit(db, workspace, request, action, subject):
        db.execute("""INSERT INTO sentinel.admin_events (workspace_id, actor, action, subject)
                      VALUES (%s,%s,%s,%s)""", (workspace, request.state.actor, action, subject))

    @app.get(base)
    def overview(workspace: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "team:manage") as db:
            with db.cursor(row_factory=dict_row) as cur:
                days = cur.execute("""SELECT coalesce((SELECT visible_days FROM sentinel.audit_policy
                                      WHERE workspace_id=%s), 90) AS days""", (workspace,)).fetchone()["days"]
                return {
                    "visible_days": days,
                    "members": cur.execute("""SELECT user_id, role FROM sentinel.memberships
                                              WHERE workspace_id=%s ORDER BY user_id""", (workspace,)).fetchall(),
                    "keys": cur.execute("""SELECT id, scope, created_at FROM sentinel.api_keys
                                           WHERE workspace_id=%s AND revoked_at IS NULL
                                           ORDER BY created_at DESC""", (workspace,)).fetchall(),
                    "events": cur.execute("""SELECT actor, action, subject, occurred_at
                        FROM sentinel.admin_events WHERE workspace_id=%s
                        AND occurred_at >= now() - make_interval(days => %s)
                        ORDER BY occurred_at DESC, id DESC LIMIT 100""", (workspace, days)).fetchall(),
                }

    @app.put(base + "/members/{user}")
    def member(workspace: UUID, user: UUID, role: Literal["editor", "viewer"],
               request: Request, response: Response):
        with authorized(workspace, request, response, "team:manage") as db:
            changed = db.execute("""INSERT INTO sentinel.memberships AS m VALUES (%s,%s,%s)
                ON CONFLICT (workspace_id,user_id) DO UPDATE SET role=excluded.role
                WHERE m.role <> 'owner' RETURNING role""", (workspace, user, role)).fetchone()
            if not changed:
                raise HTTPException(409, "Owner role protected")
            audit(db, workspace, request, role, user)
            return {"role": role}

    @app.post(base + "/keys/{key}/{operation}")
    def key_action(workspace: UUID, key: UUID, operation: Literal["rotate", "revoke"],
                   request: Request, response: Response):
        with authorized(workspace, request, response, "keys:manage") as db:
            row = db.execute("""UPDATE sentinel.api_keys SET revoked_at=clock_timestamp()
                WHERE workspace_id=%s AND id=%s AND revoked_at IS NULL RETURNING scope""",
                (workspace, key)).fetchone()
            if not row:
                raise HTTPException(404, "Active key not found")
            audit(db, workspace, request, operation, key)
            if operation == "rotate":
                replacement, token = issue_key(db, workspace, request.state.actor, row[0])
                return {"id": replacement, "token": token}
            return {"revoked": True}

    @app.put(base + "/audit-window")
    def window(workspace: UUID, days: int, request: Request, response: Response):
        with authorized(workspace, request, response, "team:manage") as db:
            if not 1 <= days <= 365:
                raise HTTPException(422, "Expected 1 to 365 days")
            db.execute("""INSERT INTO sentinel.audit_policy VALUES (%s,%s)
                          ON CONFLICT (workspace_id) DO UPDATE SET visible_days=excluded.visible_days""",
                       (workspace, days))
            audit(db, workspace, request, "retention", workspace)
            return {"visible_days": days}
