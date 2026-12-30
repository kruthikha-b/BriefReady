"""Typed exception hierarchy for the BriefReady AI engine."""


from typing import Optional


class AIEngineError(Exception):
    """Base error raised by the AI/NLP engine."""


class AIConfigurationError(AIEngineError):
    """Raised when required Gemini configuration (API key or model) is missing or invalid."""


class AIProviderError(AIEngineError):
    """Raised when Gemini API calls fail due to network, timeout, quota, or provider errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        is_transient: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.is_transient = is_transient


class AIValidationError(AIEngineError):
    """Raised when Gemini returns empty, malformed, or schema-invalid output."""
