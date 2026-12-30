# BriefReady API Contract

Base path: `/api`
Source of truth: [`backend/app/schemas.py`](../backend/app/schemas.py)
Mock fixture: [`docs/mock-response.json`](./mock-response.json)

## `GET /api/health`

Status: **Implemented & tested**.

### Response `200 OK`

```json
{
  "status": "ok",
  "service": "BriefReady API",
  "version": "0.1.0",
  "environment": "development",
  "timestamp": "2026-12-29T18:00:00Z"
}
```

## `POST /api/analyze`

Status: **Orchestration implemented; awaits Sulakshana's `ClarifyLoop` and `BriefBuilder`**.

Runs the pipeline:
`AI candidate analysis` → `EvidenceGuard` → `Contradiction processing` → `ScopeLens` → `ClarifyLoop` (Sulakshana) → `BriefBuilder` (Sulakshana) → validated `AnalyzeResponse`.

If `ClarifyLoop` or `BriefBuilder` is not yet implemented, the endpoint raises **`501 Not Implemented`** honestly rather than returning fabricated mock data.

### Request Body (`AnalyzeRequest`)

```json
{
  "request_text": "Raw pasted client request text...",
  "client_label": "Optional non-instructional label"
}
```

- `request_text` is required, non-blank, and treated strictly as untrusted data (never logged).
- `extra="forbid"` rejects unknown fields.
- Requests exceeding `MAX_REQUEST_CHARS` (default `20000`) return `413 Payload Too Large`.
- Blank or malformed payloads return `422 Unprocessable Entity`.

### Error Envelope (`ErrorResponse`)

All API errors return:

```json
{
  "error": "Human-readable error category",
  "detail": "Sanitized detail message (no secrets or request text)",
  "code": "MACHINE_READABLE_CODE"
}
```

### Error Responses

- `413` (`REQUEST_TOO_LARGE`): `request_text` exceeds `MAX_REQUEST_CHARS`.
- `422` (`VALIDATION_ERROR`): Schema or payload validation error.
- `501` (`NOT_IMPLEMENTED`): Downstream `ClarifyLoop` or `BriefBuilder` dependency is not yet implemented.
- `502` (`AI_PROVIDER_ERROR` / `AI_VALIDATION_ERROR` / `AI_ENGINE_ERROR`): Upstream Gemini call failed or returned invalid structured output.
- `503` (`AI_CONFIGURATION_ERROR` / `AI_SERVICE_UNAVAILABLE`): Missing/invalid `GEMINI_API_KEY` or `GEMINI_MODEL`, or Gemini remained temporarily unavailable after bounded retries.
- `500` (`INTERNAL_SERVER_ERROR`): Unexpected server error (sanitized).

### Response Body `200 OK` (`AnalyzeResponse`)

