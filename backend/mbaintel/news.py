from __future__ import annotations

import hashlib
import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus
from xml.etree import ElementTree

import requests

from .config import CACHE_SECONDS, CATEGORIES, IST, MAX_ITEMS_PER_FEED
from .scoring import prep_reason, route_for_story, score_story, source_quality
from .storage import now_ist, upsert_articles


NEWS_CACHE: dict[str, Any] = {"expires_at": 0.0, "items": []}
INGEST_STATUS: dict[str, Any] = {"last_success_at": None, "last_attempt_at": None, "successes": 0, "failures": 0}
_cache_lock = threading.Lock()
_ingest_lock = threading.Lock()


def google_news_url(query: str) -> str:
    encoded = quote_plus(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"


def strip_html(value: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", value or "")
    clean = html.unescape(clean)
    return re.sub(r"\s+", " ", clean).strip()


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
    return title[: -len(suffix)].strip() if source and title.endswith(suffix) else title.strip()


def item_id(link: str, title: str) -> str:
    return hashlib.sha1(f"{link}|{title}".encode("utf-8")).hexdigest()[:14]


def fetch_feed(category: str, query: str) -> list[dict[str, Any]]:
    response = requests.get(
        google_news_url(query),
        timeout=12,
        headers={"User-Agent": "MBAIntelAI/1.0 (+business intelligence platform)"},
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    items: list[dict[str, Any]] = []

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
                "score": score_story(title, summary, category, source),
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


def refresh_news(force: bool = False) -> list[dict[str, Any]]:
    current = time.time()
    with _cache_lock:
        if not force and NEWS_CACHE["items"] and NEWS_CACHE["expires_at"] > current:
            return list(NEWS_CACHE["items"])

    seen: set[str] = set()
    all_items: list[dict[str, Any]] = []
    successes = 0
    failures = 0
    tasks = [(category, query) for category, queries in CATEGORIES.items() for query in queries]

    with _ingest_lock:
        INGEST_STATUS.update({"last_attempt_at": now_ist().isoformat(), "successes": 0, "failures": 0})

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_feed, category, query): (category, query) for category, query in tasks}
        for future in as_completed(futures):
            try:
                for item in future.result():
                    key = re.sub(r"\W+", "", item["title"].lower())[:90]
                    if key not in seen:
                        seen.add(key)
                        all_items.append(item)
                successes += 1
            except (requests.RequestException, ElementTree.ParseError):
                failures += 1

    current_items = [item for item in all_items if is_current_news(item)]
    current_items.sort(key=lambda item: (item["score"], item.get("publishedAt") or ""), reverse=True)
    if current_items:
        upsert_articles(current_items)

    with _ingest_lock:
        INGEST_STATUS.update(
            {
                "successes": successes,
                "failures": failures,
                "last_success_at": now_ist().isoformat() if current_items else INGEST_STATUS.get("last_success_at"),
            }
        )
    with _cache_lock:
        NEWS_CACHE["items"] = current_items
        NEWS_CACHE["expires_at"] = time.time() + CACHE_SECONDS
    return current_items
