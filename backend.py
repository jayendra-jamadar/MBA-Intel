from __future__ import annotations

import gzip
import hashlib
import html
import ipaddress
import json
import os
import re
import socket
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from xml.etree import ElementTree

import requests


ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "public"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "mbaintel.sqlite3"
IST = timezone(timedelta(hours=5, minutes=30))

def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


CACHE_SECONDS = env_int("MBAINTEL_CACHE_SECONDS", 900, 60, 3600)
MAX_ITEMS_PER_FEED = env_int("MBAINTEL_MAX_ITEMS_PER_FEED", 45, 10, 80)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
USE_OLLAMA = os.getenv("MBAINTEL_USE_OLLAMA", "1") != "0"
MAX_POST_BYTES = 16_384

FEEDS = {
    "Top": ["business India", "economy India", "markets India", "global business"],
    "Macroeconomics": ["RBI inflation GDP India", "monetary policy India economy", "India fiscal policy"],
    "Startups": ["startup funding India", "Indian startups business", "venture capital India"],
    "AI": ["AI business India", "artificial intelligence companies India", "enterprise AI"],
    "Geopolitics": ["geopolitics trade economy India", "global trade oil shipping economy"],
    "Corporate": ["corporate earnings India", "Indian companies business strategy", "mergers acquisitions India"],
}

FRAMEWORK_HINTS = [
    ("rbi inflation gdp monetary policy liquidity rates bank fiscal", "PESTLE"),
    ("margin profitability revenue cost pricing unit economics burn cac", "Unit Economics"),
    ("competition rival market share supplier buyer substitute entry", "Porter Five Forces"),
    ("startup funding venture burn retention marketplace", "Startup Metrics"),
    ("ai automation model software enterprise saas data", "Switching Costs"),
    ("oil shipping geopolitics trade supply chain tariff", "Scenario Planning"),
    ("consumer rural demand brand distribution product", "4Ps"),
    ("capex investment ev hybrid uncertainty option", "Real Options"),
]

NEWS_CACHE = {"expires_at": 0.0, "items": []}
INGEST_STATUS = {"last_success_at": None, "last_attempt_at": None, "successes": 0, "failures": 0}
OLLAMA_STATUS = {"checked_at": 0.0, "available": False}

# --- Thread safety (C1) ---
_cache_lock = threading.Lock()
_ingest_lock = threading.Lock()
_ollama_lock = threading.Lock()
_rate_lock = threading.Lock()
_refresh_timestamps: dict[str, float] = {}  # V6: per-IP rate limiting
REFRESH_COOLDOWN = 60  # seconds between refreshes per IP

# --- Thread-local DB connection reuse (P1) ---
_thread_local = threading.local()

# --- Validation (V1) ---
_VALID_ID_RE = re.compile(r"^[a-f0-9]{1,40}$")

def validate_article_id(article_id: str) -> bool:
    return bool(_VALID_ID_RE.match(article_id))

# --- SSRF protection (V2) ---
def is_safe_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = parsed.hostname or ""
        if not hostname:
            return False
        try:
            addr = ipaddress.ip_address(hostname)
            return addr.is_global
        except ValueError:
            pass
        try:
            resolved = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
            for _, _, _, _, sockaddr in resolved:
                addr = ipaddress.ip_address(sockaddr[0])
                if not addr.is_global:
                    return False
        except socket.gaierror:
            return False
        return True
    except Exception:
        return False

# --- Rate limiting (V6) ---
def check_rate_limit(ip: str) -> bool:
    now = time.time()
    with _rate_lock:
        last = _refresh_timestamps.get(ip, 0.0)
        if now - last < REFRESH_COOLDOWN:
            return False
        _refresh_timestamps[ip] = now
        # Prune old entries
        cutoff = now - REFRESH_COOLDOWN * 2
        _refresh_timestamps.update({k: v for k, v in _refresh_timestamps.items() if v > cutoff})
        return True


def now_ist() -> datetime:
    return datetime.now(IST)


