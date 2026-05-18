from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from typing import Any

from .config import DATA_DIR, DB_PATH, IST, SESSION_DAYS, SHORT_SESSION_DAYS
from .security import hash_password, hash_session_token, normalize_email, verify_password


_thread_local = threading.local()


def now_ist() -> datetime:
    return datetime.now(IST)


def db() -> sqlite3.Connection:
    conn = getattr(_thread_local, "conn", None)
    if conn is not None:
        return conn
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    _thread_local.conn = conn
    return conn


def init_db() -> None:
    conn = db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS articles (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            source TEXT NOT NULL,
            url TEXT NOT NULL,
            category TEXT NOT NULL,
            published_at TEXT,
            published_label TEXT NOT NULL,
            summary TEXT NOT NULL,
            score INTEGER NOT NULL,
            route TEXT NOT NULL,
            prep_reason TEXT NOT NULL,
            source_quality TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS analyses (
            article_id TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(article_id) REFERENCES articles(id)
        );

        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE,
            display_name TEXT NOT NULL,
            password_hash TEXT,
            interests TEXT NOT NULL DEFAULT '[]',
            mba_goal TEXT NOT NULL DEFAULT '',
            learning_preference TEXT NOT NULL DEFAULT 'interview',
            onboarding_completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            user_agent TEXT NOT NULL DEFAULT '',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS saved_articles (
            user_id TEXT NOT NULL DEFAULT 'guest',
            article_id TEXT NOT NULL,
            saved_at TEXT NOT NULL,
            PRIMARY KEY(user_id, article_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(article_id) REFERENCES articles(id)
        );

        CREATE TABLE IF NOT EXISTS mentor_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            article_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'mentor')),
            content TEXT NOT NULL,
            metadata TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(article_id) REFERENCES articles(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_articles_category ON articles(category);
        CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at);
        CREATE INDEX IF NOT EXISTS idx_saved_articles_saved_at ON saved_articles(user_id, saved_at);
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, expires_at);
        CREATE INDEX IF NOT EXISTS idx_mentor_messages_thread ON mentor_messages(user_id, article_id, created_at);
        """
    )
    migrate_users()
    ensure_user("guest", "Guest")
    migrate_saved_articles()
    conn.commit()


def migrate_users() -> None:
    conn = db()
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    additions = {
        "email": "ALTER TABLE users ADD COLUMN email TEXT",
        "password_hash": "ALTER TABLE users ADD COLUMN password_hash TEXT",
        "interests": "ALTER TABLE users ADD COLUMN interests TEXT NOT NULL DEFAULT '[]'",
        "mba_goal": "ALTER TABLE users ADD COLUMN mba_goal TEXT NOT NULL DEFAULT ''",
        "learning_preference": "ALTER TABLE users ADD COLUMN learning_preference TEXT NOT NULL DEFAULT 'interview'",
        "onboarding_completed": "ALTER TABLE users ADD COLUMN onboarding_completed INTEGER NOT NULL DEFAULT 0",
    }
    for column, sql in additions.items():
        if column not in columns:
            conn.execute(sql)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email)")


def migrate_saved_articles() -> None:
    conn = db()
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(saved_articles)").fetchall()}
    if "user_id" in columns:
        return
    conn.executescript(
        """
        ALTER TABLE saved_articles RENAME TO saved_articles_legacy;
        CREATE TABLE saved_articles (
            user_id TEXT NOT NULL DEFAULT 'guest',
            article_id TEXT NOT NULL,
            saved_at TEXT NOT NULL,
            PRIMARY KEY(user_id, article_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(article_id) REFERENCES articles(id)
        );
        INSERT OR IGNORE INTO saved_articles(user_id, article_id, saved_at)
        SELECT 'guest', article_id, saved_at FROM saved_articles_legacy;
        DROP TABLE saved_articles_legacy;
        CREATE INDEX IF NOT EXISTS idx_saved_articles_saved_at ON saved_articles(user_id, saved_at);
        """
    )


def user_id_from_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:40] or "guest"


def user_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    interests_raw = row["interests"] if row["interests"] else "[]"
    try:
        interests = json.loads(interests_raw)
    except json.JSONDecodeError:
        interests = []
    return {
        "id": row["id"],
        "email": row["email"] or "",
        "displayName": row["display_name"],
        "interests": interests if isinstance(interests, list) else [],
        "mbaGoal": row["mba_goal"] or "",
        "learningPreference": row["learning_preference"] or "interview",
        "onboardingCompleted": bool(row["onboarding_completed"]),
    }


def ensure_user(user_id: str, display_name: str | None = None) -> dict[str, Any]:
    current = now_ist().isoformat()
    clean_id = user_id_from_name(user_id)
    clean_name = (display_name or clean_id.replace("-", " ").title() or "Guest").strip()[:80]
    db().execute(
        """
        INSERT INTO users(id, email, display_name, created_at, last_seen_at)
        VALUES (?, NULL, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            display_name=excluded.display_name,
            last_seen_at=excluded.last_seen_at
        """,
        (clean_id, clean_name, current, current),
    )
    db().commit()
    return get_user(clean_id) or {"id": clean_id, "displayName": clean_name}


def get_user(user_id: str) -> dict[str, Any] | None:
    row = db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return user_public(row) if row else None


def create_user(email: str, password: str, display_name: str, interests: list[str] | None = None, mba_goal: str = "", learning_preference: str = "interview") -> dict[str, Any]:
    clean_email = normalize_email(email)
    clean_name = (display_name or clean_email.split("@")[0]).strip()[:80]
    base_id = user_id_from_name(clean_email.split("@")[0])
    user_id = base_id
    suffix = 1
    while db().execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
        user_id = f"{base_id}-{suffix}"
        suffix += 1
    existing = db().execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
    if existing:
        raise ValueError("An account with this email already exists")
    current = now_ist().isoformat()
    db().execute(
        """
        INSERT INTO users(
            id, email, display_name, password_hash, interests, mba_goal,
            learning_preference, onboarding_completed, created_at, last_seen_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            clean_email,
            clean_name,
            hash_password(password),
            json.dumps(interests or []),
            mba_goal.strip()[:120],
            learning_preference.strip()[:40] or "interview",
            1 if interests else 0,
            current,
            current,
        ),
    )
    db().commit()
    return get_user(user_id) or ensure_user(user_id, clean_name)


def authenticate_user(email: str, password: str) -> dict[str, Any] | None:
    clean_email = normalize_email(email)
    row = db().execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
    if not row or not row["password_hash"]:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    db().execute("UPDATE users SET last_seen_at = ? WHERE id = ?", (now_ist().isoformat(), row["id"]))
    db().commit()
    return user_public(row)


def create_session(user_id: str, token: str, user_agent: str, remember: bool = True) -> None:
    current = now_ist()
    expires = current + timedelta(days=SESSION_DAYS if remember else SHORT_SESSION_DAYS)
    db().execute("DELETE FROM sessions WHERE user_id = ? AND expires_at < ?", (user_id, current.isoformat()))
    db().execute(
        """
        INSERT INTO sessions(token_hash, user_id, created_at, last_seen_at, expires_at, user_agent)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (hash_session_token(token), user_id, current.isoformat(), current.isoformat(), expires.isoformat(), user_agent[:240]),
    )
    db().commit()


def delete_expired_sessions() -> int:
    current = now_ist().isoformat()
    cursor = db().execute("DELETE FROM sessions WHERE expires_at < ?", (current,))
    db().commit()
    return int(cursor.rowcount or 0)


def user_from_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    row = db().execute(
        """
        SELECT users.*, sessions.expires_at
        FROM sessions
        JOIN users ON users.id = sessions.user_id
        WHERE sessions.token_hash = ?
        """,
        (hash_session_token(token),),
    ).fetchone()
    if not row:
        return None
    if datetime.fromisoformat(row["expires_at"]) < now_ist():
        delete_session(token)
        return None
    db().execute("UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?", (now_ist().isoformat(), hash_session_token(token)))
    db().commit()
    return user_public(row)


def delete_session(token: str | None) -> None:
    if not token:
        return
    db().execute("DELETE FROM sessions WHERE token_hash = ?", (hash_session_token(token),))
    db().commit()


def update_user_profile(user_id: str, interests: list[str], mba_goal: str, learning_preference: str) -> dict[str, Any]:
    db().execute(
        """
        UPDATE users
        SET interests = ?, mba_goal = ?, learning_preference = ?, onboarding_completed = 1, last_seen_at = ?
        WHERE id = ?
        """,
        (
            json.dumps([str(item)[:40] for item in interests[:12]]),
            mba_goal.strip()[:120],
            learning_preference.strip()[:40] or "interview",
            now_ist().isoformat(),
            user_id,
        ),
    )
    db().commit()
    return get_user(user_id) or ensure_user(user_id)


def upsert_articles(items: list[dict[str, Any]]) -> None:
    current = now_ist().isoformat()
    conn = db()
    for item in items:
        conn.execute(
            """
            INSERT INTO articles (
                id, title, source, url, category, published_at, published_label,
                summary, score, route, prep_reason, source_quality, first_seen_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                source=excluded.source,
                category=excluded.category,
                published_at=excluded.published_at,
                published_label=excluded.published_label,
                summary=excluded.summary,
                score=excluded.score,
                route=excluded.route,
                prep_reason=excluded.prep_reason,
                source_quality=excluded.source_quality,
                updated_at=excluded.updated_at
            """,
            (
                item["id"],
                item["title"],
                item["source"],
                item["url"],
                item["category"],
                item["publishedAt"],
                item["publishedLabel"],
                item["summary"],
                item["score"],
                item["route"],
                item["prepReason"],
                item["sourceQuality"],
                current,
                current,
            ),
        )
    conn.commit()


def row_to_article(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "source": row["source"],
        "url": row["url"],
        "category": row["category"],
        "publishedAt": row["published_at"],
        "publishedLabel": row["published_label"],
        "summary": row["summary"],
        "score": row["score"],
        "route": row["route"],
        "prepReason": row["prep_reason"],
        "sourceQuality": row["source_quality"],
        "saved": bool(row["saved"]),
    }


def query_articles(category: str = "All", search: str = "", current_only: bool = True, user_id: str = "guest") -> list[dict[str, Any]]:
    params: list[Any] = []
    where = ["1=1"]
    if category != "All":
        where.append("articles.category = ?")
        params.append(category)
    if search:
        where.append("(title LIKE ? OR source LIKE ? OR summary LIKE ? OR category LIKE ?)")
        token = f"%{search}%"
        params.extend([token, token, token, token])
    if current_only:
        where.append("(published_at IS NULL OR published_at >= ?)")
        params.append((now_ist() - timedelta(hours=24)).isoformat())

    conn = db()
    rows = conn.execute(
        f"""
        SELECT articles.*, saved_articles.article_id IS NOT NULL AS saved
        FROM articles
        LEFT JOIN saved_articles ON saved_articles.article_id = articles.id AND saved_articles.user_id = ?
        WHERE {' AND '.join(where)}
        ORDER BY score DESC, COALESCE(published_at, updated_at) DESC
        LIMIT 500
        """,
        [user_id, *params],
    ).fetchall()
    return [row_to_article(row) for row in rows]


def get_article(article_id: str, user_id: str = "guest") -> dict[str, Any] | None:
    row = db().execute(
        """
        SELECT articles.*, saved_articles.article_id IS NOT NULL AS saved
        FROM articles
        LEFT JOIN saved_articles ON saved_articles.article_id = articles.id AND saved_articles.user_id = ?
        WHERE articles.id = ?
        """,
        (user_id, article_id),
    ).fetchone()
    return row_to_article(row) if row else None


def count_articles() -> int:
    return int(db().execute("SELECT COUNT(*) FROM articles").fetchone()[0])


def cached_analysis(article_id: str) -> dict[str, Any] | None:
    row = db().execute("SELECT payload FROM analyses WHERE article_id = ?", (article_id,)).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"])
    except json.JSONDecodeError:
        db().execute("DELETE FROM analyses WHERE article_id = ?", (article_id,))
        db().commit()
        return None
    return payload if isinstance(payload, dict) else None


def save_analysis(article_id: str, payload: dict[str, Any], provider: str, model: str) -> None:
    db().execute(
        """
        INSERT INTO analyses(article_id, payload, provider, model, created_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(article_id) DO UPDATE SET
            payload=excluded.payload,
            provider=excluded.provider,
            model=excluded.model,
            created_at=excluded.created_at
        """,
        (article_id, json.dumps(payload, ensure_ascii=False), provider, model, now_ist().isoformat()),
    )
    db().commit()


def set_saved(article_id: str, saved: bool, user_id: str = "guest") -> bool:
    ensure_user(user_id)
    if saved:
        db().execute(
            "INSERT OR IGNORE INTO saved_articles(user_id, article_id, saved_at) VALUES (?, ?, ?)",
            (user_id, article_id, now_ist().isoformat()),
        )
    else:
        db().execute("DELETE FROM saved_articles WHERE user_id = ? AND article_id = ?", (user_id, article_id))
    db().commit()
    return saved


def saved_articles(user_id: str = "guest") -> list[dict[str, Any]]:
    ensure_user(user_id)
    rows = db().execute(
        """
        SELECT articles.*, 1 AS saved
        FROM saved_articles
        JOIN articles ON articles.id = saved_articles.article_id
        WHERE saved_articles.user_id = ?
        ORDER BY saved_articles.saved_at DESC
        """,
        (user_id,),
    ).fetchall()
    return [row_to_article(row) for row in rows]


def saved_count(user_id: str = "guest") -> int:
    ensure_user(user_id)
    row = db().execute("SELECT COUNT(*) FROM saved_articles WHERE user_id = ?", (user_id,)).fetchone()
    return int(row[0]) if row else 0


def mentor_history(user_id: str, article_id: str, limit: int = 12) -> list[dict[str, Any]]:
    rows = db().execute(
        """
        SELECT role, content, metadata, created_at
        FROM mentor_messages
        WHERE user_id = ? AND article_id = ?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (user_id, article_id, max(1, min(limit, 30))),
    ).fetchall()
    history: list[dict[str, Any]] = []
    for row in reversed(rows):
        try:
            metadata = json.loads(row["metadata"] or "{}")
        except json.JSONDecodeError:
            metadata = {}
        history.append(
            {
                "role": row["role"],
                "content": row["content"],
                "metadata": metadata if isinstance(metadata, dict) else {},
                "createdAt": row["created_at"],
            }
        )
    return history


def add_mentor_message(user_id: str, article_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    if role not in {"user", "mentor"}:
        raise ValueError("Invalid mentor message role")
    current = now_ist().isoformat()
    clean_content = str(content or "").strip()[:5000]
    db().execute(
        """
        INSERT INTO mentor_messages(user_id, article_id, role, content, metadata, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, article_id, role, clean_content, json.dumps(metadata or {}, ensure_ascii=False), current),
    )
    db().commit()
    return {"role": role, "content": clean_content, "metadata": metadata or {}, "createdAt": current}
