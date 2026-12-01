"""Shared pytest fixtures for the backend test suite."""

import pytest
from app.web import session_logger


@pytest.fixture(autouse=True)
def _isolate_session_logs(tmp_path, monkeypatch):
    """Redirect JSON/JSONL session replay logs into `tmp_path` during tests."""
    logs_dir = tmp_path / "logs"
    monkeypatch.setattr(session_logger, "LOGS_DIR", logs_dir)
    monkeypatch.setattr(session_logger, "SESSIONS_DIR", logs_dir / "sessions")
    monkeypatch.setattr(session_logger, "ERRORS_FILE", logs_dir / "errors.jsonl")
    monkeypatch.setattr(session_logger, "ALL_TURNS_FILE", logs_dir / "all_turns.jsonl")
