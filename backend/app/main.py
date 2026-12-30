import logging
import os
import re
from typing import Dict

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.errors import (
    AIConfigurationError,
    AIEngineError,
    AIProviderError,
    AIValidationError,
)
from app.config import Settings, get_settings
from app.routes import analyze, health
from app.schemas import ErrorResponse

logger = logging.getLogger(__name__)

_HTTP_ERROR_MAP: Dict[int, tuple[str, str]] = {
    status.HTTP_400_BAD_REQUEST: ("Bad Request", "BAD_REQUEST"),
    status.HTTP_404_NOT_FOUND: ("Not Found", "NOT_FOUND"),
    status.HTTP_413_CONTENT_TOO_LARGE: ("Payload Too Large", "REQUEST_TOO_LARGE"),
    status.HTTP_422_UNPROCESSABLE_CONTENT: ("Validation Error", "VALIDATION_ERROR"),
    status.HTTP_501_NOT_IMPLEMENTED: ("Not Implemented", "NOT_IMPLEMENTED"),
    status.HTTP_502_BAD_GATEWAY: ("Bad Gateway", "BAD_GATEWAY"),
    status.HTTP_503_SERVICE_UNAVAILABLE: ("Service Unavailable", "SERVICE_UNAVAILABLE"),
}


_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")
_DB_CRED_PATTERN = re.compile(r"://[^/\s:@]+:[^/\s@]+@")


def _sanitize_secret_text(message: str, settings: Settings) -> str:
    """Redact configured server-side credentials and secret patterns from error text."""
    sanitized = message
    candidates = [
        settings.gemini_api_key,
        settings.database_url,
        os.environ.get("GEMINI_API_KEY", ""),
        os.environ.get("DATABASE_URL", ""),
    ]
    for secret in candidates:
        if secret and secret.strip():
            sanitized = sanitized.replace(secret.strip(), "[REDACTED]")
    sanitized = _API_KEY_PATTERN.sub("[REDACTED]", sanitized)
    sanitized = _DB_CRED_PATTERN.sub("://[REDACTED]@", sanitized)
    return sanitized


def _error_response(status_code: int, error: str, detail: str, code: str) -> JSONResponse:
    payload = ErrorResponse(error=error, detail=detail, code=code)
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def create_app() -> FastAPI:
    """Create and configure the BriefReady FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Evidence-based project requirement analysis and brief generation API. "
            "Stage-1 AI, EvidenceGuard, Contradiction Processing, and ScopeLens are active; "
            "downstream ClarifyLoop and BriefBuilder return 501 until integrated."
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

    @application.exception_handler(HTTPException)
    async def handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
        label, code = _HTTP_ERROR_MAP.get(exc.status_code, ("HTTP Error", f"HTTP_{exc.status_code}"))
        detail = _sanitize_secret_text(str(exc.detail), settings)
        return _error_response(exc.status_code, label, detail, code)

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Summarize field paths and messages without echoing raw request bodies.
        safe_errors = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []))
            msg = str(err.get("msg", "Invalid value"))
            safe_errors.append(f"{loc}: {msg}" if loc else msg)
        detail = "; ".join(safe_errors) or "Request validation failed."
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Validation Error",
            detail,
            "VALIDATION_ERROR",
        )

    @application.exception_handler(AIConfigurationError)
    async def handle_ai_config_error(_: Request, exc: AIConfigurationError) -> JSONResponse:
        logger.error("AI configuration error occurred: %s", type(exc).__name__)
        detail = _sanitize_secret_text(str(exc), settings)
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "AI Service Not Configured",
            detail,
            "AI_CONFIGURATION_ERROR",
        )

    @application.exception_handler(AIValidationError)
    async def handle_ai_validation_error(_: Request, exc: AIValidationError) -> JSONResponse:
        logger.warning("AI structured output validation error: %s", type(exc).__name__)
        detail = _sanitize_secret_text(str(exc), settings)
        return _error_response(
            status.HTTP_502_BAD_GATEWAY,
            "AI Output Validation Failed",
            detail,
            "AI_VALIDATION_ERROR",
        )

    @application.exception_handler(AIProviderError)
    async def handle_ai_provider_error(_: Request, exc: AIProviderError) -> JSONResponse:
        logger.error(
            "AI provider failure: %s (status=%s, transient=%s)",
            type(exc).__name__,
            exc.status_code,
            exc.is_transient,
        )
        detail = _sanitize_secret_text(str(exc), settings)
        if exc.is_transient:
            return _error_response(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "AI Service Temporarily Unavailable",
                detail,
                "AI_SERVICE_UNAVAILABLE",
            )
        return _error_response(
            status.HTTP_502_BAD_GATEWAY,
            "AI Provider Error",
            detail,
            "AI_PROVIDER_ERROR",
        )

    @application.exception_handler(AIEngineError)
    async def handle_ai_engine_error(_: Request, exc: AIEngineError) -> JSONResponse:
        logger.error("AI engine failure: %s", type(exc).__name__)
        detail = _sanitize_secret_text(str(exc), settings)
        return _error_response(
            status.HTTP_502_BAD_GATEWAY,
            "AI Engine Error",
            detail,
            "AI_ENGINE_ERROR",
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled backend error: %s", type(exc).__name__)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Internal Server Error",
            "An unexpected server error occurred.",
            "INTERNAL_SERVER_ERROR",
        )

    application.include_router(health.router, prefix="/api")
    application.include_router(analyze.router, prefix="/api")

    return application


app = create_app()
