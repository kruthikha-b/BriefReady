from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.schemas import AnalyzeRequest, AnalyzeResponse, ErrorResponse

router = APIRouter(tags=["analysis"])


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    responses={
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_501_NOT_IMPLEMENTED: {"model": ErrorResponse},
    },
    summary="Analyze a client request (not yet implemented)",
)
def analyze_request(
    payload: AnalyzeRequest,
    settings: Settings = Depends(get_settings),
) -> AnalyzeResponse:
    """Placeholder endpoint for the upcoming analysis pipeline.

    Enforces basic input length guardrails and explicitly returns 501 until the
    AI engine, EvidenceGuard, ScopeLens, and ClarifyLoop modules are integrated.
    """
    if len(payload.request_text) > settings.max_request_chars:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"request_text exceeds maximum allowed length of {settings.max_request_chars} characters.",
        )

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="POST /api/analyze is defined in the shared contract but not yet implemented in the project foundation. Use docs/mock-response.json for frontend integration.",
    )