def db() -> sqlite3.Connection:
    """Return a thread-local reusable SQLite connection (P1)."""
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
                prep_reason TEXT NOT NULL DEFAULT '',
                source_quality TEXT NOT NULL DEFAULT 'Standard source',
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

            CREATE TABLE IF NOT EXISTS saved_articles (
                article_id TEXT PRIMARY KEY,
                saved_at TEXT NOT NULL,
                FOREIGN KEY(article_id) REFERENCES articles(id)
            );

            CREATE INDEX IF NOT EXISTS idx_articles_category ON articles(category);
            CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles(published_at);
            CREATE INDEX IF NOT EXISTS idx_saved_articles_saved_at ON saved_articles(saved_at);
        """
    )
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(articles)").fetchall()}
    if "prep_reason" not in existing:
        conn.execute("ALTER TABLE articles ADD COLUMN prep_reason TEXT NOT NULL DEFAULT ''")
    if "source_quality" not in existing:
        conn.execute("ALTER TABLE articles ADD COLUMN source_quality TEXT NOT NULL DEFAULT 'Standard source'")
    conn.commit()


def google_news_url(query: str) -> str:
    encoded = quote_plus(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"


def strip_html(value: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", value or "")
    clean = html.unescape(clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(IST)
    except (TypeError, ValueError, IndexError):
        return None


def text_of(node: ElementTree.Element, name: str) -> str:
    child = node.find(name)
    return child.text.strip() if child is not None and child.text else ""


def source_of(item: ElementTree.Element, title: str) -> str:
    source = text_of(item, "source")
    if source:
        return source
    if " - " in title:
        return title.rsplit(" - ", 1)[-1].strip()
    return "Google News"


def title_without_source(title: str, source: str) -> str:
    suffix = f" - {source}"
    if source and title.endswith(suffix):
        return title[: -len(suffix)].strip()
    return title.strip()


def item_id(link: str, title: str) -> str:
    return hashlib.sha1(f"{link}|{title}".encode("utf-8")).hexdigest()[:14]


def score_story(title: str, summary: str, category: str) -> int:
    text = f"{title} {summary} {category}".lower()
    score = 56
    for word in ["rbi", "inflation", "gdp", "funding", "earnings", "ai", "trade", "oil", "market", "policy"]:
        if word in text:
            score += 5
    if category in {"Macroeconomics", "AI", "Corporate"}:
        score += 8
    return min(score, 97)


def route_for_story(title: str, summary: str, category: str) -> str:
    text = f"{title} {summary} {category}".lower()
    if category in {"Macroeconomics", "AI"} or any(word in text for word in ["rbi", "policy", "strategy"]):
        return "premium"
    if category in {"Startups", "Geopolitics"}:
        return "cheap"
    return "local"


def source_quality(source: str) -> str:
    source_lower = source.lower()
    strong = ["reuters", "bloomberg", "economic times", "business standard", "livemint", "moneycontrol", "financial express", "hindu businessline"]
    return "Strong source" if any(name in source_lower for name in strong) else "Standard source"


def prep_reason(title: str, summary: str, category: str) -> str:
    text = f"{title} {summary}".lower()
    if category == "Macroeconomics" or any(word in text for word in ["rbi", "inflation", "gdp", "policy"]):
        return "Useful for macro and policy interviews"
    if category == "Startups" or any(word in text for word in ["funding", "startup", "venture"]):
        return "Useful for startup strategy and unit economics"
    if category == "AI" or "ai" in text or "artificial intelligence" in text:
        return "Useful for technology strategy and disruption"
    if category == "Geopolitics":
        return "Useful for GD topics and risk analysis"
    if category == "Corporate":
        return "Useful for company strategy and case discussions"
    return "Useful for current affairs context"


def fetch_feed(category: str, query: str) -> list[dict[str, Any]]:
    response = requests.get(
        google_news_url(query),
        timeout=12,
        headers={"User-Agent": "MBAIntelAI/1.0 (+local MVP)"},
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    items = []

    for node in root.findall("./channel/item")[:MAX_ITEMS_PER_FEED]:
        raw_title = text_of(node, "title")
        link = text_of(node, "link")
        published = parse_date(text_of(node, "pubDate"))
        source = source_of(node, raw_title)
        title = title_without_source(raw_title, source)
        summary = strip_html(text_of(node, "description"))

        if not title or not link:
            continue

        items.append(
            {
                "id": item_id(link, title),
                "title": title,
                "source": source,
                "url": link,
                "category": category,
                "publishedAt": published.isoformat() if published else None,
                "publishedLabel": published.strftime("%d %b, %I:%M %p IST") if published else "Latest",
                "summary": summary or "No summary available from the feed.",
                "score": score_story(title, summary, category),
                "route": route_for_story(title, summary, category),
                "prepReason": prep_reason(title, summary, category),
                "sourceQuality": source_quality(source),
            }
        )

    return items


def is_current_news(item: dict[str, Any]) -> bool:
    if not item.get("publishedAt"):
        return True
    published = datetime.fromisoformat(item["publishedAt"])
    current = now_ist()
    return published.astimezone(IST).date() == current.date() or published >= current - timedelta(hours=24)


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


def get_news(force: bool = False) -> list[dict[str, Any]]:
    current = time.time()
    with _cache_lock:
        if not force and NEWS_CACHE["items"] and NEWS_CACHE["expires_at"] > current:
            return NEWS_CACHE["items"]

    seen: set[str] = set()
    all_items: list[dict[str, Any]] = []
    successes = 0
    failures = 0

    with _ingest_lock:
        INGEST_STATUS.update({"last_attempt_at": now_ist().isoformat(), "successes": 0, "failures": 0})

    # P3: Parallel RSS fetching
    tasks = [(cat, q) for cat, queries in FEEDS.items() for q in queries]

    def _fetch(args: tuple[str, str]) -> list[dict[str, Any]]:
        return fetch_feed(args[0], args[1])

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch, t): t for t in tasks}
        for future in as_completed(futures):
            try:
                items = future.result()
                for item in items:
                    key = re.sub(r"\W+", "", item["title"].lower())[:90]
                    if key not in seen:
                        seen.add(key)
                        all_items.append(item)
                successes += 1
            except (requests.RequestException, ElementTree.ParseError):
                failures += 1

    current_items = [item for item in all_items if is_current_news(item)]
    current_items.sort(key=lambda item: (item.get("publishedAt") or ""), reverse=True)
    if current_items:
        upsert_articles(current_items)

    with _ingest_lock:
        INGEST_STATUS.update({
            "successes": successes,
            "failures": failures,
            "last_success_at": now_ist().isoformat() if current_items else INGEST_STATUS.get("last_success_at"),
        })

    with _cache_lock:
        NEWS_CACHE["items"] = current_items
        NEWS_CACHE["expires_at"] = time.time() + CACHE_SECONDS

    return current_items


def row_to_article(row: sqlite3.Row) -> dict[str, Any]:
    prep = row["prep_reason"] or prep_reason(row["title"], row["summary"], row["category"])
    quality = row["source_quality"] or source_quality(row["source"])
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
        "prepReason": prep,
        "sourceQuality": quality,
        "saved": bool(row["saved"]),
    }


def query_articles(category: str = "All", search: str = "", current_only: bool = True) -> list[dict[str, Any]]:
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

    sql = f"""
        SELECT articles.*, saved_articles.article_id IS NOT NULL AS saved
        FROM articles
        LEFT JOIN saved_articles ON saved_articles.article_id = articles.id
        WHERE {' AND '.join(where)}
        ORDER BY COALESCE(published_at, updated_at) DESC
        LIMIT 500
    """
    conn = db()
    rows = conn.execute(sql, params).fetchall()
    return [row_to_article(row) for row in rows]


def get_article(article_id: str) -> dict[str, Any] | None:
    conn = db()
    row = conn.execute(
        """
        SELECT articles.*, saved_articles.article_id IS NOT NULL AS saved
        FROM articles
        LEFT JOIN saved_articles ON saved_articles.article_id = articles.id
        WHERE articles.id = ?
        """,
        (article_id,),
    ).fetchone()
    return row_to_article(row) if row else None


def frameworks_for(item: dict[str, Any]) -> list[str]:
    text = f"{item['title']} {item['summary']} {item['category']}".lower()
    matches = [framework for hints, framework in FRAMEWORK_HINTS if any(word in text for word in hints.split())]
    defaults = ["PESTLE", "Porter Five Forces", "Unit Economics", "Scenario Planning"]
    return list(dict.fromkeys([*matches, *defaults]))[:4]


def article_context(item: dict[str, Any]) -> str:
    """Fetch article text, with SSRF protection (V2)."""
    url = item.get("url", "")
    if not is_safe_url(url):
        return ""
    try:
        response = requests.get(url, timeout=6, headers={"User-Agent": "MBAIntelAI/1.0"}, allow_redirects=False)
        if not response.ok or "text/html" not in response.headers.get("Content-Type", ""):
            return ""
        return strip_html(response.text)[:3500]
    except requests.RequestException:
        return ""


def factual_brief(item: dict[str, Any], context: str = "") -> list[str]:
    base = strip_html(f"{item['title']}. {item['summary']} {context}")
    sentences = re.split(r"(?<=[.!?])\s+", base)
    facts = [sentence.strip() for sentence in sentences if 40 <= len(sentence.strip()) <= 240]
    return facts[:5] or [item["title"], item["summary"]]


def fallback_analysis(item: dict[str, Any]) -> dict[str, Any]:
    title = item["title"]
    category = item["category"]
    context = article_context(item)
    return {
        "summary": item["summary"],
        "factualBrief": factual_brief(item, context),
        "sourceSnippet": item["summary"][:220] + ("…" if len(item["summary"]) > 220 else ""),
        "aiSummary": {
            "whatHappened": f"{title}.",
            "whoIsAffected": f"Stakeholders in the {category.lower()} space — companies, investors, policy makers, and consumers.",
            "whyNow": "This story has emerged amid evolving market and policy conditions that make timing critical.",
            "shortContext": f"This is a {category.lower()} development that connects to broader business strategy, competitive dynamics, and economic fundamentals.",
        },
        "whyItMatters": (
            f"This {category.lower()} story is useful for MBA prep because it connects a current event "
            "to decisions around growth, margins, risk, competition, policy response or capital allocation."
        ),
        "whyItMattersTable": [
            {"event": title[:80], "impact": f"Shifts competitive dynamics in the {category.lower()} space"},
            {"event": "Market reaction", "impact": "Investor sentiment and capital allocation may adjust"},
            {"event": "Policy implications", "impact": "Regulatory or strategic responses likely to follow"},
        ],
        "mbaInsights": {
            "businessImpact": f"Revenue and growth trajectories for companies in the {category.lower()} space may shift.",
            "strategicImpact": f"Expansion plans and competitive positioning could be re-evaluated based on this development.",
            "financialImpact": "Cost structures, borrowing costs, or valuation multiples may be affected.",
            "operationalImpact": "Supply chain, logistics, or operational efficiency adjustments may be needed.",
            "marketImpact": "Investor sentiment, market confidence, and capital flows could be influenced.",
        },
        "strategicAnalysis": (
            f"The strategic question behind '{title}' is who gains leverage, which cost or revenue drivers "
            "change, and whether leaders should respond with speed, caution or optionality."
        ),
        "frameworks": (fws := frameworks_for(item)),
        "frameworkMapping": [
            {"framework": fw, "relevance": f"Applicable to analyze the {category.lower()} implications of this story."}
            for fw in fws
        ],
        "strategicQuestions": [
            f"Is the current trajectory described in '{title[:60]}' sustainable long-term?",
            "Which stakeholders gain or lose the most from this development?",
            "What would a contrarian perspective look like on this issue?",
            "How does this connect to broader macroeconomic or industry trends?",
        ],
        "interviewQuestions": [
            "What are the first-order and second-order business effects of this news?",
            "Which stakeholder has gained or lost bargaining power because of this development?",
            "If you were advising a CEO affected by this story, what would you recommend in the next 90 days?",
            "How would you frame this development in a 60-second PI answer?",
        ],
        "gdDebate": {
            "topic": f"Should businesses aggressively respond to developments like '{title[:60]}'?",
            "forPoints": [
                "First-mover advantage in a rapidly evolving landscape",
                "Market share consolidation opportunity",
                "Signaling strength to investors and stakeholders",
            ],
            "againstPoints": [
                "Risk of overreaction without sufficient data",
                "Capital preservation in uncertain environments",
                "Potential for regulatory backlash or market correction",
            ],
        },
        "discussionPoints": [
            "Separate signal from noise before making a strategic recommendation.",
            "Connect macro or industry change to unit economics and competitive advantage.",
            "State assumptions clearly and explain what data would change your answer.",
        ],
        "sixtySecondAnswer": (
            f"In an interview, I would frame '{title}' as a {category.lower()} signal, identify the stakeholders affected, "
            "then evaluate the strategic response using risk, incentives and unit economics."
        ),
        "counterArguments": [
            "The feed may not contain enough detail to infer long-term impact.",
            "A single news item can be noisy without supporting data or trend confirmation.",
        ],
    }


def extract_json(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def clean_text(value: Any, fallback: str = "") -> str:
    if not isinstance(value, str):
        return fallback
    return value.strip()[:2500] or fallback


def clean_list(value: Any, fallback: list[str], limit: int = 5) -> list[str]:
    if not isinstance(value, list):
        return fallback[:limit]
    cleaned = [str(item).strip()[:500] for item in value if str(item).strip()]
    return (cleaned or fallback)[:limit]


def clean_dict(value: Any, fallback: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict):
        return fallback
    result = {}
    for key, default_val in fallback.items():
        raw = value.get(key)
        if isinstance(default_val, str):
            result[key] = clean_text(raw, default_val)
        elif isinstance(default_val, list):
            result[key] = clean_list(raw, default_val, 5)
        else:
            result[key] = raw if raw else default_val
    return result


def clean_table(value: Any, fallback: list[dict[str, str]]) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return fallback
    cleaned = []
    for entry in value[:6]:
        if isinstance(entry, dict) and entry.get("event") and entry.get("impact"):
            cleaned.append({"event": str(entry["event"])[:200], "impact": str(entry["impact"])[:300]})
    return cleaned or fallback


def normalize_analysis(payload: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    fallback = fallback_analysis(item)
    gd_raw = payload.get("gdDebate", {})
    gd_fallback = fallback["gdDebate"]
    return {
        "summary": clean_text(payload.get("summary"), fallback["summary"]),
        "factualBrief": clean_list(payload.get("factualBrief"), fallback["factualBrief"], 5),
        "sourceSnippet": clean_text(payload.get("sourceSnippet"), fallback["sourceSnippet"]),
        "aiSummary": clean_dict(payload.get("aiSummary"), fallback["aiSummary"]),
        "whyItMatters": clean_text(payload.get("whyItMatters"), fallback["whyItMatters"]),
        "whyItMattersTable": clean_table(payload.get("whyItMattersTable"), fallback["whyItMattersTable"]),
        "mbaInsights": clean_dict(payload.get("mbaInsights"), fallback["mbaInsights"]),
        "strategicAnalysis": clean_text(payload.get("strategicAnalysis"), fallback["strategicAnalysis"]),
        "frameworks": clean_list(payload.get("frameworks"), fallback["frameworks"], 5),
        "frameworkMapping": clean_table(payload.get("frameworkMapping"), fallback.get("frameworkMapping", [])),
        "strategicQuestions": clean_list(payload.get("strategicQuestions"), fallback["strategicQuestions"], 5),
        "interviewQuestions": clean_list(payload.get("interviewQuestions"), fallback["interviewQuestions"], 5),
        "gdDebate": {
            "topic": clean_text(gd_raw.get("topic") if isinstance(gd_raw, dict) else None, gd_fallback["topic"]),
            "forPoints": clean_list(gd_raw.get("forPoints") if isinstance(gd_raw, dict) else None, gd_fallback["forPoints"], 5),
            "againstPoints": clean_list(gd_raw.get("againstPoints") if isinstance(gd_raw, dict) else None, gd_fallback["againstPoints"], 5),
        },
        "discussionPoints": clean_list(payload.get("discussionPoints"), fallback["discussionPoints"], 4),
        "sixtySecondAnswer": clean_text(payload.get("sixtySecondAnswer"), fallback["sixtySecondAnswer"]),
        "counterArguments": clean_list(payload.get("counterArguments"), fallback["counterArguments"], 3),
    }


def ollama_available() -> bool:
    if not USE_OLLAMA:
        return False
    current = time.time()
    with _ollama_lock:
        if current - OLLAMA_STATUS["checked_at"] < 30:
            return bool(OLLAMA_STATUS["available"])
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        with _ollama_lock:
            OLLAMA_STATUS.update({"checked_at": current, "available": response.ok})
        return response.ok
    except requests.RequestException:
        with _ollama_lock:
            OLLAMA_STATUS.update({"checked_at": current, "available": False})
        return False


def ollama_analysis(item: dict[str, Any]) -> dict[str, Any] | None:
    if not ollama_available():
        return None

    prompt = f"""
