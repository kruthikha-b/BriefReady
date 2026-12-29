# BriefReady

AI-powered, evidence-based project requirement analysis and brief generation platform. BriefReady converts one pasted client request into an editable project brief by separating **Confirmed**, **Unclear**, and **Missing** requirements, citing exact source wording, assessing requirement completeness, and generating prioritised clarification questions and deliverables checklists without inventing facts.

## Repository Structure

```text
backend/        FastAPI + Pydantic API, module stubs, and Pytest suite
frontend/       React + Vite + Tailwind CSS foundation shell (jsPDF included)
docs/           Architecture, API contract, mock fixture, team ownership, disclosures
AGENTS.md       Repository rules and verification commands for agents/contributors
```

## Foundation Status

- `GET /api/health` — Implemented and tested.
- `POST /api/analyze` — Defined in shared Pydantic schemas and documented in [`docs/api-contract.md`](docs/api-contract.md); explicitly returns `501 Not Implemented` until feature modules are integrated.
- [`docs/mock-response.json`](docs/mock-response.json) — Complete, schema-validated mock fixture for parallel frontend development.

## Local Setup & Startup

### Backend (FastAPI)

Requires Python 3.11+ (or 3.10+).

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run tests:

```bash
cd backend
source .venv/bin/activate
pytest
```

### Frontend (React + Vite + Tailwind CSS)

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

## Team Ownership

See [`docs/contributions.md`](docs/contributions.md) and [`docs/architecture.md`](docs/architecture.md).

## Disclosures & Integrity Rules

See [`docs/disclosures.md`](docs/disclosures.md) and [`AGENTS.md`](AGENTS.md). Keep all API keys server-side and never commit `.env` files.
