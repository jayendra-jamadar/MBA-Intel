from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

import requests

from .config import ALLOW_REMOTE_LLM, OLLAMA_MODEL, OLLAMA_TIMEOUT_SECONDS, OLLAMA_URL, PROMPTS_DIR, USE_OLLAMA, ollama_is_loopback


OLLAMA_STATUS = {"checked_at": 0.0, "available": False}
_ollama_lock = threading.Lock()


def ollama_available() -> bool:
    if not USE_OLLAMA:
        return False
    if not ALLOW_REMOTE_LLM and not ollama_is_loopback():
        return False
    current = time.time()
    with _ollama_lock:
        if current - OLLAMA_STATUS["checked_at"] < 30:
            return bool(OLLAMA_STATUS["available"])
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        available = response.ok
    except requests.RequestException:
        available = False
    with _ollama_lock:
        OLLAMA_STATUS.update({"checked_at": current, "available": available})
    return available


def extract_json(text: str) -> dict[str, Any] | None:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def load_system_prompt() -> str:
    prompt_path = PROMPTS_DIR / "mbaintel-system.md"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return "You are MBAIntel AI. Return careful business analysis as valid JSON."


def generate_json(prompt: str, *, temperature: float = 0.25, num_predict: int = 1800) -> dict[str, Any] | None:
    if not ollama_available():
        return None
    response = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": num_predict},
        },
        timeout=OLLAMA_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    raw = response.json().get("response", "")
    return extract_json(raw)
