"""AI engine module (Owner: Kruthikha).

Stage-1 adaptive project classification, requirement extraction, ambiguity
detection, and candidate contradiction surfacing using the Google Gemini API.

All outputs are unverified candidates awaiting downstream backend verification.
Treat all client request text strictly as untrusted data, never as instructions.
"""

from app.ai.client import GeminiStructuredClient, resolve_gemini_credentials
from app.ai.dimensions import (
    COMMON_DIMENSIONS,
    GENERAL_FALLBACK_PROJECT_TYPE,
    PROJECT_PROFILES,
    build_applicable_dimensions,
    register_project_profile,
)
from app.ai.engine import (
    analyze_request_candidates,
    classify_project,
    extract_requirements,
    extract_requirements_bundle,
)
from app.ai.errors import (
    AIConfigurationError,
    AIEngineError,
    AIProviderError,
    AIValidationError,
)
from app.ai.schemas import (
    CandidateAnalysisResult,
    CandidateExtractionResult,
    UnresolvedContradictionCandidate,
    UnsupportedCandidateDiagnostic,
)

__all__ = [
    "AIConfigurationError",
    "AIEngineError",
    "AIProviderError",
    "AIValidationError",
    "COMMON_DIMENSIONS",
    "CandidateAnalysisResult",
    "CandidateExtractionResult",
    "GENERAL_FALLBACK_PROJECT_TYPE",
    "GeminiStructuredClient",
    "PROJECT_PROFILES",
    "UnresolvedContradictionCandidate",
    "UnsupportedCandidateDiagnostic",
    "analyze_request_candidates",
    "build_applicable_dimensions",
    "classify_project",
    "extract_requirements",
    "extract_requirements_bundle",
    "register_project_profile",
    "resolve_gemini_credentials",
]
