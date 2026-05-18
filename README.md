# MBAIntel AI

**Strategic business intelligence, MBA-level reasoning, and interview-prep mentorship from live business news.**

MBAIntel AI turns raw business headlines into premium managerial interpretation: strategic context, stakeholder tradeoffs, MBA frameworks, GDPI questions, and an integrated Intelligent MBA Mentor for deeper discussion.

It is designed to feel less like a summarizer and more like a serious intelligence product for MBA aspirants, consultants, founders, analysts, and strategy-minded readers.

![MBAIntel home preview](docs/home-preview.png)

## Why It Exists

Business news is easy to read and hard to interpret well. MBAIntel AI helps users move from “what happened” to:

- why it happened now
- who gains leverage
- who absorbs pressure
- what changes operationally
- what the strategic tension is
- how to discuss it in an MBA interview
- what a strict interviewer may challenge

The goal is not content volume. The goal is better business thinking.

## Core Features

- **Login-first personalized experience** with user interests, goals, and saved prep shelf.
- **Live business news ingestion** from monitored RSS feeds.
- **MBA relevance scoring** and category routing.
- **Article intelligence pages** with strategic analysis, stakeholder impact, frameworks, GDPI prep, counterarguments, and 60-second answers.
- **Instant article opening with background Gemma 2 9B upgrades** so uncached stories do not trap users on a loading screen.
- **Intelligent MBA Mentor** embedded inside each article for contextual strategic discussion, with GPT API routing when `OPENAI_API_KEY` is configured.
- **Per-user saved articles and mentor memory**.
- **Security-hardened backend** with HttpOnly sessions, origin checks, rate limits, CSP, prompt sanitization, and strict API validation.
- **Fallback intelligence engine** so the platform still works when the LLM is unavailable.
- **Finance-centric premium UI** with Three.js market visuals and cursor-reactive chart motion.

![MBAIntel article preview](docs/article-preview.png)

## Architecture

```mermaid
flowchart LR
  Browser["Browser"] --> UI["Frontend Experience"]
  UI --> API["Python API Server"]
  API --> Auth["Auth + Rate Limits"]
  API --> DB["SQLite Dev Store"]
  API --> News["News Ingestion"]
  API --> AI["AI Orchestration"]
  AI --> Prompt["Elite MBA Prompt"]
  AI --> LLM["Local/Trusted LLM"]
  AI --> Fallback["Sector-Aware Fallback"]
  API --> Mentor["Intelligent MBA Mentor"]
  Mentor --> Memory["Article Discussion Memory"]
```

More detail: [Architecture Overview](docs/ARCHITECTURE_OVERVIEW.md)

## Tech Stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML, CSS, vanilla JavaScript, Three.js, Motion |
| Backend | Python standard library HTTP server |
| AI | Ollama-compatible local LLM routing with deterministic fallback |
| Database | SQLite for local/staging |
| Security | PBKDF2, server-side sessions, SameSite cookies, CSP, rate limiting |
| Deployment | Docker, Render, Railway, VPS; Vercel static preview config |

## Folder Structure

```text
.
├── backend/
│   ├── run.py
│   └── mbaintel/
│       ├── analysis.py
│       ├── config.py
│       ├── llm.py
│       ├── mentor.py
│       ├── news.py
│       ├── scoring.py
│       ├── security.py
│       ├── server.py
│       └── storage.py
├── frontend/
│   ├── index.html
│   ├── article.html
│   ├── login.html
│   └── *.js / *.css
├── prompts/
├── docs/
├── experiments/
├── scripts/
├── data/
└── Dockerfile
```

Legacy experiments are archived locally in `_archive/` and ignored from production packaging.

## Local Setup

```powershell
git clone https://github.com/jayendra-jamadar/MBA-Intel.git
cd MBA-Intel
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python backend\run.py
```

Open:

```text
http://127.0.0.1:8100
```

Or on Windows:

```powershell
start.bat
```

## Environment

