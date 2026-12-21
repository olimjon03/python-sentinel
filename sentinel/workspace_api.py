"""Opt-in workspace routes for a dedicated Sentinel database."""
import os
import re
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request, Response
import httpx
import psycopg

from .access import require_key, require_member
from .postgres import recent_results


def verified_user(origin: str, publishable: str, token: str) -> UUID:
    try:
        response = httpx.get(
            origin + "/auth/v1/user",
            headers={"apikey": publishable, "Authorization": "Bearer " + token},
            timeout=5, follow_redirects=False, trust_env=False,
        )
        if response.status_code in (401, 403):
            raise HTTPException(401, "Invalid session")
        response.raise_for_status()
        user = response.json()
        if user.get("is_anonymous", False):
            raise HTTPException(403, "Account required")
        return UUID(user["id"])
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        raise HTTPException(503, "Identity service unavailable") from None


def install_routes(app: FastAPI) -> None:
    dsn = os.getenv("SENTINEL_DATABASE_URL")
    origin = os.getenv("SENTINEL_SUPABASE_URL", "").rstrip("/")
    public = os.getenv("SENTINEL_SUPABASE_PUBLISHABLE_KEY", "")
    if not any((dsn, origin, public)):
        return
    if not (dsn and re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", origin)
            and re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", public)):
        raise ValueError("Incomplete or invalid Sentinel workspace settings")

    @app.get("/workspaces/{workspace}/monitors/{monitor}/results")
    def results(workspace: UUID, monitor: UUID, request: Request, response: Response,
                limit: int = Query(20, ge=1, le=100)):
        response.headers["Cache-Control"] = "private, no-store"
        headers = request.headers.getlist("authorization")
        match = re.fullmatch(r"(?i:Bearer) ([A-Za-z0-9._-]{1,8192})", headers[0]) if len(headers) == 1 else None
        if not match:
            raise HTTPException(401, "Bearer credential required")
        token = match[1]
        user = None if token.startswith("snt_") else verified_user(origin, public, token)
        try:
            with psycopg.connect(dsn, connect_timeout=5) as db:
                if user is None:
                    require_key(db, workspace, token, "results:read")
                else:
                    require_member(db, workspace, user, "results:read")
                return recent_results(db, workspace, monitor, limit)
        except PermissionError:
            raise HTTPException(403, "Access denied") from None
        except psycopg.Error:
            raise HTTPException(503, "Storage unavailable") from None
