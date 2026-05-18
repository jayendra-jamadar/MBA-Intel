# MBAIntel AI API Reference

All application APIs are same-origin and cookie-authenticated unless noted.

## Health

### `GET /api/health`

Returns server, database, ingestion, and LLM status.

### `GET /api/config`

Returns categories and default port.

## Authentication

### `POST /api/auth/register`

Body:

```json
{
  "displayName": "Aarav Mehta",
  "email": "aarav@example.com",
  "password": "secure-password-123",
  "interests": ["finance", "strategy"],
  "mbaGoal": "IIM interviews",
  "learningPreference": "interview"
}
```

Creates a user and sets `mbaintel_session` as an HttpOnly cookie.

### `POST /api/auth/login`

Body:

```json
{
  "email": "aarav@example.com",
  "password": "secure-password-123",
  "remember": true
}
```

### `POST /api/auth/logout`

Clears the server-side session and cookie.

### `GET /api/auth/me`

Returns the current user profile and saved count.

## News

### `GET /api/news?category=All&q=`

Returns the authenticated news feed.

### `POST /api/news/refresh`

Refreshes RSS ingestion. Rate limited.

### `GET /api/article/{id}`

Returns the complete article intelligence contract.

Key fields:

- `contextSnapshot`
- `coreBusinessTension`
- `whyThisMatters`
- `strategicInterpretation`
- `strategicAnalysis`
- `mbaInsights`
- `mbaThinkingLayer`
- `frameworkMapping`
- `stakeholderPerspectiveAnalysis`
- `interviewGdpiLayer`
- `gdDebate`
- `futureOutlook`
- `sixtySecondAnswer`

### `GET /api/article/{id}?refresh=1`

Regenerates analysis. Rate limited.

### `POST /api/news/{id}/save`

Body:

```json
{ "saved": true }
```

The `saved` field must be a boolean.

### `GET /api/saved`

Returns saved articles for the current user.

## Intelligent MBA Mentor

### `GET /api/article/{id}/mentor`

Returns mentor conversation history and suggested prompts for the current user and article.

### `POST /api/article/{id}/mentor`

Body:

```json
{
  "question": "What is the central strategic tension here?"
}
```

Returns:

```json
{
  "mentor": {
    "answer": "...",
    "interviewerLens": "...",
    "followUpQuestion": "...",
    "suggestedAngles": ["..."]
  },
  "history": []
}
```

The mentor endpoint uses article context, generated analysis, user profile, and prior discussion history.
