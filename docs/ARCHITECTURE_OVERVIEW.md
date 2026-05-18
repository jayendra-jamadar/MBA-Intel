# MBAIntel AI Architecture Overview

MBAIntel AI is a full-stack business intelligence platform built around one principle: news should become managerial thinking, not generic summaries.

## System Map

```mermaid
flowchart LR
  User["User Browser"] --> Frontend["Premium Static Frontend"]
  Frontend --> API["Python API Server"]
  API --> Auth["Session Auth + Rate Limits"]
  API --> DB["SQLite Dev DB"]
  API --> News["News Ingestion"]
  API --> AI["AI Orchestration"]
  AI --> Prompt["Elite Prompt Layer"]
  AI --> LLM["Local/Trusted LLM"]
  AI --> Fallback["Sector-Aware Fallback"]
  API --> Mentor["Intelligent MBA Mentor"]
  Mentor --> Memory["Article Discussion Memory"]
```

## Backend Modules

| Module | Responsibility |
| --- | --- |
| `server.py` | HTTP routing, auth checks, API responses, page serving. |
| `storage.py` | SQLite schema, users, sessions, articles, saved news, mentor messages. |
| `security.py` | Password hashing, session cookies, CSRF origin checks, rate limiting, prompt sanitization. |
| `news.py` | RSS ingestion, deduplication, caching, scoring input. |
| `analysis.py` | Article intelligence generation, fallback reasoning, contract normalization. |
| `mentor.py` | Contextual article discussion and MBA mentor memory. |
| `llm.py` | Ollama/local LLM routing and JSON extraction. |
| `scoring.py` | MBA relevance score, routing, source quality, prep reason. |

## Database Tables

| Table | Purpose |
| --- | --- |
| `users` | Account, interests, MBA goal, personalization settings. |
| `sessions` | Server-side session records tied to HttpOnly cookies. |
| `articles` | Ingested business news. |
| `analyses` | Cached article intelligence contracts. |
| `saved_articles` | Per-user saved prep shelf. |
| `mentor_messages` | Per-user, per-article mentor discussion memory. |

## AI Pipeline

```mermaid
flowchart TD
  Feed["RSS Feed Item"] --> Score["MBA Relevance Scoring"]
  Score --> Store["Article Store"]
  Store --> Context["Bounded Source Context"]
  Context --> Sanitize["Prompt-Injection Sanitization"]
  Sanitize --> Prompt["Elite MBA System Prompt"]
  Prompt --> LLM["LLM JSON Generation"]
  LLM --> Normalize["Contract Normalization"]
  Normalize --> Cache["Analysis Cache"]
  Cache --> UI["Article Intelligence Page"]
```

If the LLM fails, `analysis.py` generates a sector-aware fallback so the frontend still receives a complete contract.

## Security Posture

- Login-first experience.
- PBKDF2 password hashing.
- Server-side sessions.
- HttpOnly SameSite cookies.
- Same-origin POST protection.
- Rate limits for login, registration, refresh, AI regeneration, mentor discussion, and general API traffic.
- Prompt injection redaction.
- Bounded remote HTML fetches.
- Remote LLM calls blocked unless explicitly enabled.
- Security headers and CSP.

## Production Evolution

SQLite and in-memory rate limits are acceptable for local/staging. For real scale:

- Move SQLite to PostgreSQL.
- Move sessions/rate limits to Redis.
- Move AI generation to background workers.
- Add observability and queue metrics.
- Add backup automation.
- Use CDN/WAF in front of the app.
