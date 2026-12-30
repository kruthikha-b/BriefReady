# BriefReady — Setup, Deployment & Integration Guide

Owner: Sulakshana (`feature/brief-workflow`)

## Security Rules

- Keep `GEMINI_API_KEY`, `DATABASE_URL`, and all backend credentials strictly server-side (Render dashboard or local `backend/.env`).
- Never commit `.env` files.
- Never place secrets in `VITE_*` variables — Vite bundles them into public browser code.
- Only public values belong in `frontend/.env`:
  - `VITE_API_BASE_URL` (e.g. `https://briefready-api.onrender.com`)
  - `VITE_USE_MOCK_DATA` (`"true"` for independent mock dev, `"false"` for live API)

---

## Local Setup

### Backend (FastAPI)

Requires Python 3.11+ (3.12 supported).

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Verify:

- `GET http://localhost:8000/api/health`
- `pytest` (from `backend/`)

### Frontend (React + Vite)

Requires Node.js 20+.

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Build for production:

```bash
cd frontend
npm run build
```

---

## Deploying Backend on Render

`render.yaml` is included at the repository root as a Render Blueprint:

1. Push the repository to GitHub (after team review).
2. In Render, choose **New -> Blueprint** (or **New -> Web Service** with Root Directory `backend`).
3. Confirm settings:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/api/health`
4. Configure Environment Variables in the Render dashboard:
   - `APP_ENV=production`
   - `DEBUG=false`
   - `MAX_REQUEST_CHARS=20000`
   - `GEMINI_API_KEY=<your server-side key>` (secret)
   - `GEMINI_MODEL=gemini-3.5-flash-lite`
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app` (comma-separated if adding preview/local origins)
   - `DATABASE_URL=<optional>` (only if persistence is later enabled)
5. Confirm `https://<your-render-service>.onrender.com/api/health` returns `200 OK`.

---

## Deploying Frontend on Vercel

`frontend/vercel.json` configures Vite build output, SPA rewrites, and basic headers:

1. In Vercel, import the repository and set **Root Directory** to `frontend`.
2. Framework preset: **Vite** (`npm run build` -> `dist`).
3. Configure Environment Variables in Vercel:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
   - `VITE_USE_MOCK_DATA=false` (set to `true` only for mock preview deployments)
   - Do **not** add `GEMINI_API_KEY` or `DATABASE_URL` here.
4. Deploy and copy the final Vercel origin into Render's `CORS_ORIGINS`.

---

## Integration Guide for Teammates

### Backend Pipeline (Charitha — `backend/app/routes/analyze.py`)

Both functions preserve the shared foundation signatures verbatim:

```python
from app.services.clarify_loop import generate_questions
from app.services.brief_builder import build_brief_and_checklists

questions = generate_questions(
    conflict_result.requirements,
    conflict_result.contradictions,
    scope_result.critical_blockers,
)
structured_brief, confirmed_deliverables, pending_decisions = build_brief_and_checklists(
    conflict_result.requirements,
    questions,
)
```

Optional keyword-only extensions are also supported once wired:

```python
questions = generate_questions(
    conflict_result.requirements,
    conflict_result.contradictions,
    scope_result.critical_blockers,
    unsupported_candidates=guard_result.unsupported_candidates,
    unresolved_contradictions=conflict_result.unresolved_contradictions,
)
structured_brief, confirmed_deliverables, pending_decisions = build_brief_and_checklists(
    conflict_result.requirements,
    questions,
    contradictions=conflict_result.contradictions,
    critical_blockers=scope_result.critical_blockers,
    project_types=candidates.project_types,
    unsupported_candidates=guard_result.unsupported_candidates,
)
```

### Frontend Workspace (Durga — `frontend/src/pages/` & `components/`)

Import directly from Sulakshana's modules without duplicating components:

- API client (`frontend/src/services/api.js`):
  - `analyzeRequest(requestText, clientLabel, options?)`
  - `fetchHealth(options?)`
  - `ApiError`, `API_BASE_URL`, `USE_MOCK_DATA`, `MAX_REQUEST_CHARS`
- Reusable hooks (`frontend/src/hooks/index.js`):
  - `useAnalysis({ useMock, mockFixture })` -> `{ data, loading, error, dataSource, runAnalysis, clearAnalysis }`
  - `useBriefState(initialAnalysis, { defaultEditedBy })` -> `{ analysis, originalSnapshot, error, hasManualEdits, manualEditCount, originalRequestText, updateRequirement, updateQuestion, addQuestion, removeQuestion, updateBriefSection, updateScopeConfirmation, syncScopeConfirmation, toggleDeliverable, updateDeliverable, addDeliverable, removeDeliverable, updatePendingDecision, resetToOriginal, clearError, copySection, copyQuestionById, copyQuestions, copyConfirmation, copyFullBrief, exportPdf }`
- Copy / export / evidence utilities (`frontend/src/utils/index.js`):
  - `copyBriefSection`, `copyQuestion`, `copyAllQuestions`, `copyScopeConfirmation`, `copyCompleteBrief`, `copyTextToClipboard`
  - `formatBriefSectionText`, `formatQuestionText`, `formatQuestionsListText`, `formatDeliverablesChecklistText`, `formatPendingDecisionsText`, `formatScopeConfirmationText`, `formatCompleteBriefText`
  - `exportBriefToPdf`, `buildBriefPdfDocument`, `buildPdfFilename`
  - `verifyQuoteOffset`, `buildTextSegments`, `computeLineNumber`
