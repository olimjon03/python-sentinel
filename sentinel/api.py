"""Optional local service. Importing the CLI never imports FastAPI."""
import os

from fastapi import FastAPI

VERSION = "0.1.0"


def create_app() -> FastAPI:
    schema = os.getenv("SENTINEL_API_SCHEMA", "0")
    if schema not in {"0", "1"}:
        raise ValueError("SENTINEL_API_SCHEMA must be 0 or 1")
    app = FastAPI(
        title="Sentinel API",
        version=VERSION,
        openapi_url="/openapi.json" if schema == "1" else None,
        docs_url=None,
        redoc_url=None,
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Report process liveness without contacting monitored services."""
        return {"status": "ok"}

    @app.get("/version")
    async def version() -> dict[str, str]:
        return {"version": VERSION}

    metrics = os.getenv("SENTINEL_METRICS_DSN")
    if metrics:
        import psycopg
        from fastapi.responses import PlainTextResponse

        @app.get("/metrics", include_in_schema=False)
        def scrape():
            try:
                with psycopg.connect(metrics, connect_timeout=2,
                                     options="-c statement_timeout=2000 -c default_transaction_read_only=on") as db:
                    active, incidents = db.execute("""
                        SELECT (SELECT count(*) FROM sentinel.monitors
                                WHERE NOT paused AND archived_at IS NULL),
                               (SELECT count(*) FROM sentinel.incidents WHERE recovered_at IS NULL)
                    """).fetchone()
            except psycopg.Error:
                return PlainTextResponse("Storage unavailable", status_code=503)
            return PlainTextResponse(
                f"# TYPE sentinel_active_monitors gauge\nsentinel_active_monitors {active}\n"
                f"# TYPE sentinel_open_incidents gauge\nsentinel_open_incidents {incidents}\n",
                media_type="text/plain; version=0.0.4",
            )

    from .workspace_api import install_routes
    install_routes(app)

    return app