You are MBAIntel AI, an elite MBA interview and business strategy assistant.
Analyze this news item and return ONLY valid JSON with ALL these keys:

1. summary (string): concise overview
2. factualBrief (array of 3-5 strings): factual bullets
3. sourceSnippet (string): short attributed extract from the news
4. aiSummary (object): keys: whatHappened, whoIsAffected, whyNow, shortContext — each a concise string
5. whyItMatters (string): why this matters for MBA prep
6. whyItMattersTable (array of objects): each with "event" and "impact" keys, 3-4 entries
7. mbaInsights (object): keys: businessImpact, strategicImpact, financialImpact, operationalImpact, marketImpact — each a concise string
8. strategicAnalysis (string): deeper strategic analysis
9. frameworks (array of 3-5 strings): relevant MBA frameworks
10. frameworkMapping (array of objects): each with "framework" and "relevance" keys
11. strategicQuestions (array of 3-4 strings): strategic thinking questions
12. interviewQuestions (array of 4 strings): PI-style interview questions
13. gdDebate (object): keys: topic (string), forPoints (array of 3 strings), againstPoints (array of 3 strings)
14. discussionPoints (array of 3 strings): concise GD discussion points
15. sixtySecondAnswer (string): a 60-second interview answer framework
16. counterArguments (array of 2-3 strings): counterarguments to consider

