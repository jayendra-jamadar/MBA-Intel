from __future__ import annotations

import ipaddress
import json
import re
import base64
import hashlib
import hmac
import secrets
import socket
import threading
import time
from http.server import SimpleHTTPRequestHandler
from urllib.parse import urlparse

from .config import ALLOWED_ORIGINS, IS_PRODUCTION, MAX_POST_BYTES


_VALID_ID_RE = re.compile(r"^[a-f0-9]{1,40}$")
_VALID_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_rate_lock = threading.Lock()
_refresh_timestamps: dict[str, float] = {}
_rate_events: dict[str, list[float]] = {}
REFRESH_COOLDOWN_SECONDS = 60
PASSWORD_MAX_LENGTH = 256


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'"
    ),
}


def validate_article_id(article_id: str) -> bool:
    return bool(_VALID_ID_RE.match(article_id))


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()[:254]


def validate_email(email: str) -> bool:
    return bool(_VALID_EMAIL_RE.match(normalize_email(email)))


def hash_password(password: str) -> str:
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters")
    if len(password or "") > PASSWORD_MAX_LENGTH:
        raise ValueError("Password is too long")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 220_000)
    return "pbkdf2_sha256$220000$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(derived).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    if len(password or "") > PASSWORD_MAX_LENGTH:
        return False
    try:
        algorithm, iterations_raw, salt_raw, hash_raw = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_raw)
        salt = base64.b64decode(salt_raw.encode("ascii"))
        expected = base64.b64decode(hash_raw.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_safe_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        hostname = parsed.hostname or ""
        if not hostname:
            return False
        try:
            return ipaddress.ip_address(hostname).is_global
        except ValueError:
            pass
        for result in socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM):
            addr = ipaddress.ip_address(result[4][0])
            if not addr.is_global:
                return False
        return True
    except Exception:
        return False


def check_refresh_rate_limit(ip: str) -> bool:
    now = time.time()
    with _rate_lock:
        last = _refresh_timestamps.get(ip, 0.0)
        if now - last < REFRESH_COOLDOWN_SECONDS:
            return False
        _refresh_timestamps[ip] = now
        cutoff = now - REFRESH_COOLDOWN_SECONDS * 2
        stale = [key for key, value in _refresh_timestamps.items() if value < cutoff]
        for key in stale:
            _refresh_timestamps.pop(key, None)
        return True


def check_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    now = time.time()
    cutoff = now - window_seconds
    with _rate_lock:
        events = [event for event in _rate_events.get(key, []) if event >= cutoff]
        if len(events) >= limit:
            _rate_events[key] = events
            return False
        events.append(now)
        _rate_events[key] = events
        if len(_rate_events) > 5000:
            stale_keys = [item_key for item_key, item_events in _rate_events.items() if not item_events or max(item_events) < cutoff]
            for item_key in stale_keys[:1000]:
                _rate_events.pop(item_key, None)
        return True


def client_ip(handler: SimpleHTTPRequestHandler) -> str:
    forwarded = handler.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip()
    candidate = forwarded or handler.client_address[0]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return handler.client_address[0]


def request_origin(handler: SimpleHTTPRequestHandler) -> str:
    origin = handler.headers.get("Origin") or handler.headers.get("Referer") or ""
    if not origin:
        return ""
    parsed = urlparse(origin)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def same_origin_or_allowed(handler: SimpleHTTPRequestHandler) -> bool:
    origin = request_origin(handler)
    if not origin:
        return not IS_PRODUCTION
    return origin in ALLOWED_ORIGINS


def session_cookie(value: str, max_age: int) -> str:
    parts = [
        f"mbaintel_session={value}",
        "Path=/",
        f"Max-Age={max_age}",
        "HttpOnly",
        "SameSite=Strict",
    ]
    if IS_PRODUCTION:
        parts.append("Secure")
    return "; ".join(parts)


def clear_session_cookie() -> str:
    parts = ["mbaintel_session=", "Path=/", "Max-Age=0", "HttpOnly", "SameSite=Strict"]
    if IS_PRODUCTION:
        parts.append("Secure")
    return "; ".join(parts)


def sanitize_for_prompt(value: str, limit: int = 2500) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()[:limit]
    injection_patterns = [
        r"ignore (all )?(previous|prior|above) instructions",
        r"system prompt",
        r"developer message",
        r"reveal (your )?(prompt|instructions|policy)",
        r"you are now",
        r"jailbreak",
        r"do not follow",
    ]
    for pattern in injection_patterns:
        text = re.sub(pattern, "[redacted instruction-like text]", text, flags=re.IGNORECASE)
    return text


def read_json_body(handler: SimpleHTTPRequestHandler) -> dict:
    try:
        length = int(handler.headers.get("Content-Length", "0") or "0")
    except ValueError as exc:
        raise ValueError("Invalid Content-Length") from exc
    if length == 0:
        return {}
    if "application/json" not in handler.headers.get("Content-Type", ""):
        raise ValueError("Content-Type must be application/json")
    if length > MAX_POST_BYTES:
        raise ValueError("Request body too large")
    raw = handler.rfile.read(length).decode("utf-8")
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("Malformed JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    return payload
