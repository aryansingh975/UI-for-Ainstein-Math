"""Single Shared OpenRouter API Key Loader and JSON HTTP Client (`tutor/openrouter_client.py`).

Consolidates the duplicated OpenRouter key loading from legacy `app/main.py::_get_api_key`
and HTTP client logic from `app/engine/llm_verifier.py::_post_openrouter`.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any, Dict

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"

# Workspace root (4 levels up from backend/app/tutor/openrouter_client.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


# ============================================================================
# 1. API Key Discovery & Pytest Network Guardrail
# ============================================================================


def get_openrouter_api_key() -> str:
    """Retrieve `OPENROUTER_API_KEY` from environment variables or workspace `.env`."""
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if key:
        return key
    for base in (PROJECT_ROOT, PROJECT_ROOT / "backend"):
        env_file = base / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if stripped.startswith("OPENROUTER_API_KEY="):
                    return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def should_call_remote_llm() -> bool:
    """Guard ensuring pytest runs never call remote APIs unless explicitly opted in."""
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("AINSTEIN_ENABLE_LLM_VERIFIER") != "1":
        return False
    return bool(get_openrouter_api_key())


# ============================================================================
# 2. HTTP Chat Completion Wrapper
# ============================================================================


def _strip_json_fences(text: str) -> str:
    """Remove optional ```json ... ``` markdown fences around JSON replies."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def post_openrouter(payload: Dict[str, Any], timeout: float = 12.0) -> Dict[str, Any]:
    """Execute a JSON POST request to OpenRouter and return the decoded JSON object."""
    api_key = get_openrouter_api_key()
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured")

    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ainstein.local",
            "X-Title": "Ainstein Socratic Math Tutor",
        },
        data=json.dumps(payload).encode("utf-8"),
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    content = str(data["choices"][0]["message"].get("content") or "")
    parsed = json.loads(_strip_json_fences(content))
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from OpenRouter, got {type(parsed).__name__}")
    return parsed
