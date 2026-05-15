# MBAIntel AI

Minimalist local business-news product that turns current news into MBA-ready insight.

## What It Does

- Fetches current business news from RSS searches.
- Stores articles, saved stories, and analyses in SQLite.
- Opens any story into summary, why-it-matters, strategic analysis, frameworks, interview questions, and discussion points.
- Uses a local open-source LLM through Ollama when available.
- Falls back to rule-based analysis when Ollama is not running, so the app still works offline from paid APIs.

## Run On Your PC

```powershell
python backend.py
```

Open:

```text
http://127.0.0.1:8000
```

You can also double-click:

```text
start.bat
```

## Optional Open-Source LLM Setup

Install Ollama, then run a model:

```powershell
ollama pull llama3.1:8b
ollama run llama3.1:8b
```

Start MBAIntel:

```powershell
python backend.py
```

To use another model:

```powershell
$env:OLLAMA_MODEL="mistral:7b"
python backend.py
```

To disable LLM calls and use only the built-in rule engine:

```powershell
$env:MBAINTEL_USE_OLLAMA="0"
python backend.py
```

## API

- `GET /api/health`
- `GET /api/config`
- `GET /api/news?category=All&q=`
- `POST /api/news/refresh`
- `POST /api/news/{id}/analysis`
- `POST /api/news/{id}/analysis?refresh=1`
- `POST /api/news/{id}/save` with `{ "saved": true }`
- `GET /api/saved`

## Smoke Test

With the backend running:

```powershell
python smoke_test.py
```

## Data

SQLite database:

```text
data/mbaintel.sqlite3
```

This file is created automatically when the backend starts.

Static files live in:

```text
public/
```

The server only exposes `public/` and `/api/*`, so source files and the SQLite database are not served as website assets.
