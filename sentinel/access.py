"""Workspace policy for server-verified user IDs. Callers own the transaction."""
from hashlib import sha256
import secrets
from uuid import UUID

from psycopg import Connection

from .postgres import create_workspace

READ = frozenset({"monitors:read", "results:read"})
KEY_SCOPES = READ | {"monitors:write"}
PERMISSIONS = {
    "viewer": READ,
    "editor": KEY_SCOPES,
    "owner": KEY_SCOPES | {"team:manage", "keys:manage"},
}


def start_workspace(db: Connection, owner: UUID, name: str) -> UUID:
    with db.transaction():
        workspace = create_workspace(db, name)
        db.execute("INSERT INTO sentinel.memberships VALUES (%s, %s, 'owner')",
                   (workspace, owner))
    return workspace


def require_member(db: Connection, workspace: UUID, user: UUID, action: str) -> None:
    row = db.execute(
        """SELECT role FROM sentinel.memberships
           WHERE workspace_id = %s AND user_id = %s FOR SHARE""",
        (workspace, user),
    ).fetchone()
    if not row or action not in PERMISSIONS[row[0]]:
        raise PermissionError("Access denied")


def add_member(db: Connection, workspace: UUID, actor: UUID, user: UUID, role: str) -> None:
    if role not in ("viewer", "editor"):
        raise ValueError("Expected viewer or editor")
    with db.transaction():
        require_member(db, workspace, actor, "team:manage")
        db.execute("INSERT INTO sentinel.memberships VALUES (%s, %s, %s)",
                   (workspace, user, role))


def issue_key(db: Connection, workspace: UUID, actor: UUID, scope: str) -> tuple[UUID, str]:
    if scope not in KEY_SCOPES:
        raise ValueError("Unsupported scope")
    with db.transaction():
        require_member(db, workspace, actor, "keys:manage")
        token = "snt_" + secrets.token_urlsafe(32)
        key_id = db.execute(
            """INSERT INTO sentinel.api_keys (workspace_id, issued_by, digest, scope)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (workspace, actor, sha256(token.encode()).digest(), scope),
        ).fetchone()[0]
    return key_id, token


def revoke_key(db: Connection, workspace: UUID, actor: UUID, key_id: UUID) -> None:
    with db.transaction():
        require_member(db, workspace, actor, "keys:manage")
        db.execute(
            """UPDATE sentinel.api_keys SET revoked_at = clock_timestamp()
               WHERE workspace_id = %s AND id = %s AND revoked_at IS NULL""",
            (workspace, key_id),
        )


def require_key(db: Connection, workspace: UUID, token: str, action: str) -> None:
    if action not in KEY_SCOPES or len(token) != 47 or not token.startswith("snt_"):
        raise PermissionError("Access denied")
    row = db.execute(
        """SELECT 1 FROM sentinel.api_keys k JOIN sentinel.memberships m
           ON m.workspace_id = k.workspace_id AND m.user_id = k.issued_by
           WHERE k.workspace_id = %s AND k.digest = %s AND k.scope = %s
           AND k.revoked_at IS NULL AND m.role = 'owner' FOR SHARE""",
        (workspace, sha256(token.encode()).digest(), action),
    ).fetchone()
    if not row:
        raise PermissionError("Access denied")
