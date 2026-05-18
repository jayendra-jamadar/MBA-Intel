from __future__ import annotations

import gzip
import json
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__
from .analysis import analyze_article, analyze_article_progressive
from .config import CATEGORIES, DB_PATH, FRONTEND_DIR, HOST, OLLAMA_MODEL, PORT, USE_OLLAMA
from .llm import ollama_available
from .mentor import mentor_reply, mentor_thread
from .news import INGEST_STATUS, refresh_news
from .security import (
    SECURITY_HEADERS,
    check_rate_limit,
    check_refresh_rate_limit,
    clear_session_cookie,
    client_ip,
    new_session_token,
    read_json_body,
    same_origin_or_allowed,
    session_cookie,
    validate_article_id,
    validate_email,
)
from .storage import (
    authenticate_user,
    count_articles,
    create_session,
    create_user,
    delete_session,
    delete_expired_sessions,
    get_article,
    init_db,
    now_ist,
    query_articles,
    saved_articles,
    saved_count,
    set_saved,
    update_user_profile,
    user_from_session,
)


def send_hardening_headers(handler: SimpleHTTPRequestHandler) -> None:
    for key, value in SECURITY_HEADERS.items():
        handler.send_header(key, value)


def json_response(handler: SimpleHTTPRequestHandler, payload: object, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    accept_encoding = handler.headers.get("Accept-Encoding", "")
    use_gzip = "gzip" in accept_encoding and len(raw) > 512
    body = gzip.compress(raw, compresslevel=5) if use_gzip else raw
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    if use_gzip:
        handler.send_header("Content-Encoding", "gzip")
    for key, value in (extra_headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body)


def html_response(handler: SimpleHTTPRequestHandler, body: bytes) -> None:
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


class MBAIntelHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".css": "text/css",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        print(f"[MBAIntel] {self.address_string()} - {fmt % args}")

    def end_headers(self) -> None:
        send_hardening_headers(self)
        super().end_headers()

    def session_token(self) -> str | None:
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            key, _, value = part.strip().partition("=")
            if key == "mbaintel_session" and value:
                return unquote(value)
        return None

    def current_user(self) -> dict | None:
        return user_from_session(self.session_token())

    def require_user(self) -> dict | None:
        user = self.current_user()
        if not user:
            json_response(self, {"error": "Authentication required"}, HTTPStatus.UNAUTHORIZED)
            return None
        return user

    def do_GET(self) -> None:
        try:
            return self.route_get()
        except Exception as exc:
            print(f"[MBAIntel ERROR] {exc}")
            return json_response(self, {"error": "Internal server error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            ip = client_ip(self)
            if not same_origin_or_allowed(self):
                return json_response(self, {"error": "Cross-site request blocked"}, HTTPStatus.FORBIDDEN)
            if not check_rate_limit(f"post:{ip}", 120, 60):
                return json_response(self, {"error": "Too many requests"}, HTTPStatus.TOO_MANY_REQUESTS)
            if path == "/api/auth/register":
                if not check_rate_limit(f"register:{ip}", 8, 600):
                    return json_response(self, {"error": "Too many registration attempts"}, HTTPStatus.TOO_MANY_REQUESTS)
                payload = read_json_body(self)
                email = str(payload.get("email") or "").strip()
                password = str(payload.get("password") or "")
                display_name = str(payload.get("displayName") or "").strip()
                interests = payload.get("interests") if isinstance(payload.get("interests"), list) else []
                mba_goal = str(payload.get("mbaGoal") or "")
                learning_preference = str(payload.get("learningPreference") or "interview")
                if not validate_email(email):
                    return json_response(self, {"error": "Valid email is required"}, HTTPStatus.BAD_REQUEST)
                try:
                    user = create_user(email, password, display_name, interests, mba_goal, learning_preference)
                except ValueError as exc:
                    return json_response(self, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                token = new_session_token()
                create_session(user["id"], token, self.headers.get("User-Agent", ""), bool(payload.get("remember", True)))
                return json_response(
                    self,
                    {"ok": True, "user": user},
                    extra_headers={"Set-Cookie": session_cookie(token, 2592000)},
                )
            if path == "/api/auth/login":
                payload = read_json_body(self)
                email = str(payload.get("email") or "").strip()
                password = str(payload.get("password") or "")
                if not check_rate_limit(f"login-ip:{ip}", 25, 600) or not check_rate_limit(f"login-email:{email.lower()}", 8, 900):
                    return json_response(self, {"error": "Too many login attempts. Try again later."}, HTTPStatus.TOO_MANY_REQUESTS)
                if not validate_email(email) or not password:
                    return json_response(self, {"error": "Email and password are required"}, HTTPStatus.BAD_REQUEST)
                user = authenticate_user(email, password)
                if not user:
                    return json_response(self, {"error": "Invalid email or password"}, HTTPStatus.UNAUTHORIZED)
                token = new_session_token()
                create_session(user["id"], token, self.headers.get("User-Agent", ""), bool(payload.get("remember", True)))
                return json_response(
                    self,
                    {"ok": True, "user": user},
                    extra_headers={"Set-Cookie": session_cookie(token, 2592000)},
                )
            if path == "/api/auth/logout":
                delete_session(self.session_token())
                return json_response(
                    self,
                    {"ok": True},
                    extra_headers={"Set-Cookie": clear_session_cookie()},
                )
            if path == "/api/auth/onboarding":
                user = self.require_user()
                if not user:
                    return
                payload = read_json_body(self)
                interests = payload.get("interests") if isinstance(payload.get("interests"), list) else []
                mba_goal = str(payload.get("mbaGoal") or "")
                learning_preference = str(payload.get("learningPreference") or "interview")
                return json_response(self, {"ok": True, "user": update_user_profile(user["id"], interests, mba_goal, learning_preference)})
            if path == "/api/news/refresh":
                if not self.require_user():
                    return
                if not check_refresh_rate_limit(ip):
                    return json_response(self, {"error": "Rate limit exceeded. Try again in 60 seconds."}, HTTPStatus.TOO_MANY_REQUESTS)
                refresh_news(force=True)
                return json_response(self, {"ok": True, "ingest": INGEST_STATUS})
            if path.startswith("/api/article/") and path.endswith("/mentor"):
                user = self.require_user()
                if not user:
                    return
                if not check_rate_limit(f"mentor:{user['id']}", 20, 600):
                    return json_response(self, {"error": "Mentor discussion rate limit exceeded"}, HTTPStatus.TOO_MANY_REQUESTS)
                article_id = unquote(path.split("/")[-2])
                if not validate_article_id(article_id):
                    return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
                item = get_article(article_id, user["id"])
                if not item:
                    return json_response(self, {"error": "Article not found"}, HTTPStatus.NOT_FOUND)
                payload = read_json_body(self)
                analysis = analyze_article_progressive(item, force=False)
                return json_response(self, mentor_reply(item, analysis, user, payload.get("question")))
            if path.startswith("/api/news/") and path.endswith("/save"):
                user = self.require_user()
                if not user:
                    return
                article_id = unquote(path.split("/")[-2])
                if not validate_article_id(article_id):
                    return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
                if not get_article(article_id, user["id"]):
                    return json_response(self, {"error": "Article not found"}, HTTPStatus.NOT_FOUND)
                payload = read_json_body(self)
                if "saved" not in payload or not isinstance(payload.get("saved"), bool):
                    return json_response(self, {"error": "saved must be a boolean"}, HTTPStatus.BAD_REQUEST)
                saved = set_saved(article_id, payload["saved"], user["id"])
                return json_response(self, {"id": article_id, "saved": saved})
            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return json_response(self, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            print(f"[MBAIntel ERROR] {exc}")
            return json_response(self, {"error": "Internal server error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def route_get(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        ip = client_ip(self)
        if path.startswith("/api/") and not check_rate_limit(f"api:{ip}", 300, 60):
            return json_response(self, {"error": "Too many API requests"}, HTTPStatus.TOO_MANY_REQUESTS)
        if path == "/api/health":
            return json_response(
                self,
                {
                    "ok": True,
                    "version": __version__,
                    "database": str(DB_PATH),
                    "articles": count_articles(),
                    "ollamaEnabled": USE_OLLAMA,
                    "ollamaAvailable": ollama_available(),
                    "ollamaModel": OLLAMA_MODEL,
                    "ingest": INGEST_STATUS,
                },
            )
        if path == "/api/config":
            return json_response(self, {"categories": ["All", *CATEGORIES.keys()], "defaultPort": PORT})
        if path == "/api/auth/me":
            user = self.current_user()
            return json_response(
                self,
                {
                    "authenticated": bool(user),
                    "user": user,
                    "stats": {"savedCount": saved_count(user["id"])} if user else {"savedCount": 0},
                },
            )
        if path == "/api/news":
            return self.handle_news(parsed.query)
        if path == "/api/saved":
            user = self.require_user()
            if not user:
                return
            items = saved_articles(user["id"])
            return json_response(self, {"user": user, "items": items, "stats": {"savedCount": len(items)}})
        if path.startswith("/api/article/") and path.endswith("/mentor"):
            user = self.require_user()
            if not user:
                return
            article_id = unquote(path.split("/")[-2])
            if not validate_article_id(article_id):
                return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
            if not get_article(article_id, user["id"]):
                return json_response(self, {"error": "Article not found"}, HTTPStatus.NOT_FOUND)
            return json_response(self, mentor_thread(user["id"], article_id))
        if path.startswith("/api/article/"):
            article_id = unquote(path.split("/")[-1])
            if not validate_article_id(article_id):
                return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
            return self.handle_article(article_id, parsed.query)
        if path.startswith("/api/"):
            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
        if path == "/":
            if not self.current_user():
                login = FRONTEND_DIR / "login.html"
                return html_response(self, login.read_bytes())
            index = FRONTEND_DIR / "index.html"
            return html_response(self, index.read_bytes())
        if path == "/article":
            if not self.current_user():
                login = FRONTEND_DIR / "login.html"
                return html_response(self, login.read_bytes())
            article = FRONTEND_DIR / "article.html"
            return html_response(self, article.read_bytes())
        if path == "/login":
            login = FRONTEND_DIR / "login.html"
            return html_response(self, login.read_bytes())
        return super().do_GET()

    def handle_news(self, query_string: str) -> None:
        params = parse_qs(query_string)
        category = params.get("category", ["All"])[0]
        search = params.get("q", [""])[0].strip()
        user = self.require_user()
        if not user:
            return
        if category not in {"All", *CATEGORIES.keys()}:
            category = "All"
        items = query_articles(category=category, search=search, user_id=user["id"])
        return json_response(
            self,
            {
                "date": now_ist().strftime("%Y-%m-%d"),
                "count": len(items),
                "items": items,
                "sourceNote": "MBAIntel intelligence feed: live RSS ingestion, SQLite memory, and MBA relevance scoring.",
                "ingest": INGEST_STATUS,
                "user": user,
                "stats": {"savedCount": saved_count(user["id"])},
            },
        )

    def handle_article(self, article_id: str, query_string: str) -> None:
        params = parse_qs(query_string)
        force = params.get("refresh", ["0"])[0] == "1"
        wait_for_deep = params.get("wait", ["0"])[0] == "1"
        user = self.require_user()
        if not user:
            return
        if force and not check_rate_limit(f"ai-refresh:{user['id']}", 6, 600):
            return json_response(self, {"error": "Analysis refresh rate limit exceeded"}, HTTPStatus.TOO_MANY_REQUESTS)
        item = get_article(article_id, user["id"])
        if not item:
            refresh_news(force=True)
            item = get_article(article_id, user["id"])
        if not item:
            return json_response(self, {"error": "Article not found"}, HTTPStatus.NOT_FOUND)
        if wait_for_deep:
            return json_response(self, analyze_article(item, force=force))
        return json_response(self, analyze_article_progressive(item, force=force))


def main() -> None:
    init_db()
    delete_expired_sessions()
    server = ThreadingHTTPServer((HOST, PORT), MBAIntelHandler)
    print(f"MBAIntel AI running at http://{HOST}:{PORT}")
    print(f"SQLite database: {DB_PATH}")
    print(f"Ollama enabled: {USE_OLLAMA}; model: {OLLAMA_MODEL}; available: {ollama_available()}")
    server.serve_forever()
