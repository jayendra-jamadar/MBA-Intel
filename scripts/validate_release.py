from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str]) -> None:
    print("$", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def require(path: str) -> None:
    target = ROOT / path
    if not target.exists():
        raise SystemExit(f"Missing required release file: {path}")


def main() -> None:
    for path in [
        "backend/run.py",
        "backend/mbaintel/server.py",
        "frontend/index.html",
        "frontend/article.html",
        "frontend/login.html",
        "prompts/mbaintel-system.md",
        "README.md",
        "Dockerfile",
        "docker-compose.yml",
        ".env.example",
    ]:
        require(path)

    py_files = [str(path) for path in (ROOT / "backend").rglob("*.py")]
    run([sys.executable, "-m", "py_compile", *py_files, "smoke_test.py", "security_audit.py", "stress_test.py"])

    if shutil.which("node"):
        for path in [
            "frontend/script.js",
            "frontend/article.js",
            "frontend/login.js",
            "frontend/home-motion.js",
            "frontend/article-motion.js",
        ]:
            run(["node", "--check", path])
    else:
        print("Node.js not found; skipped frontend syntax check.")

    contract = json.loads((ROOT / "experiments/sample-analysis-contract.json").read_text(encoding="utf-8"))
    required_contract_keys = [
        "contextSnapshot",
        "coreBusinessTension",
        "strategicAnalysis",
        "mbaInsights",
        "interviewGdpiLayer",
        "gdDebate",
        "sixtySecondAnswer",
    ]
    missing = [key for key in required_contract_keys if key not in contract]
    if missing:
        raise SystemExit(f"Analysis contract missing keys: {missing}")

    print("Release validation passed.")


if __name__ == "__main__":
    main()
