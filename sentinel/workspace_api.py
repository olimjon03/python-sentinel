"""Opt-in workspace routes for a dedicated Sentinel database."""
import asyncio
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from contextlib import contextmanager
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
import os
import re
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request, Response
import httpx
import psycopg

from .analyst import analyze
from . import status_page
from fastapi.responses import HTMLResponse
from .anomalies import shift
from . import admin
from .access import require_key, require_member
from .postgres import acknowledge_incident, create_monitor, recent_results


class TrafficMinute(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    minute: int
    requests: int


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool
    cooldown_seconds: int = Field(ge=0, le=86400, description="Seconds between opening alerts on this channel. Zero disables throttling.")


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interval_seconds: Literal[30, 60, 300, 600]


class MonitorInput(Schedule):
    target_id: UUID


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


def install_routes(app: FastAPI, *, analyst_provider=None, analyst_model=None,
                   analyst_client=None) -> None:
    """Optional analyst configuration comes only from trusted server code."""
    dsn = os.getenv("SENTINEL_DATABASE_URL")
    origin = os.getenv("SENTINEL_SUPABASE_URL", "").rstrip("/")
    public = os.getenv("SENTINEL_SUPABASE_PUBLISHABLE_KEY", "")
    if not any((dsn, origin, public)):
        return
    if not (dsn and re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", origin)
            and re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", public)):
        raise ValueError("Incomplete or invalid Sentinel workspace settings")

    @contextmanager
    def authorized(workspace, request, response, action):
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
                    require_key(db, workspace, token, action)
                else:
                    require_member(db, workspace, user, action)
                    request.state.actor = user
                yield db
        except PermissionError:
            raise HTTPException(403, "Access denied") from None
        except psycopg.Error:
            raise HTTPException(503, "Storage unavailable") from None

    admin.install(app, authorized)

    collection = "/workspaces/{workspace}/monitors"
    item = collection + "/{monitor}"

    @app.put(item + "/status-page")
    def visibility(workspace: UUID, monitor: UUID, request: Request, response: Response,
                   label: Literal["Website", "API", "Payments", "Search", "Sign in", "Storage", "Hidden"]):
        with authorized(workspace, request, response, "team:manage") as db:
            if not db.execute(
                """SELECT id FROM sentinel.monitors WHERE workspace_id=%s AND id=%s
                   AND archived_at IS NULL FOR UPDATE""", (workspace, monitor)
            ).fetchone():
                raise HTTPException(404, "Monitor not found")
            if label == "Hidden":
                db.execute("DELETE FROM sentinel.status_components WHERE workspace_id=%s AND monitor_id=%s",
                           (workspace, monitor))
                return {"path": None}
            page = db.execute(
                """INSERT INTO sentinel.status_pages(workspace_id) VALUES (%s)
                   ON CONFLICT (workspace_id) DO UPDATE SET workspace_id=excluded.workspace_id
                   RETURNING public_id""", (workspace,)
            ).fetchone()[0]
            try:
                db.execute(
                    """INSERT INTO sentinel.status_components VALUES (%s,%s,%s)
                       ON CONFLICT (workspace_id,monitor_id) DO UPDATE SET label=excluded.label""",
                    (workspace, monitor, label),
                )
            except psycopg.errors.UniqueViolation:
                raise HTTPException(409, "Component label already used") from None
            return {"path": f"/status/{page}"}

    @app.get("/status/{page}", response_class=HTMLResponse)
    def snapshot(page: UUID):
        try:
            with psycopg.connect(dsn, connect_timeout=5) as db:
                rows = db.execute(status_page.QUERY, (page,)).fetchall()
        except psycopg.Error:
            raise HTTPException(503, "Status unavailable") from None
        if not rows:
            raise HTTPException(404, "Status unavailable")
        return HTMLResponse(status_page.render(rows), headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
        })

    @app.get(item + "/results")
    def results(workspace: UUID, monitor: UUID, request: Request, response: Response,
                limit: int = Query(20, ge=1, le=100)):
        with authorized(workspace, request, response, "results:read") as db:
            return recent_results(db, workspace, monitor, limit)

    @app.get(item + "/analysis")
    def analysis(workspace: UUID, monitor: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "results:read") as db:
            samples = recent_results(db, workspace, monitor, 100)
            traffic = db.execute(
                """SELECT requests FROM sentinel.traffic_minutes
                   WHERE workspace_id=%s AND monitor_id=%s
                     AND minute BETWEEN floor(extract(epoch FROM transaction_timestamp())/60)::bigint - 25
                                    AND floor(extract(epoch FROM transaction_timestamp())/60)::bigint - 1
                   ORDER BY minute DESC""", (workspace, monitor)
            ).fetchall()
        # Release the database connection before any optional provider call.
        report = analyze(samples, provider=analyst_provider, model=analyst_model,
                         client=analyst_client)
        # Unique minute keys make a full window contiguous. Never fill gaps with zero.
        report["anomalies"]["requests_per_minute"] = shift([r[0] for r in traffic], 1)
        return report

    @app.put(item + "/traffic")
    def traffic_minute(workspace: UUID, monitor: UUID, body: TrafficMinute,
                       request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            current = db.execute(
                "SELECT floor(extract(epoch FROM transaction_timestamp())/60)::bigint"
            ).fetchone()[0]
            if not (current - 60 <= body.minute < current and 0 <= body.requests <= 10**12):
                raise HTTPException(422, "Expected a completed minute within the last hour and a valid count")
            if not db.execute(
                """SELECT id FROM sentinel.monitors WHERE workspace_id=%s AND id=%s
                   AND archived_at IS NULL FOR SHARE""", (workspace, monitor)
            ).fetchone():
                raise HTTPException(404, "Monitor not found")
            args = workspace, monitor, body.minute
            db.execute(
                """INSERT INTO sentinel.traffic_minutes (workspace_id, monitor_id, minute, requests)
                   VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""", (*args, body.requests)
            )
            saved = db.execute(
                """SELECT requests FROM sentinel.traffic_minutes
                   WHERE workspace_id=%s AND monitor_id=%s AND minute=%s""", args
            ).fetchone()
            if not saved or saved[0] != body.requests:
                raise HTTPException(409, "Minute already recorded with a different count")
            return body

    @app.websocket(item + "/stream")
    async def stream(socket: WebSocket, workspace: UUID, monitor: UUID):
        if socket.headers.get("origin") not in {
            "http://127.0.0.1:3000", "http://localhost:3000"
        }:
            await socket.close(code=1008)
            return
        await socket.accept()
        try:
            credential = await asyncio.wait_for(socket.receive_text(), 5)
            if not re.fullmatch(r"Bearer [A-Za-z0-9._-]{1,8192}", credential):
                await socket.close(code=1008)
                return
            request = Request({"type": "http", "headers": [
                (b"authorization", credential.encode("ascii"))
            ]})
            while True:
                # Recheck membership and release the database before waiting.
                rows = await run_in_threadpool(
                    results, workspace, monitor, request, Response(), 100
                )
                await socket.send_json(jsonable_encoder(rows))
                try:
                    await asyncio.wait_for(socket.receive_text(), 15)
                except asyncio.TimeoutError:
                    continue
                await socket.close(code=1008)
                return
        except WebSocketDisconnect:
            return
        except HTTPException as exc:
            await socket.close(code=1011 if exc.status_code >= 500 else 1008)
        except (asyncio.TimeoutError, KeyError):
            await socket.close(code=1008)

    @app.get(item + "/notifications")
    def preferences(workspace: UUID, monitor: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:read") as db:
            with db.cursor(row_factory=psycopg.rows.dict_row) as cursor:
                rows = cursor.execute(
                    """SELECT c.name AS channel,
                              coalesce(p.enabled, c.name IN ('telegram','email')) AS enabled,
                              coalesce(p.cooldown_seconds, 0) AS cooldown_seconds
                       FROM sentinel.monitors m
                       CROSS JOIN (VALUES ('telegram'),('email'),('slack'),('discord'),('web_push')) c(name)
                       LEFT JOIN sentinel.notification_preferences p
                         ON p.workspace_id=m.workspace_id AND p.monitor_id=m.id AND p.channel=c.name
                       WHERE m.workspace_id=%s AND m.id=%s AND m.archived_at IS NULL
                       ORDER BY c.name""", (workspace, monitor)
                ).fetchall()
            if not rows:
                raise HTTPException(404, "Monitor not found")
            return rows

    @app.put(item + "/notifications/{channel}")
    def preference(workspace: UUID, monitor: UUID,
                   channel: Literal["telegram", "email", "slack", "discord", "web_push"],
                   body: Preference, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            if not db.execute(
                """SELECT id FROM sentinel.monitors WHERE workspace_id=%s AND id=%s
                   AND archived_at IS NULL FOR UPDATE""", (workspace, monitor)
            ).fetchone():
                raise HTTPException(404, "Monitor not found")
            db.execute(
                """INSERT INTO sentinel.notification_preferences AS current_pref
                   (workspace_id, monitor_id, channel, enabled, cooldown_seconds)
                   VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (workspace_id, monitor_id, channel) DO UPDATE
                   SET enabled=excluded.enabled, cooldown_seconds=excluded.cooldown_seconds
                   WHERE (current_pref.enabled, current_pref.cooldown_seconds)
                     IS DISTINCT FROM (excluded.enabled, excluded.cooldown_seconds)""",
                (workspace, monitor, channel, body.enabled, body.cooldown_seconds),
            )
            return body

    @app.get(item + "/incidents")
    def incidents(workspace: UUID, monitor: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "results:read") as db:
            with db.cursor(row_factory=psycopg.rows.dict_row) as cursor:
                return cursor.execute(
                    """SELECT id, opened_at, acknowledged_at, recovered_at, failures
                       FROM sentinel.incidents WHERE workspace_id=%s AND monitor_id=%s
                       ORDER BY opened_at DESC, id DESC LIMIT 100""",
                    (workspace, monitor),
                ).fetchall()

    @app.put(item + "/incidents/{incident}/acknowledge")
    def acknowledge(workspace: UUID, monitor: UUID, incident: UUID,
                    request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            timestamp = acknowledge_incident(db, workspace, monitor, incident)
            if timestamp is None:
                raise HTTPException(404, "Open incident not found")
            return {"acknowledged_at": timestamp}

    @app.get(collection)
    def monitors(workspace: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:read") as db:
            with db.cursor(row_factory=psycopg.rows.dict_row) as cursor:
                return cursor.execute(
                    """SELECT m.id, m.target, m.interval_seconds, m.paused, a.domain_expires_at,
                              CASE WHEN a.domain_expires_at IS NULL THEN 'unknown'
                                   WHEN a.domain_expires_at <= now() THEN 'expired'
                                   WHEN a.domain_expires_at <= now() + interval '30 days' THEN 'due_soon'
                                   ELSE 'valid' END AS domain_status
                       FROM sentinel.monitors m LEFT JOIN sentinel.approved_targets a
                         ON a.workspace_id=m.workspace_id AND a.target=m.target
                       WHERE m.workspace_id=%s AND m.archived_at IS NULL ORDER BY m.id LIMIT 100""",
                    (workspace,),
                ).fetchall()

    @app.post(collection, status_code=201)
    def add(workspace: UUID, body: MonitorInput, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            db.execute("SELECT id FROM sentinel.workspaces WHERE id=%s FOR UPDATE", (workspace,))
            row = db.execute(
                """SELECT target FROM sentinel.approved_targets
                   WHERE workspace_id=%s AND id=%s FOR SHARE""", (workspace, body.target_id)
            ).fetchone()
            if not row:
                raise HTTPException(403, "Target not approved")
            count = db.execute(
                "SELECT count(*) FROM sentinel.monitors WHERE workspace_id=%s AND archived_at IS NULL",
                (workspace,),
            ).fetchone()[0]
            if count >= 100:
                raise HTTPException(409, "Monitor quota reached")
            return {"id": create_monitor(db, workspace, row[0], body.interval_seconds), "paused": True}

    @app.patch(item)
    def reschedule(workspace: UUID, monitor: UUID, body: Schedule, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            row = db.execute(
                """UPDATE sentinel.monitors SET interval_seconds=%s
                   WHERE workspace_id=%s AND id=%s AND archived_at IS NULL RETURNING id""",
                (body.interval_seconds, workspace, monitor),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Monitor not found")
            return {"id": monitor, "interval_seconds": body.interval_seconds}

    @app.delete(item, status_code=204)
    def archive(workspace: UUID, monitor: UUID, request: Request, response: Response):
        with authorized(workspace, request, response, "monitors:write") as db:
            db.execute(
                """UPDATE sentinel.monitors SET paused=true, archived_at=clock_timestamp()
                   WHERE workspace_id=%s AND id=%s AND archived_at IS NULL""",
                (workspace, monitor),
            )

    @app.put(item + "/paused")
    def set_paused(workspace: UUID, monitor: UUID, request: Request, response: Response,
                   paused: bool):
        with authorized(workspace, request, response, "monitors:write") as db:
            row = db.execute(
                """UPDATE sentinel.monitors m SET paused=%s
                   WHERE workspace_id=%s AND id=%s AND archived_at IS NULL
                   AND (%s OR EXISTS (SELECT 1 FROM sentinel.approved_targets a
                       WHERE a.workspace_id=m.workspace_id AND a.target=m.target))
                   RETURNING paused""",
                (paused, workspace, monitor, paused),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Eligible monitor not found")
            return {"paused": row[0]}

    @app.get("/ready")
    def ready(response: Response):
        """Check the configured storage schema without retrieving tenant data."""
        response.headers["Cache-Control"] = "no-store"
        try:
            with psycopg.connect(dsn, connect_timeout=3) as db:
                db.execute("SET LOCAL statement_timeout = '2s'")
                db.execute("""SELECT w.id, m.last_started_at, m.archived_at, r.tls_expires_at,
                                     a.domain_expires_at, u.role, k.revoked_at
                              FROM sentinel.workspaces w, sentinel.monitors m,
                                   sentinel.results r, sentinel.approved_targets a,
                                   sentinel.memberships u, sentinel.api_keys k
                              WHERE FALSE""")
        except psycopg.Error:
            response.status_code = 503
            return {"status": "unavailable"}
        return {"status": "ready"}

    @app.get(item + "/assertions")
    def assertions(workspace: UUID, monitor: UUID, request: Request, response: Response,
                   expected_status: int = Query(200, ge=200, le=399),
                   max_ms: int = Query(1000, ge=1, le=60000)):
        """Evaluate the latest saved sample. Never initiate a live check."""
        with authorized(workspace, request, response, "results:read") as db:
            rows = recent_results(db, workspace, monitor, 1)
            if not rows:
                return {"passed": None, "reason": "no_sample"}
            row = rows[0]
            checks = {
                "healthy": row["healthy"],
                "status_matches": row["status_code"] == expected_status,
                "within_latency": row["response_ms"] <= max_ms,
            }
            return {"passed": all(checks.values()), "checked_at": row["checked_at"],
                    "checks": checks}
