# BriefReady — migrated stack package

This package preserves the existing BriefReady FastAPI domain/backend and introduces a Next.js + React + Tailwind entry point, PostgreSQL/MySQL connection support, and Docker Compose for local PostgreSQL development.

## Important migration status

The existing frontend is retained intact as a compatibility workspace under `backend/static` and is served at `/legacy`. The Next.js home page is a React dashboard shell that reads the existing `/api/dashboard` endpoint. This is an incremental migration, **not yet a full component-by-component rewrite of the original 86 KB JavaScript interface into React**. Keeping the legacy workspace available avoids silently losing existing workflows while that rewrite is completed.

## Preserved capabilities

All original backend modules and routes are retained, including project lifecycle, request revisions, PII masking, analysis/re-analysis, findings, questions and client responses, share links, question library, brief versions, approvals, brief comparison, PDF export, checklists, scope items, dependency edges, scope-change review, activity log and settings. Original analyzer, PDF generator, seed data, graph JavaScript and tests are included.

## Run with Docker Compose (PostgreSQL)

From this directory:

```bash
docker compose up --build
```

Open:
- Next.js React entry: http://localhost:3000
- Original complete workspace: http://localhost:3000/legacy
- FastAPI docs: http://localhost:8000/docs

## Configure Gemini AI

1. Start the backend and open the original workspace at `http://localhost:3000/legacy`.
2. Open **Settings** and select **Google Gemini API** as the provider.
3. Paste your Gemini API key into the Gemini API Key field and set the model (the default is `gemini-3.8-flash`).
4. Click **Save Settings**. After saving, the key is never returned to the browser; the field shows that a key is saved. Leave the key field blank when changing other settings to keep the saved key.
5. Create a new project or open a project and run **Re-analyze** to run the selected provider against that project's actual request text.

If Gemini is selected but the key is missing, invalid, the model is unavailable, or Gemini returns an unusable response, BriefReady now shows an API error instead of silently presenting built-in analysis as an AI result. The built-in analyzer remains available only when explicitly selected in Settings.

For environment-based configuration, copy `backend/.env.example` to `backend/.env` and set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and optionally `GEMINI_MODEL`. Keep this file private.

## Run without Docker (Windows-friendly)

Docker is not required. Install Python 3.11+ and Node.js LTS, then:

1. Double-click `start-backend-windows.bat` and wait for the API to start on port 8000.
2. In a second terminal, run `start-frontend-windows.bat` and wait for Next.js to start on port 3000.
3. Open `http://localhost:3000/legacy` for the complete original BriefReady workspace, or `http://localhost:3000` for the dashboard.

The batch files create a local Python virtual environment and install dependencies when needed. If you prefer manual setup:

1. Backend:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

2. Frontend, in a second terminal:

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000. For local SQLite, leave `DATABASE_URL=sqlite:///./briefready.db`. For PostgreSQL or MySQL, set the appropriate URL in the backend environment. PostgreSQL uses `postgresql+psycopg://...`; MySQL uses `mysql+pymysql://...`.

## Notes

- Never commit production database credentials or LLM API keys.
- The original `test_app.py` is retained under `backend/`.
- Run backend tests from `backend/` using `pytest`.
- The database schema is created by the existing SQLAlchemy application startup logic. For production, add managed migrations (Alembic) before schema evolution.
- The default local Compose credentials are development-only; replace them before deployment.