Rules:
- Be MBA-oriented, not overly technical
- Do not invent facts beyond the item text
- Make insights actionable and specific to this news

News:
Title: {item['title']}
Category: {item['category']}
Source: {item['source']}
Published: {item['publishedLabel']}
Feed summary: {item['summary']}
"""
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.2, "num_predict": 700},
            },
            timeout=90,
        )
        response.raise_for_status()
        raw = response.json().get("response", "")
        payload = extract_json(raw)
        if not payload:
            return None
        return normalize_analysis(payload, item)
    except requests.RequestException:
        return None


def cached_analysis(article_id: str) -> dict[str, Any] | None:
    conn = db()
    row = conn.execute("SELECT payload FROM analyses WHERE article_id = ?", (article_id,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["payload"])
    except json.JSONDecodeError:
        conn.execute("DELETE FROM analyses WHERE article_id = ?", (article_id,))
        conn.commit()
        return None


def save_analysis(article_id: str, payload: dict[str, Any], provider: str, model: str) -> None:
    conn = db()
    conn.execute(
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
    conn.commit()


def analyze_article(item: dict[str, Any], force: bool = False) -> dict[str, Any]:
    if not force:
        cached = cached_analysis(item["id"])
        if cached:
            payload = {
                "id": item["id"],
                "title": item["title"],
                "source": item["source"],
                "url": item["url"],
                "category": item["category"],
                "publishedLabel": item["publishedLabel"],
                "route": item["route"],
                "score": item["score"],
                "saved": item.get("saved", False),
                "provider": cached.get("provider", "rules"),
                "model": cached.get("model", "fallback"),
                "cached": True,
                **normalize_analysis(cached, item),
            }
            return payload

    provider = "rules"
    model = "fallback"
    analysis = ollama_analysis(item)
    if analysis:
        provider = "ollama"
        model = OLLAMA_MODEL
    else:
        analysis = fallback_analysis(item)

    payload = {
        "id": item["id"],
        "title": item["title"],
        "source": item["source"],
        "url": item["url"],
        "category": item["category"],
        "publishedLabel": item["publishedLabel"],
        "route": item["route"],
        "score": item["score"],
        "saved": item.get("saved", False),
        "provider": provider,
        "model": model,
        "cached": False,
        **analysis,
    }
    save_analysis(item["id"], payload, provider, model)
    return payload


def set_saved(article_id: str, saved: bool) -> bool:
    conn = db()
    if saved:
        conn.execute(
            "INSERT OR IGNORE INTO saved_articles(article_id, saved_at) VALUES (?, ?)",
            (article_id, now_ist().isoformat()),
        )
    else:
        conn.execute("DELETE FROM saved_articles WHERE article_id = ?", (article_id,))
    conn.commit()
    return saved


def saved_articles() -> list[dict[str, Any]]:
    conn = db()
    rows = conn.execute(
        """
        SELECT articles.*, 1 AS saved
        FROM saved_articles
        JOIN articles ON articles.id = saved_articles.article_id
        ORDER BY saved_articles.saved_at DESC
        """
    ).fetchall()
    return [row_to_article(row) for row in rows]


def read_json_body(handler: SimpleHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or "0")
    if length == 0:
        return {}
    if "application/json" not in handler.headers.get("Content-Type", ""):
        raise ValueError("Content-Type must be application/json")
    if length > MAX_POST_BYTES:
        raise ValueError("Request body too large")
    body = handler.rfile.read(length).decode("utf-8")
    try:
        payload = json.loads(body or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError("Malformed JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    return payload


def json_response(handler: SimpleHTTPRequestHandler, payload: object, status: int = 200) -> None:
    """Send JSON with security headers (V4, V5) and optional gzip (P6)."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    # P6: gzip if client supports it and body is large enough
    accept_enc = handler.headers.get("Accept-Encoding", "")
    if "gzip" in accept_enc and len(raw) > 512:
        body = gzip.compress(raw, compresslevel=5)
        use_gzip = True
    else:
        body = raw
        use_gzip = False
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    # V4: CORS
    handler.send_header("Access-Control-Allow-Origin", handler.headers.get("Origin", "*") if False else "*")
    # V5: Security headers
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    if use_gzip:
        handler.send_header("Content-Encoding", "gzip")
    handler.end_headers()
    handler.wfile.write(body)


