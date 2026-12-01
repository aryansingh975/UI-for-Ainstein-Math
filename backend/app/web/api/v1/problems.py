"""Problem Catalogue Endpoints (`web/api/v1/problems.py`).

Pure HTTP transport layer — queries `navigator` for problem metadata without reading JSON files directly.
"""

from __future__ import annotations

from typing import List
from fastapi import APIRouter, HTTPException

from app.navigator import get_graph, list_problems
from app.web.schemas import ProblemSummary

router = APIRouter(prefix="/problems")


# ============================================================================
# 1. Problem Catalogue & Detail Endpoints (`web/api/v1/problems.py`)
# ============================================================================


@router.get("", response_model=List[ProblemSummary])
def get_all_problems():
    """Wrapper endpoint converting `navigator.list_problems()` dicts into `ProblemSummary` DTOs."""
    # Map cached navigator problem metadata into public API response models
    return [
        ProblemSummary(
            problem_uuid=p["problem_uuid"],
            navigation_label=p["navigation_label"],
            problem_text=p["problem_text"],
            chapter=p.get("chapter", ""),
            topic=p.get("topic", ""),
            grade=p.get("grade", ""),
        )
        for p in list_problems()
    ]


@router.get("/{problem_id}")
def get_problem_details(problem_id: str):
    """Return sanitized problem text and opening prompt without exposing graph answers."""
    # Block A: Fetch problem DAG from Navigator cache (raises 404 if unknown UUID)
    graph = get_graph(problem_id)
    if not graph:
        raise HTTPException(status_code=404, detail=f"Problem '{problem_id}' not found.")

    # Block B: Choose mandatory extraction prompt first when `optional: false`, else start node prompt
    meta = graph.graph_meta
    start_node = next((n for n in graph.nodes if n.id == graph.start_node), None)
    given_ext = next((n for n in graph.nodes if n.id == "given_extraction"), None)

    return {
        "problem_id": meta.problem_uuid,
        "title": meta.navigation_label or meta.problem_uuid,
        "problem_text": meta.problem_text,
        "description": meta.description,
        "context": meta.problem_context,
        "initial_prompt": (
            given_ext.prompt
            if (given_ext and given_ext.optional is False)
            else (start_node.prompt if start_node else meta.problem_text)
        ),
        "extraction_optional": (given_ext.optional if given_ext else True),
    }
