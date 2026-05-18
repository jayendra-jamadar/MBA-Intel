from __future__ import annotations

import os
from datetime import timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "mbaintel.sqlite3"
PROMPTS_DIR = PROJECT_ROOT / "prompts"
IST = timezone(timedelta(hours=5, minutes=30))


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file(PROJECT_ROOT / ".env")


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


PORT = env_int("MBAINTEL_PORT", env_int("PORT", 8100, 1024, 65535), 1024, 65535)
HOST = os.getenv("MBAINTEL_HOST", "0.0.0.0" if os.getenv("MBAINTEL_ENV", "development").lower() == "production" else "127.0.0.1")
CACHE_SECONDS = env_int("MBAINTEL_CACHE_SECONDS", 900, 60, 3600)
MAX_ITEMS_PER_FEED = env_int("MBAINTEL_MAX_ITEMS_PER_FEED", 40, 10, 80)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma2:9b")
OLLAMA_TIMEOUT_SECONDS = env_int("OLLAMA_TIMEOUT_SECONDS", 300, 30, 600)
USE_OLLAMA = os.getenv("MBAINTEL_USE_OLLAMA", "1") != "0"
ALLOW_REMOTE_LLM = os.getenv("MBAINTEL_ALLOW_REMOTE_LLM", "0") == "1"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_MENTOR_MODEL = os.getenv("OPENAI_MENTOR_MODEL", "gpt-5.5")
OPENAI_TIMEOUT_SECONDS = env_int("OPENAI_TIMEOUT_SECONDS", 45, 10, 180)
OPENAI_REASONING_EFFORT = os.getenv("OPENAI_REASONING_EFFORT", "low").strip().lower() or "low"
MENTOR_PROVIDER = os.getenv("MBAINTEL_MENTOR_PROVIDER", "auto").strip().lower()
MENTOR_ALLOW_OLLAMA = os.getenv("MBAINTEL_MENTOR_ALLOW_OLLAMA", "0") == "1"
APP_ENV = os.getenv("MBAINTEL_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"
MAX_POST_BYTES = 16_384
MAX_REMOTE_HTML_BYTES = env_int("MBAINTEL_MAX_REMOTE_HTML_BYTES", 512_000, 64_000, 1_000_000)
SESSION_DAYS = env_int("MBAINTEL_SESSION_DAYS", 30, 1, 90)
SHORT_SESSION_DAYS = env_int("MBAINTEL_SHORT_SESSION_DAYS", 1, 1, 7)


def env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "")
    values = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    return values or default


ALLOWED_ORIGINS = env_list(
    "MBAINTEL_ALLOWED_ORIGINS",
    [f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"],
)


def ollama_is_loopback() -> bool:
    parsed = urlparse(OLLAMA_URL)
    return parsed.hostname in {"127.0.0.1", "localhost", "::1"}

CATEGORIES = {
    "Top": ["business India", "economy India", "markets India", "global business"],
    "Macroeconomics": ["RBI inflation GDP India", "monetary policy India economy", "India fiscal policy"],
    "Startups": ["startup funding India", "Indian startups business", "venture capital India"],
    "AI": ["AI business India", "artificial intelligence companies India", "enterprise AI automation"],
    "Geopolitics": ["geopolitics trade economy India", "global trade oil shipping economy"],
    "Corporate": ["corporate earnings India", "Indian companies business strategy", "mergers acquisitions India"],
}
