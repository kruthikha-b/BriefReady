# BriefReady API Contract

Base path: `/api`
Source of truth: [`backend/app/schemas.py`](../backend/app/schemas.py)
Mock fixture: [`docs/mock-response.json`](./mock-response.json)

## `GET /api/health`

Status in foundation: **Implemented & tested**.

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

Status in foundation: **Contract defined; returns `501 Not Implemented`**.

### Request Body (`AnalyzeRequest`)

```json
{
  "request_text": "Raw pasted client request text...",
  "client_label": "Optional non-instructional label"
}
```

- `request_text` is required, non-blank, and treated strictly as untrusted data.
- Requests exceeding `MAX_REQUEST_CHARS` (default `20000`) return `413 Request Entity Too Large`.
- Blank or malformed payloads return `422 Unprocessable Entity`.

### Error Responses

- `413`: `request_text` exceeds `MAX_REQUEST_CHARS`.
- `422`: Schema validation error.
- `501`: Returned during foundation phase until the analysis pipeline is integrated.

### Response Body `200 OK` (`AnalyzeResponse`)

| Field | Type | Description |
| --- | --- | --- |
| `original_request_text` | `string` | Verbatim client request text |
| `project_types` | `string[]` | Detected project types |
| `is_hybrid` | `boolean` | `true` when multiple project components are detected |
| `components` | `ProjectComponent[]` | Component details with confidence and evidence quotes |
| `applicable_dimensions` | `ApplicableDimension[]` | Requirement dimensions applicable to the detected project |
| `requirements` | `RequirementItem[]` | Extracted items with `Confirmed`, `Unclear`, or `Missing` status, `evidence`, `verification`, and `edit_provenance` |
| `contradictions` | `ContradictionItem[]` | Conflicting statements with linked requirement IDs and evidence |
| `readiness` | `ReadinessAssessment` | Requirement completeness `score` (0–100), `level`, `basis`, and per-dimension `breakdown` |
| `critical_blockers` | `CriticalBlocker[]` | Blocking gaps or conflicts |
| `risks` | `RiskItem[]` | Delivery, scope, budget, or timeline risks |
| `prioritised_questions` | `ClarificationQuestion[]` | Prioritised follow-up questions (British spelling in JSON key) |
| `structured_brief` | `StructuredBrief` | All 12 editable brief sections (see below) |
| `confirmed_deliverables` | `DeliverableItem[]` | Deliverables linked strictly to `Confirmed` requirements |
| `pending_decisions` | `PendingDecisionItem[]` | Unresolved `Unclear`/`Missing` decisions |
| `provenance` | `AnalysisProvenance` | `analysis_id`, `generated_at`, `model_version`, `original_request_sha256`, `input_treated_as_untrusted`, `manual_edits_present`, `last_edited_at`, `edit_history` |
| `metadata` | `Record<string, string>` | Non-authoritative metadata |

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
- `confirmed_deliverables` may only reference existing requirements whose `status` is `"Confirmed"`.
- Unresolved brief sections must have `value == "To be confirmed"`.
