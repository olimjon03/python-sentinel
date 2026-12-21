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

    from .workspace_api import install_routes
    install_routes(app)

    return app
