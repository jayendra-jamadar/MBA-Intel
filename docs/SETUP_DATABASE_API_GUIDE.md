# MBAIntel AI Setup, Database, and API Guide

This guide explains the production root build in simple English.

## 1. Run Locally

```powershell
cd C:\Users\jayen\Documents\Codex\2026-05-16\files-mentioned-by-the-user-mbaintel
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python backend\run.py
```

Open:

```text
http://127.0.0.1:8100
```

## 2. Environment Variables

| Setting | Meaning |
| --- | --- |
| `MBAINTEL_PORT` | App port. Default: `8100`. |
| `PORT` | Cloud-platform port fallback. |
| `MBAINTEL_HOST` | Use `127.0.0.1` locally and `0.0.0.0` in production. |
| `MBAINTEL_ENV` | `development` or `production`. |
| `MBAINTEL_ALLOWED_ORIGINS` | Comma-separated allowed origins for POST requests. |
| `MBAINTEL_USE_OLLAMA` | `1` for local Ollama; `0` for fallback analysis only. |
| `OLLAMA_URL` | Local/trusted LLM endpoint. |
| `OLLAMA_MODEL` | Model name. Default local setup uses `gemma2:9b`. |
| `OLLAMA_TIMEOUT_SECONDS` | Local model generation timeout. Use `300` for Gemma 2 9B on normal machines. |
| `MBAINTEL_ALLOW_REMOTE_LLM` | Keep `0` unless a remote LLM endpoint is private and trusted. |

## 3. Database

Local database:

```text
data\mbaintel.sqlite3
```

Main tables:

| Table | Purpose |
| --- | --- |
| `users` | Account profile, interests, MBA goal, learning preference. |
| `sessions` | Server-side sessions connected to HttpOnly cookies. |
| `articles` | Ingested business news. |
| `analyses` | Cached MBA intelligence contracts. |
| `saved_articles` | User saved-news shelf. |
| `mentor_messages` | Per-user article discussion memory with the MBA Mentor. |

SQLite is acceptable for local and staging. Move to PostgreSQL before serious public scale.

## 4. API Summary

Authentication:

- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/logout`
- `GET /api/auth/me`
- `POST /api/auth/onboarding`

News and analysis:

- `GET /api/news?category=All&q=`
- `POST /api/news/refresh`
- `GET /api/article/{id}`
- `GET /api/article/{id}?refresh=1`
- `POST /api/news/{id}/save`
- `GET /api/saved`

Mentor:

- `GET /api/article/{id}/mentor`
- `POST /api/article/{id}/mentor`

Detailed reference: [API Reference](API_REFERENCE.md)

## 5. Validation

```powershell
python scripts\validate_release.py
python smoke_test.py
python security_audit.py
python stress_test.py
```

## 6. Production Notes

- Use HTTPS.
- Set `MBAINTEL_ALLOWED_ORIGINS` to the deployed domain.
- Keep `data/` persistent and backed up.
- Use Redis for sessions/rate limits before horizontal scaling.
- Use PostgreSQL before serious multi-user deployment.
