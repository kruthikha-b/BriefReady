from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routes import analyze, health


def create_app() -> FastAPI:
    """Create and configure the BriefReady FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Evidence-based project requirement analysis and brief generation API. "
            "Foundation scaffold: GET /api/health is active; POST /api/analyze returns 501."
        ),
        debug=settings.debug,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    application.include_router(health.router, prefix="/api")
    application.include_router(analyze.router, prefix="/api")

    return application


app = create_app()
