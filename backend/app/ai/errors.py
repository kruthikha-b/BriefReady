"""Typed exception hierarchy for the BriefReady AI engine."""


class AIEngineError(Exception):
    """Base error raised by the AI/NLP engine."""


class AIConfigurationError(AIEngineError):
    """Raised when required Gemini configuration (API key or model) is missing or invalid."""


class AIProviderError(AIEngineError):
    """Raised when Gemini API calls fail due to network, timeout, quota, or provider errors."""


class AIValidationError(AIEngineError):
    """Raised when Gemini returns empty, malformed, or schema-invalid output."""