| Field | Type | Description |
| --- | --- | --- |
| `original_request_text` | `string` | Verbatim client request text |
| `project_types` | `string[]` | Detected project types |
| `is_hybrid` | `boolean` | `true` when multiple project components are detected |
| `components` | `ProjectComponent[]` | Component details with confidence and verified evidence quotes |
| `applicable_dimensions` | `ApplicableDimension[]` | Requirement dimensions applicable to the detected project |
| `requirements` | `RequirementItem[]` | Extracted items with `Confirmed`, `Unclear`, or `Missing` status, `evidence`, `verification`, and `edit_provenance` |
| `contradictions` | `ContradictionItem[]` | Verified/linked conflicts with ≥2 distinct grounded requirement IDs and evidence |
| `readiness` | `ReadinessAssessment` | Requirement completeness `score` (0–100), `level`, `basis`, human-readable `reasoning` *(added backward-compatible optional default `""`)*, and per-dimension `breakdown` |
| `critical_blockers` | `CriticalBlocker[]` | Blocking gaps or conflicts (reported independently of `readiness.score`) |
| `risks` | `RiskItem[]` | Scope, deadline, budget, dependency, contradiction, and extraction risks |
| `prioritised_questions` | `ClarificationQuestion[]` | Prioritised follow-up questions (British spelling in JSON key) |
| `structured_brief` | `StructuredBrief` | All 12 editable brief sections (see below) |
| `confirmed_deliverables` | `DeliverableItem[]` | Deliverables linked strictly to `Confirmed` requirements |
| `pending_decisions` | `PendingDecisionItem[]` | Unresolved `Unclear`/`Missing` decisions |
| `unsupported_candidates` | `UnsupportedCandidateReview[]` | *(Backward-compatible addition, defaults to `[]`)* Extraction/evidence failures (`unsupported_quote_candidate`, `partial_unmatched_quote`, `invalid_empty_description`) where AI-cited quotes failed grounding or descriptions were empty; never promoted to confirmed scope and never misclassified as `Missing` |
| `unresolved_contradictions` | `UnresolvedContradictionReview[]` | *(Backward-compatible addition, defaults to `[]`)* Potential conflicts with 0 or 1 linked requirement IDs preserved without inventing unrelated links |
| `requirement_components` | `Record<string, string[]>` | *(Backward-compatible addition, defaults to `{}`)* Mapping from requirement ID to associated project component names |
| `provenance` | `AnalysisProvenance` | `analysis_id`, `generated_at`, `model_version`, `original_request_sha256`, `input_treated_as_untrusted`, `manual_edits_present`, `last_edited_at`, `edit_history` |
| `metadata` | `Record<string, string>` | Non-authoritative metadata (includes pipeline counts and `storage_mode: "stateless"`) |

### `structured_brief` Required Sections

Each section contains `{ value, status, requirement_ids, edit_provenance }`, where `status` is `"Confirmed" | "Partial" | "To be confirmed"`:

1. `objectives`
2. `scope`
3. `features`
4. `constraints`
5. `budget`
6. `timeline`
7. `responsibilities`
8. `dependencies`
9. `acceptance_criteria`
10. `exclusions`
11. `revision_limits`
12. `written_scope_confirmation`

When `status` is `"To be confirmed"`, `value` must be exactly `"To be confirmed"`.

### Contract Invariants (Enforced by Pydantic)

- `Confirmed` and `Unclear` requirements must contain at least one `EvidenceQuote`.
- If `verification.quote_matched_exactly` is `true`, `original_request_text[start_char:end_char]` must equal `quote`.
- `quote_matched_exactly` is **never** proof of `semantic_verified`.
- Evidence spans on requirements, components, contradictions, and unresolved contradictions must not exceed `len(original_request_text)`.
- `confirmed_deliverables` may only reference existing requirements whose `status` is `"Confirmed"`.
- Unresolved brief sections must have `value == "To be confirmed"`.
- `readiness.score` measures requirement completeness (`resolved applicable weight / total applicable weight * 100`), not project feasibility or probability of success.

### Storage Approach (MVP)

Stateless FastAPI analysis API (`metadata.storage_mode = "stateless"`). PostgreSQL/SQLAlchemy remain optional and commented out in `backend/requirements.txt`; no authentication or project-history storage is included in the MVP.

### Integration Notes for Team Members

- **Sulakshana (`clarify_loop.py`, `brief_builder.py`)**: Keep existing signatures (`generate_questions(requirements, contradictions, critical_blockers)` and `build_brief_and_checklists(requirements, questions)`). Requirements passed into `ClarifyLoop` and `BriefBuilder` have already passed `EvidenceGuard` and `Contradiction Processing`, so conflicting items are already `Unclear` and ungrounded claims are separated into `unsupported_candidates`. Treat `readiness.reasoning` as optional display text and ensure conflicting decisions map to `"To be confirmed"` in `structured_brief`.
- **Durga (`frontend/src/pages/`, `components/`)**: Existing response fields are unchanged. Three new optional fields (`unsupported_candidates`, `unresolved_contradictions`, `requirement_components`) and `readiness.reasoning` are now available on `AnalyzeResponse` to surface extraction failures, unlinked conflict candidates, component tags, and explainable readiness reasoning.
