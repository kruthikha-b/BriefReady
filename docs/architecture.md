# BriefReady Architecture

BriefReady converts one pasted client request into an evidence-backed, editable project brief without inventing facts.

## Pipeline Overview

```text
Client Request (untrusted text)
  -> POST /api/analyze (FastAPI + Pydantic validation)
  -> AI Engine (classification, hybrid detection, extraction, ambiguity, missing decisions)
  -> EvidenceGuard (exact quote span verification + semantic caveat flags)
  -> Contradiction Checker (cross-requirement conflict detection & verification)
  -> ScopeLens (requirement completeness readiness score, breakdown, blockers, risks)
  -> ClarifyLoop (prioritised client clarification questions)
  -> Brief Builder (12-section brief, confirmed deliverables, pending decisions)
  -> React Frontend (highlighting, readiness visualisation, interactive editing, export)
```

## Module Ownership & Interfaces

| Owner | Module / Path | Interface |
| --- | --- | --- |
| Kruthikha | `backend/app/ai/engine.py` | `classify_project(request_text)` and `extract_requirements(request_text, applicable_dimensions)` |
| Charitha | `backend/app/main.py`, `schemas.py`, `config.py`, `routes/` | FastAPI app, shared Pydantic contract, `GET /api/health`, `POST /api/analyze` stub |
| Charitha | `backend/app/services/evidence_guard.py` | `verify_evidence(original_request_text, requirements)` |
| Charitha | `backend/app/services/contradiction_checker.py` | `detect_contradictions(original_request_text, requirements)` |
| Charitha | `backend/app/services/scope_lens.py` | `assess_scope(applicable_dimensions, requirements, contradictions)` |
| Sulakshana | `backend/app/services/clarify_loop.py` | `generate_questions(requirements, contradictions, critical_blockers)` |
| Sulakshana | `backend/app/services/brief_builder.py` | `build_brief_and_checklists(requirements, questions)` |
| Sulakshana | `frontend/src/services/`, `hooks/`, `utils/` | API client, editing/provenance state, copy/jsPDF export, Vercel/Render deployment |
| Durga | `frontend/src/pages/`, `components/` | React UI/UX, evidence highlighting, readiness visualisation, interactive editing |

## Non-Negotiable Integrity Rules

1. **Source quotations required**: `Confirmed` and `Unclear` requirements must include at least one exact quote with `start_char` and `end_char` offsets in `original_request_text`.
2. **No invented deliverables**: `Missing` decisions and unsupported claims must never enter `confirmed_deliverables`.
3. **Exact match ≠ semantic proof**: `quote_matched_exactly` confirms string presence only; `semantic_verified` is tracked separately.
4. **Explicit unknowns**: Unresolved brief sections must have value `"To be confirmed"`.
5. **Readiness meaning**: `readiness.score` (0–100) measures requirement completeness across applicable dimensions.
6. **Provenance**: Preserve `original_request_text` verbatim and record manual edits separately via `edit_provenance` and `provenance.edit_history`.
7. **Untrusted input & secrets**: Treat pasted client requests as untrusted data, enforce `MAX_REQUEST_CHARS`, keep `GEMINI_API_KEY` and `DATABASE_URL` server-side only, and never commit `.env` files.

## Planned Persistence & Deployment

- **PostgreSQL + SQLAlchemy** (optional, not wired in foundation) for persisting analyses and edit history when needed.
- **Render** for FastAPI backend hosting; **Vercel** for React/Vite frontend hosting.
