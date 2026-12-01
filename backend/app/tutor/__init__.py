"""Lean Reactive Socratic Tutor Package (`backend/app/tutor/`).

Delegates all syntax checks, SymPy verification, node matching,
and DAG state tracking to `navigator/`, and uses `responder.py` solely
to phrase Socratic feedback from `NavigatorResult`.
"""

from .tutor import Session, TutorSession, handle_turn, new_session

__all__ = ["Session", "TutorSession", "handle_turn", "new_session"]
