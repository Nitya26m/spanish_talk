"""Shared helpers for the Sub-Task 2 spike scripts."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).parent
load_dotenv(HERE / ".env")


def require_env(*names: str) -> dict[str, str]:
    """Return the named env vars, or exit with a clear message if any are missing."""
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        sys.exit(
            f"Missing required environment variable(s): {', '.join(missing)}.\n"
            f"Copy spike/.env.example to spike/.env and fill them in."
        )
    return {n: os.environ[n] for n in names}


def results_dir() -> Path:
    d = HERE / "results"
    d.mkdir(exist_ok=True)
    return d


def out_dir() -> Path:
    d = HERE / "out"
    d.mkdir(exist_ok=True)
    return d
