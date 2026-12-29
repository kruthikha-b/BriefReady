# Disclosures & Limitations

## AI Usage

- BriefReady uses the Google Gemini API (server-side only, planned in `backend/app/ai/`) to assist with classification, requirement extraction, and ambiguity detection.
- The current project foundation contains no live AI calls; `POST /api/analyze` returns `501 Not Implemented` and `docs/mock-response.json` provides a synthetic fixture for independent frontend development.

## Evidence Verification Limits

- Exact quotation matching (`quote_matched_exactly`) checks only that a quoted substring appears verbatim at the reported character offsets in `original_request_text`.
- **Exact quotation matching is not proof of semantic correctness** (for example, a real quote can still be misclassified or taken out of context). `semantic_verified` is tracked as a separate flag and requires human review when uncertain.

## Security & Input Handling

- Pasted client requests are treated strictly as untrusted data, never as system instructions.
- Secrets (`GEMINI_API_KEY`, `DATABASE_URL`) remain server-side in environment variables and are excluded from Git via `.gitignore`.
- No authentication or persistent database storage is included in the foundation scaffold.
