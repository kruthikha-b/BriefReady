# Team Contributions & Ownership

This project is structured so four hackathon team members can develop in parallel against a shared API contract.

| Member | Primary Ownership | Key Paths |
| --- | --- | --- |
| **Kruthikha** | AI engine, project classification, hybrid project detection, extraction, ambiguity detection, project-specific missing decisions, AI evaluation | `backend/app/ai/` |
| **Charitha** | FastAPI setup, shared schemas, EvidenceGuard, contradiction verification, ScopeLens, backend reliability | `backend/app/main.py`, `schemas.py`, `config.py`, `routes/`, `services/evidence_guard.py`, `services/contradiction_checker.py`, `services/scope_lens.py` |
| **Sulakshana** | ClarifyLoop, brief/checklist generation, frontend API connection, editing state, copy/export (jsPDF), deployment | `backend/app/services/clarify_loop.py`, `services/brief_builder.py`, `frontend/src/services/`, `hooks/`, `utils/` |
| **Durga** | React frontend, UI/UX, evidence highlighting, readiness visualisation, interactive editing | `frontend/src/pages/`, `frontend/src/components/` |

## Workflow Note

- Coordinate any changes to `backend/app/schemas.py`, `docs/api-contract.md`, and `docs/mock-response.json` together before merging.
- Keep `backend/tests/test_schemas.py` passing so mock fixtures stay synchronized with Pydantic models.
