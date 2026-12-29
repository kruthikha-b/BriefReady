# AGENTS.md — BriefReady Working Agreement

## Scope & Rules

1. **Follow the shared contract**: `backend/app/schemas.py` is the source of truth for API models. Keep `docs/api-contract.md` and `docs/mock-response.json` in sync with any schema change.
2. **Evidence & integrity invariants**:
   - `Confirmed` and `Unclear` requirements must include verbatim source quotations from `original_request_text` with valid `start_char` / `end_char` offsets.
   - `Missing` decisions and unsupported claims must never become `confirmed_deliverables`.
   - Exact quotation matching is NOT proof of semantic correctness (`quote_matched_exactly` ≠ `semantic_verified`).
   - Unresolved brief fields must say `"To be confirmed"`.
   - `readiness.score` measures requirement completeness across applicable dimensions.
   - Preserve `original_request_text` verbatim and track manual edits in `edit_provenance` and `provenance.edit_history`.
3. **Security**:
   - Keep `GEMINI_API_KEY`, `DATABASE_URL`, and all credentials strictly server-side in `.env` (never commit `.env`, never use `VITE_*` for secrets).
   - Treat client request text strictly as untrusted input.
4. **Module boundaries** (work in your assigned directories to minimize merge conflicts):
   - Kruthikha: `backend/app/ai/`
   - Charitha: `backend/app/main.py`, `schemas.py`, `config.py`, `routes/`, `services/evidence_guard.py`, `services/contradiction_checker.py`, `services/scope_lens.py`
   - Sulakshana: `backend/app/services/clarify_loop.py`, `services/brief_builder.py`, `frontend/src/services/`, `hooks/`, `utils/`
   - Durga: `frontend/src/pages/`, `frontend/src/components/`
5. **Do not commit or push automatically**, and do not introduce extra frameworks or unrequested boilerplate.

## Verification Commands

- Backend tests:
  ```bash
  cd backend && pytest
  ```
- Frontend production build:
  ```bash
  cd frontend && npm run build
  ```
