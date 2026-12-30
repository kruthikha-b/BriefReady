"""Google Gemini API wrapper using the official google-genai SDK.

Handles credential validation, structured JSON output with Pydantic validation,
timeouts, bounded retries on transient failures, and safe error messages that
never expose API keys.
"""

import json
import logging
import os
import random
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional, Type, TypeVar

from dotenv import dotenv_values
from pydantic import BaseModel, ValidationError

from app.ai.errors import AIConfigurationError, AIProviderError, AIValidationError
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_PLACEHOLDER_KEYS = {
    "",
    "your-gemini-api-key-here",
    "your_api_key_here",
    "changeme",
    "replace-me",
}

_TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}
_NON_RETRYABLE_HTTP_CODES = {400, 401, 403, 404}
_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BACKOFF_SECONDS = 0.75


def _load_backend_dotenv_fallback() -> dict[str, str]:
    """Load backend/.env only when running outside backend/ cwd."""
    if not _BACKEND_ENV_PATH.is_file():
        return {}
    raw = dotenv_values(_BACKEND_ENV_PATH)
    return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}


def resolve_gemini_credentials(settings: Optional[Settings] = None) -> tuple[str, str]:
    """Resolve (api_key, model_name) securely without logging or exposing secrets."""
    if settings is not None:
        api_key = settings.gemini_api_key.strip()
        model_name = settings.gemini_model.strip()
    else:
        cfg = get_settings()
        api_key = (cfg.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        model_name = (cfg.gemini_model or os.environ.get("GEMINI_MODEL", "")).strip()
        if not api_key or api_key.lower() in _PLACEHOLDER_KEYS:
            fallback = _load_backend_dotenv_fallback()
            if fallback.get("GEMINI_API_KEY"):
                api_key = fallback["GEMINI_API_KEY"].strip()
            if not model_name and fallback.get("GEMINI_MODEL"):
                model_name = fallback["GEMINI_MODEL"].strip()

    if not api_key or api_key.lower() in _PLACEHOLDER_KEYS:
        raise AIConfigurationError(
            "GEMINI_API_KEY is missing or still set to a placeholder value in backend/.env."
        )
    if not model_name:
        raise AIConfigurationError("GEMINI_MODEL is empty; configure a valid Gemini model name.")

    return api_key, model_name


def _extract_error_code(exc: Exception) -> Optional[int]:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code
    return None


def _is_retryable_exception(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    code = _extract_error_code(exc)
    if code in _NON_RETRYABLE_HTTP_CODES:
        return False
    if code in _TRANSIENT_HTTP_CODES:
        return True
    name = type(exc).__name__.lower()
    return "timeout" in name or "connect" in name or "temporar" in name


_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{20,}")


def _sanitize_error_message(exc: Exception, api_key: str) -> str:
    msg = str(exc) or type(exc).__name__
    if api_key:
        msg = msg.replace(api_key, "[REDACTED]")
    return _API_KEY_PATTERN.sub("[REDACTED]", msg)


def format_safe_validation_errors(exc: ValidationError) -> str:
    """Summarize Pydantic ValidationError locations and messages without raw input values."""
    parts = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", [])) or "<root>"
        err_type = str(err.get("type", "validation_error"))
        msg = str(err.get("msg", "Invalid value"))
        parts.append(f"{loc} [{err_type}]: {msg}")
    return "; ".join(parts) if parts else "schema validation failed"


def _extract_response_text(response: Any) -> str:
    """Safely extract text payload from a google-genai response object."""
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, BaseModel):
            return parsed.model_dump_json()
        if isinstance(parsed, (dict, list)):
            return json.dumps(parsed)

    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    raise AIValidationError("Gemini returned an empty response with no structured content.")


class GeminiStructuredClient:
    """Thin wrapper around google-genai for schema-validated JSON generation."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        settings: Optional[Settings] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS,
        sdk_client: Any = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        jitter_fn: Callable[[float, float], float] = random.uniform,
    ) -> None:
        if api_key is not None and model_name is not None:
            resolved_key, resolved_model = api_key.strip(), model_name.strip()
            if not resolved_key or resolved_key.lower() in _PLACEHOLDER_KEYS:
                raise AIConfigurationError("GEMINI_API_KEY is missing or invalid.")
            if not resolved_model:
                raise AIConfigurationError("GEMINI_MODEL must not be empty.")
        else:
            resolved_key, resolved_model = resolve_gemini_credentials(settings)
            if api_key is not None:
                resolved_key = api_key.strip()
            if model_name is not None:
                resolved_model = model_name.strip()

        self._api_key = resolved_key
        self.model_name = resolved_model
        self.timeout_seconds = max(1.0, float(timeout_seconds))
        # Cap additional retries strictly at DEFAULT_MAX_RETRIES (2).
        self.max_retries = min(DEFAULT_MAX_RETRIES, max(0, int(max_retries)))
        self.retry_backoff_seconds = max(0.0, float(retry_backoff_seconds))
        self._sleep = sleep_fn
        self._jitter = jitter_fn
        self._sdk_client = sdk_client

    def _get_sdk_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        from google import genai
        from google.genai import types

        http_options = types.HttpOptions(timeout=int(self.timeout_seconds * 1000))
        self._sdk_client = genai.Client(api_key=self._api_key, http_options=http_options)
        return self._sdk_client

    def _compute_backoff_delay(self, attempt: int) -> float:
        """Compute exponential backoff delay with bounded jitter."""
        if self.retry_backoff_seconds <= 0:
            return 0.0
        base = self.retry_backoff_seconds * (2 ** attempt)
        jitter = float(self._jitter(0.0, base * 0.5))
        return max(0.0, base + jitter)

    def _invoke_with_retry(
        self,
        *,
        prompt: str,
        config: Any,
        response_schema: Type[BaseModel],
        parse_fn: Callable[[str], T],
    ) -> T:
        """Execute a Gemini structured-output call with bounded jittered retries.

        Retries transient provider/network failures (500, 502, 503, 504, 429, 408,
        timeouts, connection errors) up to self.max_retries additional attempts
        (maximum 2). Never retries permanent errors (400, 401, 403, 404).
        Logs only model name, HTTP status, attempt count, and sanitized details.
        """
        last_error: Optional[Exception] = None
        validation_retried = False
        attempt = 0
        total_attempts = self.max_retries + 1

        while attempt < total_attempts:
            try:
                client = self._get_sdk_client()
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=config,
                )
                raw_text = _extract_response_text(response)
                return parse_fn(raw_text)
            except ValidationError as exc:
                last_error = exc
                safe_detail = format_safe_validation_errors(exc)
                logger.warning(
                    "Gemini structured validation failed (model=%s, attempt=%d/%d): %s",
                    self.model_name,
                    attempt + 1,
                    total_attempts,
                    safe_detail,
                )
                if not validation_retried and attempt < self.max_retries:
                    validation_retried = True
                    attempt += 1
                    continue
                raise AIValidationError(
                    f"Gemini returned invalid structured output for {response_schema.__name__}: {safe_detail}"
                ) from None
            except (AIValidationError, json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Gemini returned invalid structured payload (model=%s, schema=%s, attempt=%d/%d, error=%s)",
                    self.model_name,
                    response_schema.__name__,
                    attempt + 1,
                    total_attempts,
                    type(exc).__name__,
                )
                if not validation_retried and attempt < self.max_retries:
                    validation_retried = True
                    attempt += 1
                    continue
                detail = _sanitize_error_message(exc, self._api_key)
                raise AIValidationError(
                    f"Gemini returned invalid structured output for {response_schema.__name__}: {detail}"
                ) from None
            except Exception as exc:
                last_error = exc
                detail = _sanitize_error_message(exc, self._api_key)
                code = _extract_error_code(exc)
                status_label = str(code) if code is not None else type(exc).__name__
                is_transient = _is_retryable_exception(exc)

                if is_transient and attempt < self.max_retries:
                    delay = self._compute_backoff_delay(attempt)
                    logger.warning(
                        "Transient Gemini error; retrying (model=%s, status=%s, attempt=%d/%d, delay=%.2fs): %s",
                        self.model_name,
                        status_label,
                        attempt + 1,
                        total_attempts,
                        delay,
                        detail,
                    )
                    if delay > 0:
                        self._sleep(delay)
                    attempt += 1
                    continue

                logger.error(
                    "Gemini API call failed (model=%s, status=%s, attempt=%d/%d, transient=%s): %s",
                    self.model_name,
                    status_label,
                    attempt + 1,
                    total_attempts,
                    is_transient,
                    detail,
                )
                if is_transient:
                    raise AIProviderError(
                        "The AI analysis service is temporarily unavailable due to high demand "
                        "or a network timeout. Please try again in a moment.",
                        status_code=code,
                        is_transient=True,
                    ) from None

                code_hint = f" (status {code})" if code is not None else ""
                raise AIProviderError(
                    f"Gemini API call failed{code_hint}: {detail}",
                    status_code=code,
                    is_transient=False,
                ) from None

        detail = _sanitize_error_message(last_error, self._api_key) if last_error else "unknown error"
        raise AIProviderError(
            "The AI analysis service is temporarily unavailable. Please try again in a moment. "
            f"({detail})",
            is_transient=True,
        ) from None

    def generate_json_text(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_schema: Type[BaseModel],
    ) -> str:
        """Invoke Gemini expecting structured JSON and return validated JSON text."""
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        def _parse_json(raw_text: str) -> str:
            json.loads(raw_text)
            return raw_text

        return self._invoke_with_retry(
            prompt=prompt,
            config=config,
            response_schema=response_schema,
            parse_fn=_parse_json,  # type: ignore[arg-type]
        )

    def generate_structured(
        self,
        *,
        prompt: str,
        system_instruction: str,
        response_schema: Type[T],
    ) -> T:
        """Invoke Gemini and validate structured JSON strictly against response_schema."""
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=response_schema,
        )
        return self._invoke_with_retry(
            prompt=prompt,
            config=config,
            response_schema=response_schema,
            parse_fn=response_schema.model_validate_json,
        )
