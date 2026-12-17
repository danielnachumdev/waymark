from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from waymark.api import (
    admin_access_api,
    admin_backup_api,
    admin_storage_api,
    admin_usage_api,
    artifacts_api,
    auth_api,
    collaborators_api,
    invites_api,
    me_calendar_feed_api,
    me_stats_api,
    notifications_api,
    preferences_api,
    public_calendar_feed_api,
    public_external_shares_api,
    push_subscriptions_api,
    saved_views_api,
    task_activity_api,
    task_comments_api,
    task_external_shares_api,
    task_shares_api,
    task_watches_api,
    tasks_api,
    tokens_api,
    version_api,
    webhooks_api,
)
from waymark.auth import AuthnMiddleware
from waymark.build_middleware import BuildIdMiddleware, build_id_from_settings
from waymark.config import ROOT, get_settings
from waymark.db import database, pool_timeout_handler
from waymark.mcp import WaymarkHostedMcp
from waymark.rate_limit import RateLimitMiddleware
from waymark.seed import rbac_seeder
from waymark.token_usage import TokenUsageMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    build_id = build_id_from_settings(settings)
    hosted_mcp = WaymarkHostedMcp(settings) if settings.mcp_enabled else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.database_url.startswith("sqlite"):
            Path(settings.database_url.removeprefix("sqlite:///")).parent.mkdir(
                parents=True, exist_ok=True
            )
        db = database.session()
        try:
            rbac_seeder.seed(db)
        finally:
            db.close()
        if hosted_mcp is None:
            yield
            return
        async with hosted_mcp.session_manager.run():
            yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.running_version,
        lifespan=lifespan,
    )
    # add_middleware wraps outward: last added runs first on the request.
    # Request order: CORS → Authn → TokenUsage → RateLimit → routes
    # (principal set before usage/limit; usage sees 429 from rate limit).
    # BuildId is innermost so CORS can expose X-Waymark-Build to the SPA.
    app.add_middleware(BuildIdMiddleware, build_id=build_id)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(TokenUsageMiddleware)
    app.add_middleware(AuthnMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Waymark-Build"],
    )
    pool_timeout_handler.register(app)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        body: dict[str, str] = {
            "status": "ok",
            "version": get_settings().running_version,
        }
        if build_id:
            body["build_id"] = build_id
        return body

    app.include_router(auth_api.router)
    app.include_router(admin_storage_api.router)
    app.include_router(admin_backup_api.router)
    app.include_router(admin_access_api.router)
    app.include_router(admin_usage_api.router)
    app.include_router(invites_api.router)
    app.include_router(preferences_api.router)
    app.include_router(push_subscriptions_api.router)
    app.include_router(me_calendar_feed_api.router)
    app.include_router(me_stats_api.router)
    app.include_router(collaborators_api.router)
    app.include_router(tasks_api.router)
    app.include_router(task_activity_api.router)
    app.include_router(task_comments_api.router)
    app.include_router(artifacts_api.router)
    app.include_router(task_shares_api.router)
    app.include_router(task_external_shares_api.router)
    app.include_router(public_external_shares_api.router)
    app.include_router(public_calendar_feed_api.router)
    app.include_router(task_watches_api.router)
    app.include_router(notifications_api.router)
    app.include_router(saved_views_api.router)
    app.include_router(tokens_api.router)
    app.include_router(webhooks_api.router)
    app.include_router(version_api.router)
    # Mount last so /api/* stays on FastAPI routes; MCP serves /mcp.
    if hosted_mcp is not None:
        app.mount("/", hosted_mcp.http_app)
    return app


app = create_app()


def main() -> None:
    import os

    import uvicorn

    host = os.getenv("HOST", "127.0.0.1")
    reload = os.getenv("RELOAD", "1") not in {"0", "false", "False"}
    uvicorn.run(
        "waymark.main:app",
        host=host,
        port=int(os.getenv("PORT", "8000")),
        reload=reload,
        reload_dirs=[str(ROOT / "src")] if reload else None,
    )
