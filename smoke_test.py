import json
import os
import time

import requests


BASE_URL = os.getenv("MBAINTEL_TEST_BASE_URL", "http://127.0.0.1:8100")


def main() -> None:
    session = requests.Session()
    health = requests.get(f"{BASE_URL}/api/health", timeout=20)
    health.raise_for_status()
    assert health.json()["ok"] is True

    email = f"smoke-{int(time.time())}@mbaintel.local"
    register = session.post(
        f"{BASE_URL}/api/auth/register",
        json={
            "displayName": "Smoke Tester",
            "email": email,
            "password": "smoke-password-123",
            "interests": ["finance", "strategy"],
            "mbaGoal": "IIM interviews",
            "learningPreference": "interview",
        },
        timeout=20,
    )
    register.raise_for_status()

    refresh = session.post(f"{BASE_URL}/api/news/refresh", timeout=90)
    if refresh.status_code == 429:
        print("Refresh was rate-limited; continuing with cached/stored items.")
    else:
        refresh.raise_for_status()

    news = session.get(f"{BASE_URL}/api/news?category=All", timeout=60)
    news.raise_for_status()
    payload = news.json()
    assert payload["items"], "Expected at least one news item"

    first = payload["items"][0]
    article_started = time.perf_counter()
    article = session.get(f"{BASE_URL}/api/article/{first['id']}", timeout=30)
    article_elapsed = time.perf_counter() - article_started
    article.raise_for_status()
    analysis = article.json()
    assert analysis["contextSnapshot"]
    assert analysis["mbaThinkingLayer"]["frameworks"]
    assert analysis["interviewGdpiLayer"]["piQuestions"]
    assert article_elapsed < 8, f"Progressive article response was too slow: {article_elapsed:.2f}s"

    print(
        json.dumps(
            {
                "health_ok": True,
                "news_count": payload["count"],
                "first_title": first["title"],
                "analysis_provider": analysis["provider"],
                "analysis_model": analysis["model"],
                "analysis_status": analysis.get("analysisStatus"),
                "background_pending": analysis.get("backgroundPending"),
                "article_elapsed_seconds": round(article_elapsed, 2),
                "frameworks": analysis["mbaThinkingLayer"]["frameworks"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
