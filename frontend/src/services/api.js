/**
 * Frontend API client for BriefReady (Owner: Sulakshana).
 *
 * Security rule: Never store backend credentials or API keys in VITE_* env vars.
 * All AI processing stays server-side behind FastAPI.
 */

const RAW_ENV =
  typeof import.meta !== "undefined" && import.meta.env ? import.meta.env : {};

export const API_BASE_URL = (
  RAW_ENV.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export const USE_MOCK_DATA = RAW_ENV.VITE_USE_MOCK_DATA === "true";

export const MAX_REQUEST_CHARS = 20000;

export class ApiError extends Error {
  constructor(
    message,
    { status = 0, code = "API_ERROR", detail = "", data = null, isNetworkError = false } = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail || message;
    this.data = data;
    this.isNetworkError = isNetworkError;
  }
}

function getFriendlyStatusMessage(status, serverDetail) {
  if (status === 413) {
    return (
      serverDetail ||
      `Your client request exceeds the ${MAX_REQUEST_CHARS.toLocaleString()}-character limit.`
    );
  }
  if (status === 422) {
    return (
      serverDetail ||
      "The request could not be processed. Please paste non-empty client request text and try again."
    );
  }
  if (status === 501) {
    return (
      serverDetail ||
      "The live analysis endpoint is not yet enabled on the backend. Enable VITE_USE_MOCK_DATA=true to use the mock fixture."
    );
  }
  if (status === 502 || status === 503 || status === 504) {
    return (
      serverDetail ||
      "The analysis service is temporarily unavailable. Please try again shortly."
    );
  }
  return serverDetail || `Request failed with status ${status}.`;
}

function validateAnalyzeResponseShape(payload) {
  if (!payload || typeof payload !== "object") {
    throw new ApiError("Server returned an invalid empty analysis response.", {
      status: 502,
      code: "INVALID_RESPONSE",
    });
  }
  if (typeof payload.original_request_text !== "string") {
    throw new ApiError("Analysis response is missing original_request_text.", {
      status: 502,
      code: "INVALID_RESPONSE",
    });
  }
  if (!Array.isArray(payload.requirements)) {
    throw new ApiError("Analysis response is missing the requirements list.", {
      status: 502,
      code: "INVALID_RESPONSE",
    });
  }
  if (!payload.structured_brief || typeof payload.structured_brief !== "object") {
    throw new ApiError("Analysis response is missing structured_brief.", {
      status: 502,
      code: "INVALID_RESPONSE",
    });
  }
  return payload;
}

async function parseErrorResponse(response) {
  let payload = null;
  let serverDetail = "";
  let code = `HTTP_${response.status}`;

  try {
    payload = await response.json();
    if (typeof payload?.detail === "string") {
      serverDetail = payload.detail;
    } else if (Array.isArray(payload?.detail) && payload.detail.length > 0) {
      serverDetail = payload.detail
        .map((item) => item?.msg || JSON.stringify(item))
        .join("; ");
    } else if (typeof payload?.error === "string") {
      serverDetail = payload.error;
    }
    if (typeof payload?.code === "string") {
      code = payload.code;
    }
  } catch {
    // Non-JSON error body; keep default status message.
  }

  return new ApiError(getFriendlyStatusMessage(response.status, serverDetail), {
    status: response.status,
    code,
    detail: serverDetail || getFriendlyStatusMessage(response.status, ""),
    data: payload,
  });
}

function createAbortControllerWithTimeout(externalSignal, timeoutMs) {
  const controller = new AbortController();
  let timeoutId = null;

  const onExternalAbort = () => controller.abort(externalSignal?.reason);
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort(externalSignal.reason);
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  if (timeoutMs && timeoutMs > 0) {
    timeoutId = setTimeout(() => {
      controller.abort(new ApiError("The request timed out. Please try again.", {
        status: 408,
        code: "TIMEOUT",
      }));
    }, timeoutMs);
  }

  const cleanup = () => {
    if (timeoutId) clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  };

  return { signal: controller.signal, cleanup };
}

/**
 * Check backend health via GET /api/health.
 */
export async function fetchHealth({
  baseUrl = API_BASE_URL,
  signal,
  timeoutMs = 10000,
  fetchImpl = fetch,
} = {}) {
  const { signal: combinedSignal, cleanup } = createAbortControllerWithTimeout(
    signal,
    timeoutMs
  );
  try {
    const response = await fetchImpl(`${baseUrl.replace(/\/+$/, "")}/api/health`, {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: combinedSignal,
    });
    if (!response.ok) {
      throw await parseErrorResponse(response);
    }
    return await response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error?.name === "AbortError") {
      throw new ApiError("Health check timed out or was cancelled.", {
        status: 408,
        code: "TIMEOUT",
        isNetworkError: true,
      });
    }
    throw new ApiError(
      error?.message || "Unable to reach the BriefReady API server.",
      { status: 0, code: "NETWORK_ERROR", isNetworkError: true }
    );
  } finally {
    cleanup();
  }
}

/**
 * Analyze a raw pasted client request via POST /api/analyze.
 *
 * Preserves compatibility with Durga's call signature:
 *   analyzeRequest(requestText, clientLabel)
 *
 * Never silently falls back to mock data when the live API fails.
 */
export async function analyzeRequest(
  requestText,
  clientLabel = undefined,
  options = {}
) {
  const {
    baseUrl = API_BASE_URL,
    useMock = false,
    mockFixture = null,
    signal,
    timeoutMs = 60000,
    fetchImpl = fetch,
  } = options;

  if (typeof requestText !== "string" || !requestText.trim()) {
    throw new ApiError("Please paste a client project request before analyzing.", {
      status: 422,
      code: "VALIDATION_ERROR",
    });
  }

  const charCount = Array.from(requestText).length;
  if (charCount > MAX_REQUEST_CHARS) {
    throw new ApiError(
      `Request exceeds the ${MAX_REQUEST_CHARS.toLocaleString()}-character limit (${charCount.toLocaleString()} characters entered).`,
      {
        status: 413,
        code: "PAYLOAD_TOO_LARGE",
      }
    );
  }

  if (useMock && mockFixture) {
    return validateAnalyzeResponseShape(JSON.parse(JSON.stringify(mockFixture)));
  }

  const body = { request_text: requestText };
  if (typeof clientLabel === "string" && clientLabel.trim()) {
    body.client_label = clientLabel.trim().slice(0, 120);
  }

  const { signal: combinedSignal, cleanup } = createAbortControllerWithTimeout(
    signal,
    timeoutMs
  );

  try {
    const response = await fetchImpl(`${baseUrl.replace(/\/+$/, "")}/api/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(body),
      signal: combinedSignal,
    });

    if (!response.ok) {
      throw await parseErrorResponse(response);
    }

    let data;
    try {
      data = await response.json();
    } catch {
      throw new ApiError("Server returned invalid JSON for analysis response.", {
        status: 502,
        code: "INVALID_JSON",
      });
    }

    return validateAnalyzeResponseShape(data);
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error?.name === "AbortError") {
      throw new ApiError("Analysis request timed out or was cancelled.", {
        status: 408,
        code: "TIMEOUT",
        isNetworkError: true,
      });
    }
    throw new ApiError(
      "Could not connect to the BriefReady backend. Check that the API server is running and CORS is configured.",
      {
        status: 0,
        code: "NETWORK_ERROR",
        detail: error?.message || "Network request failed.",
        isNetworkError: true,
      }
    );
  } finally {
    cleanup();
  }
}