Copy `.env.example` into your hosting environment and set values directly.

Important variables:

```text
MBAINTEL_ENV=development
MBAINTEL_HOST=127.0.0.1
PORT=8100
MBAINTEL_ALLOWED_ORIGINS=http://127.0.0.1:8100,http://localhost:8100
MBAINTEL_USE_OLLAMA=1
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=gemma2:9b
OLLAMA_TIMEOUT_SECONDS=300
MBAINTEL_ALLOW_REMOTE_LLM=0
MBAINTEL_MENTOR_PROVIDER=auto
MBAINTEL_MENTOR_ALLOW_OLLAMA=0
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MENTOR_MODEL=gpt-5.5
OPENAI_TIMEOUT_SECONDS=45
OPENAI_REASONING_EFFORT=low
```

For production, set:

```text
MBAINTEL_ENV=production
MBAINTEL_HOST=0.0.0.0
MBAINTEL_ALLOWED_ORIGINS=https://your-domain.com
```

## AI Modes

MBAIntel can run in two modes:

- **Local LLM mode**: uses Ollama when available.
- **Fallback mode**: uses deterministic sector-aware reasoning when the model is unavailable.
- **GPT mentor mode**: set `OPENAI_API_KEY` and keep `MBAINTEL_MENTOR_PROVIDER=auto` to make Think Deeper use the OpenAI Responses API for faster, question-faithful mentor replies. If no key exists, mentor replies use the instant rules engine; Ollama mentor calls stay off unless `MBAINTEL_MENTOR_ALLOW_OLLAMA=1`.

Fallback mode keeps the product functional for demos and deployment environments where no model server is available.

## API Surface

Key endpoints:

- `GET /api/health`
- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/news`
- `POST /api/news/refresh`
- `GET /api/article/{id}`
- `POST /api/news/{id}/save`
- `GET /api/article/{id}/mentor`
- `POST /api/article/{id}/mentor`

Full reference: [API Reference](docs/API_REFERENCE.md)

## Validation

Run static release validation:

```powershell
python scripts\validate_release.py
```

Run the server, then:

```powershell
python smoke_test.py
python security_audit.py
python stress_test.py
```

Frontend syntax:

```powershell
npm run check:js
```

## Deployment

Recommended:

- Docker / VPS for full control
- Render with persistent disk
- Railway with persistent volume

```powershell
docker compose up --build
```

Deployment details: [Production Deployment Guide](docs/PRODUCTION_DEPLOYMENT.md)

## Release ZIP

```powershell
powershell -ExecutionPolicy Bypass -File scripts\package_release.ps1 -Version mbaintel-ai-production
```

Output:

```text
dist/mbaintel-ai-production.zip
```

The package excludes `.git`, `_archive`, runtime databases, virtual environments, and local build artifacts.

## Security Posture

Implemented:

- PBKDF2 password hashing
- server-side sessions
- HttpOnly SameSite cookies
- production `Secure` cookie support
- same-origin POST protection
- login brute-force throttling
- API and AI-generation rate limits
- strict JSON and article ID validation
- bounded remote HTML fetching
- prompt-injection redaction
- CSP and hardening headers

Security report: [Security Hardening Report](docs/SECURITY_HARDENING_REPORT.md)

## Product Roadmap

Near-term:

- PostgreSQL migration
- Redis-backed sessions and rate limits
- background workers for AI generation
- real OAuth and password recovery
- reading behavior analytics
- deeper personalization by MBA goal and industry interest

Scale-stage:

- queue-based news ingestion
- vector memory for article clusters
- model routing by cost/quality
- mentor quality evaluation
- admin dashboard and observability
- public deployment with CDN/WAF

## Contributing

Keep changes aligned with the product principle:

> MBAIntel should improve how users think about business, not merely increase how much content they consume.

Before opening a PR:

```powershell
python scripts\validate_release.py
python smoke_test.py
python security_audit.py
```

## License

Private project unless a license is added by the repository owner.