def html_response(handler: SimpleHTTPRequestHandler, body: bytes) -> None:
    """Send HTML with security headers (V5)."""
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.end_headers()
    handler.wfile.write(body)


class MBAIntelHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".css": "text/css",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:
        print(f"[MBAIntel] {self.address_string()} - {format % args}")

    def do_GET(self) -> None:
        try:
            return self.route_get()
        except Exception as exc:
            print(f"[MBAIntel ERROR] {exc}")  # V3: log server-side only
            return json_response(self, {"error": "Internal server error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def route_get(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/api/health":
            # P2: O(1) article count instead of deserializing all rows
            conn = db()
            count = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            return json_response(
                self,
                {
                    "ok": True,
                    "database": "sqlite",
                    "articles": count,
                    "ollama": ollama_available(),
                    "ollamaModel": OLLAMA_MODEL,
                    "ingest": INGEST_STATUS,
                },
            )

        if path == "/api/config":
            return json_response(
                self,
                {
                    "categories": ["All", *FEEDS.keys()],
                    "ollamaEnabled": USE_OLLAMA,
                    "ollamaAvailable": ollama_available(),
                    "ollamaModel": OLLAMA_MODEL,
                },
            )

        if path == "/api/news":
            return self.handle_news(parsed.query)

        if path == "/api/saved":
            return json_response(self, {"items": saved_articles()})

        if path.startswith("/api/article/"):
            article_id = unquote(path.split("/")[-1])
            if not validate_article_id(article_id):  # V1
                return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
            return self.handle_article_api(article_id, parsed.query)

        if path.startswith("/api/"):
            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)

        if path == "/article":
            article_page = PUBLIC_DIR / "article.html"
            if article_page.exists():
                body = article_page.read_bytes()
                return html_response(self, body)  # V5

        return super().do_GET()

    def do_POST(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            if path == "/api/news/refresh":
                # V6: Rate limiting
                client_ip = self.client_address[0]
                if not check_rate_limit(client_ip):
                    return json_response(self, {"error": "Rate limit exceeded. Try again in 60 seconds."}, HTTPStatus.TOO_MANY_REQUESTS)
                get_news(force=True)
                return json_response(self, {"ok": True, "ingest": INGEST_STATUS})
            if path.startswith("/api/news/") and path.endswith("/analysis"):
                news_id = unquote(path.split("/")[-2])
                if not validate_article_id(news_id):  # V1
                    return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
                return self.handle_analysis(news_id, parsed.query)
            if path.startswith("/api/news/") and path.endswith("/save"):
                news_id = unquote(path.split("/")[-2])
                if not validate_article_id(news_id):  # V1
                    return json_response(self, {"error": "Invalid article ID"}, HTTPStatus.BAD_REQUEST)
                payload = read_json_body(self)
                if not get_article(news_id):
                    return json_response(self, {"error": "News item not found"}, HTTPStatus.NOT_FOUND)
                saved = set_saved(news_id, bool(payload.get("saved", True)))
                return json_response(self, {"id": news_id, "saved": saved})
            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return json_response(self, {"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            print(f"[MBAIntel ERROR] {exc}")  # V3: log server-side only
            return json_response(self, {"error": "Internal server error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def handle_news(self, query_string: str) -> None:
        params = parse_qs(query_string)
        category = params.get("category", ["All"])[0]
        search = params.get("q", [""])[0].strip()

        items = query_articles(category=category, search=search)
        return json_response(
            self,
            {
                "date": now_ist().strftime("%Y-%m-%d"),
                "count": len(items),
                "items": items,
                "sourceNote": "Live RSS ingestion, persisted in SQLite, focused on today and the latest 24 hours.",
                "ingest": INGEST_STATUS,
            },
        )

    def handle_analysis(self, news_id: str, query_string: str) -> None:
        params = parse_qs(query_string)
        force = params.get("refresh", ["0"])[0] == "1"
        item = get_article(news_id)
        if not item:
            get_news(force=True)
            item = get_article(news_id)
        if not item:
            return json_response(self, {"error": "News item not found."}, HTTPStatus.NOT_FOUND)
        return json_response(self, analyze_article(item, force=force))

    def handle_article_api(self, article_id: str, query_string: str) -> None:
        params = parse_qs(query_string)
        force = params.get("refresh", ["0"])[0] == "1"
        item = get_article(article_id)
        if not item:
            get_news(force=True)
            item = get_article(article_id)
        if not item:
            return json_response(self, {"error": "Article not found."}, HTTPStatus.NOT_FOUND)
        return json_response(self, analyze_article(item, force=force))


def main() -> None:
    init_db()
    port = env_int("MBAINTEL_PORT", 8000, 1024, 65535)
    server = ThreadingHTTPServer(("127.0.0.1", port), MBAIntelHandler)
    print(f"MBAIntel AI running at http://127.0.0.1:{port}")
    print(f"SQLite database: {DB_PATH}")
    print(f"Ollama enabled: {USE_OLLAMA}; model: {OLLAMA_MODEL}; available: {ollama_available()}")
    server.serve_forever()


if __name__ == "__main__":
    main()
