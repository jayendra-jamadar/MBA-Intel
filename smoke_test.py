import json

import requests


BASE_URL = "http://127.0.0.1:8000"


def main() -> None:
    health_response = requests.get(f"{BASE_URL}/api/health", timeout=20)
    health_response.raise_for_status()
    health = health_response.json()
    assert health["ok"] is True

    refresh_response = requests.post(f"{BASE_URL}/api/news/refresh", timeout=60)
    refresh_response.raise_for_status()

    news_response = requests.get(f"{BASE_URL}/api/news?category=All", timeout=60)
    news_response.raise_for_status()
    news = news_response.json()
    assert news["items"], "Expected at least one current news item"

    first = news["items"][0]
    analysis_response = requests.post(f"{BASE_URL}/api/news/{first['id']}/analysis", timeout=120)
    analysis_response.raise_for_status()
    analysis = analysis_response.json()
    assert len(analysis["frameworks"]) >= 3
    assert len(analysis["interviewQuestions"]) >= 3

    save_response = requests.post(f"{BASE_URL}/api/news/{first['id']}/save", json={"saved": True}, timeout=20)
    save_response.raise_for_status()
    assert save_response.json()["saved"] is True

    bad_response = requests.post(
        f"{BASE_URL}/api/news/{first['id']}/save",
        data="{bad",
        headers={"Content-Type": "application/json"},
        timeout=20,
    )
    assert bad_response.status_code == 400

    print(
        json.dumps(
            {
                "health_ok": health["ok"],
                "ollama_available": health["ollama"],
                "news_count": news["count"],
                "first_title": first["title"],
                "analysis_provider": analysis["provider"],
                "analysis_model": analysis["model"],
                "frameworks": analysis["frameworks"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
