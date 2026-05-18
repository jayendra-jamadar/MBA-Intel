# MBAIntel AI Production Deployment Guide

MBAIntel AI is now structured as a single full-stack Python service that serves the frontend and authenticated API from the same origin. That keeps cookies, CSRF controls, and article APIs simple and secure.

## Recommended Production Targets

| Platform | Status | Best Use |
| --- | --- | --- |
| Docker / VPS | Recommended | Full production control with persistent storage. |
| Render | Recommended | Simple web service deployment with a persistent disk. |
| Railway | Recommended | Fast startup deployment with environment variables and volume storage. |
| Vercel | Frontend preview only | Use for static UI preview, or pair with a hosted API on Render/Railway. |

For a real public deployment, prefer Docker, Render, Railway, or a VPS because the backend uses a long-running Python server and local SQLite storage. Vercel is included for static frontend preview, but it is not the recommended full-stack production target for this architecture.

## Environment Variables

```text
MBAINTEL_ENV=production
MBAINTEL_HOST=0.0.0.0
PORT=8100
MBAINTEL_ALLOWED_ORIGINS=https://your-domain.com
MBAINTEL_USE_OLLAMA=0
MBAINTEL_ALLOW_REMOTE_LLM=0
MBAINTEL_SESSION_DAYS=30
MBAINTEL_SHORT_SESSION_DAYS=1
```

If you run a trusted private LLM gateway:

```text
MBAINTEL_USE_OLLAMA=1
OLLAMA_URL=http://your-private-llm-host:11434
MBAINTEL_ALLOW_REMOTE_LLM=1
```

Only enable remote LLM calls when the endpoint is private and trusted. Article text and user questions may be sent to the model.

## Docker

```powershell
docker build -t mbaintel-ai .
docker run --rm -p 8100:8100 --env-file .env.example mbaintel-ai
```

Or:

```powershell
docker compose up --build
```

Open:

```text
http://127.0.0.1:8100
```

## Render

1. Push this repository to GitHub.
2. Create a new Render Blueprint from `render.yaml`.
3. Set `MBAINTEL_ALLOWED_ORIGINS` to your Render URL and any custom domain.
4. Keep the persistent disk enabled so SQLite survives restarts.
5. Open `/api/health` after deploy.

## Railway

1. Create a Railway project from the GitHub repo.
2. Railway reads `railway.json`.
3. Set:

```text
MBAINTEL_ENV=production
MBAINTEL_HOST=0.0.0.0
MBAINTEL_ALLOWED_ORIGINS=https://your-railway-domain
MBAINTEL_USE_OLLAMA=0
```

4. Add a persistent volume mounted at `/app/data` if using Docker.

## VPS

```bash
git clone <repo-url>
cd MBA-Intel
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
MBAINTEL_ENV=production MBAINTEL_HOST=0.0.0.0 PORT=8100 python backend/run.py
```

Put the app behind Nginx or Caddy with HTTPS. Forward the public domain to `127.0.0.1:8100`.

## Production Checklist

- Use HTTPS.
- Set `MBAINTEL_ALLOWED_ORIGINS` exactly to the public domain.
- Keep `.env` out of git.
- Use a persistent disk for `data/`.
- Back up `data/mbaintel.sqlite3`.
- Put a CDN/WAF in front if public traffic grows.
- Move sessions and rate limits to Redis before scaling to multiple app instances.
- Move SQLite to PostgreSQL before serious multi-user production.
- Monitor `/api/health`.
