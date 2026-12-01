"""Thread-safe conversation and error replay logger for tutoring sessions.

Replaces `app/services/session_logger.py`. Persists per-session JSON logs,
global turn streams (`all_turns.jsonl`), and mistake streams (`errors.jsonl`)
inside `backend/logs/`.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

# ============================================================================
# 1. Log Storage Configuration & Thread Lock
# ============================================================================

logger = logging.getLogger(__name__)

# Base logs directory: backend/logs/ (3 levels up from app/web/session_logger.py)
LOGS_DIR = Path(__file__).resolve().parent.parent.parent / "logs"
SESSIONS_DIR = LOGS_DIR / "sessions"
ERRORS_FILE = LOGS_DIR / "errors.jsonl"
ALL_TURNS_FILE = LOGS_DIR / "all_turns.jsonl"

_file_lock = threading.Lock()


def _ensure_dirs() -> None:
    """Create the session log directories if they do not exist yet."""
    try:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        logger.warning(f"Failed to create logs directory: {exc}")


# ============================================================================
# 2. Session Lifecycle Logging API
# ============================================================================


def init_session_log(session_id: str, problem_meta: Dict[str, Any]) -> None:
    """Create a fresh per-session JSON replay file when a student starts a problem."""
    try:
        _ensure_dirs()
        now = datetime.now().isoformat()
        session_file = SESSIONS_DIR / f"{session_id}.json"

        # Initial empty transcript scaffold matching frontend/analytics expectations
        data = {
            "session_id": session_id,
            "started_at": now,
            "updated_at": now,
            "problem_id": problem_meta.get("problem_id", ""),
            "problem_title": problem_meta.get("problem_title", ""),
            "chapter": problem_meta.get("chapter", ""),
            "topic": problem_meta.get("topic", ""),
            "grade": problem_meta.get("grade"),
            "completed": False,
            "total_turns": 0,
            "mistakes_count": 0,
            "conversation": [],
        }

        with _file_lock:
            with open(session_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        logger.warning(f"Error initializing session log for {session_id}: {exc}")


def log_turn(
    session_id: str,
    turn_record: Dict[str, Any],
    completed: bool = False,
    problem_id: str = "",
) -> None:
    """Record one evaluated student turn across session JSON, all_turns.jsonl, and errors.jsonl."""
    try:
        _ensure_dirs()
        now = datetime.now().isoformat()
        session_file = SESSIONS_DIR / f"{session_id}.json"

        record_with_time = {
            "timestamp": now,
            **turn_record,
        }

        with _file_lock:
            # Block A: Read or initialize the per-session JSON replay payload
            session_data = None
            if session_file.exists():
                try:
                    with open(session_file, "r", encoding="utf-8") as f:
                        session_data = json.load(f)
                except Exception:
                    session_data = None

            if not session_data:
                session_data = {
                    "session_id": session_id,
                    "started_at": now,
                    "problem_id": problem_id,
                    "completed": completed,
                    "total_turns": 0,
                    "mistakes_count": 0,
                    "conversation": [],
                }

            session_data["updated_at"] = now
            session_data["completed"] = completed
            session_data["total_turns"] = len(session_data["conversation"]) + 1
            if not turn_record.get("is_correct", False):
                session_data["mistakes_count"] = session_data.get("mistakes_count", 0) + 1

            session_data["conversation"].append(record_with_time)

            with open(session_file, "w", encoding="utf-8") as f:
                json.dump(session_data, f, indent=2, ensure_ascii=False)

            # Block B: Append full turn telemetry to all_turns.jsonl
            all_turns_entry = {
                "timestamp": now,
                "session_id": session_id,
                "problem_id": problem_id or session_data.get("problem_id", ""),
                **turn_record,
            }
            with open(ALL_TURNS_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(all_turns_entry, ensure_ascii=False) + "\n")

            # Block C: Append incorrect/unmatched turns to errors.jsonl for diagnostics
            if not turn_record.get("is_correct", False):
                error_entry = {
                    "timestamp": now,
                    "session_id": session_id,
                    "problem_id": problem_id or session_data.get("problem_id", ""),
                    "turn": turn_record.get("turn"),
                    "input": turn_record.get("input"),
                    "verdict": turn_record.get("verdict"),
                    "active_node_id": turn_record.get("node_id"),
                    "active_label": turn_record.get("label"),
                    "feedback": turn_record.get("feedback"),
                    "explanation": turn_record.get("explanation"),
                    "hint": turn_record.get("hint"),
                }
                with open(ERRORS_FILE, "a", encoding="utf-8") as f:
                    f.write(json.dumps(error_entry, ensure_ascii=False) + "\n")

    except Exception as exc:
        logger.warning(f"Error logging turn for session {session_id}: {exc}")


def log_session_reset(session_id: str) -> None:
    """Stamp reset metadata onto an existing session log file."""
    try:
        session_file = SESSIONS_DIR / f"{session_id}.json"
        if not session_file.exists():
            return

        with _file_lock:
            with open(session_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            data["reset_at"] = datetime.now().isoformat()
            with open(session_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        logger.warning(f"Error logging reset for session {session_id}: {exc}")
