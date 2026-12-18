# ComplyIndia

ComplyIndia is an AI-assisted compliance gap analyzer for Indian organizations. It maps policy documents to ISO/IEC 27001:2022, the India DPDP Act 2023, CERT-In Directions 2022, and RBI cyber security basics.

> Automated guidance, not legal advice. Verify against the official text.

## Architecture

```mermaid
flowchart LR
  Browser["Next.js UI"] --> API["FastAPI REST API"]
  API --> DB["SQLAlchemy / SQLite"]
  API --> Files["Extracted documents"]
  API --> Engine["Chunk retrieval + rule/LLM engine"]
  Engine --> Frameworks["Framework JSON libraries"]
  API --> Reports["PDF / CSV / JSON"]
```

## Local setup

1. Install Node.js 20+ and Python 3.12.
2. Copy `backend/.env.example` to `backend/.env`.
3. Install and seed:
   ```bash
   cd backend
   python -m pip install -r requirements.txt
   python seed.py
   uvicorn app.main:app --reload --port 8000
   ```
4. Start the UI:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
5. Open `http://localhost:3000`. Sign in with the demo account `demo@complyindia.local` / `demo123`, or use Continue as demo user.

## Docker

```bash
docker compose up --build
```

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy database URL |
| `GEMINI_API_KEY` | Optional Gemini API key |
| `GROQ_API_KEY` | Optional Groq API key |
| `LLM_PROVIDER` | `gemini` or `groq` |
| `JWT_SECRET` | Session signing secret |
| `COOKIE_SECURE` | Set `true` behind HTTPS |
| `FRONTEND_URL` | Allowed Next.js origin |

## How analysis works

Documents are extracted by page, chunked with overlap, and compared against each framework control. When no API key is configured, a keyword-based fallback rates controls and reports the exact matching excerpt. It does not invent evidence. With Gemini or Groq configured, the engine validates model JSON and retries malformed responses.

## Limitations

Results are automated guidance, not legal advice. Framework mappings are paraphrased summaries and may lag official guidance. LLM output can err; human review is required for compliance decisions.

## Deployment

- Vercel: deploy `frontend/` as a Next.js project and set `NEXT_PUBLIC_API_URL`.
- Render: deploy `backend/` as a Python web service, set environment variables, and use the Dockerfile or `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Use PostgreSQL in production by setting `DATABASE_URL` to a PostgreSQL SQLAlchemy URL.
