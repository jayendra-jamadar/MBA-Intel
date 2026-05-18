from __future__ import annotations

import concurrent.futures
import json
import os
import statistics
import time

import requests


BASE_URL = os.getenv("MBAINTEL_TEST_BASE_URL", "http://127.0.0.1:8100")
TOTAL_REQUESTS = int(os.getenv("MBAINTEL_STRESS_REQUESTS", "80"))
WORKERS = int(os.getenv("MBAINTEL_STRESS_WORKERS", "16"))


def hit_health(_: int) -> dict:
    started = time.perf_counter()
    try:
        response = requests.get(f"{BASE_URL}/api/health", timeout=10)
        return {"status": response.status_code, "ms": (time.perf_counter() - started) * 1000}
    except requests.RequestException:
        return {"status": 0, "ms": (time.perf_counter() - started) * 1000}


def main() -> None:
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(hit_health, range(TOTAL_REQUESTS)))

    statuses: dict[str, int] = {}
    for item in results:
        statuses[str(item["status"])] = statuses.get(str(item["status"]), 0) + 1
    latencies = [item["ms"] for item in results]
    print(
        json.dumps(
            {
                "requests": TOTAL_REQUESTS,
                "workers": WORKERS,
                "statuses": statuses,
                "p50_ms": round(statistics.median(latencies), 2),
                "p95_ms": round(sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)], 2),
                "max_ms": round(max(latencies), 2),
                "note": "429 responses are expected once API rate limiting engages.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
