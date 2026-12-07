"""Interactive Navigation Session Manager for Navigator.

Tracks DAG pointer (`current_node`), `visited_nodes`, attempt `history`,
locked method branch, narrowed `active_solution_paths`, partial per-node
progress (`have`), and custom student variable bindings (`letters`).
"""

from __future__ import annotations

from typing import Any, Optional

try:
    from .graph_loader import get_all_solution_paths
    from .plan_matcher import PlanState, is_plan_node
except ImportError:
    from graph_loader import get_all_solution_paths  # type: ignore[no-redef]
    from plan_matcher import PlanState, is_plan_node  # type: ignore[no-redef]


class NavigatorSession:
    """Encapsulates live traversal state over a single problem's pre-indexed DAG."""

    def __init__(self, dag: dict[str, Any], start_at_root: bool = False) -> None:
        self.dag: dict[str, Any] = dag
        self.start_at_root: bool = start_at_root
        self.all_solution_paths: list[list[str]] = get_all_solution_paths(dag)
        self.active_solution_paths: list[list[str]] = list(self.all_solution_paths)
        self.current_node: dict[str, Any] | None = None
        self.visited_nodes: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self.locked_method_id: Optional[str] = None
        self.have: dict[str, list[str]] = {}
        self.done_early: set[str] = set()   # independent steps done before their turn ('depends_on')
        self.letters: dict[str, str] = {}
        self.plan: PlanState = PlanState()
        self._init_root()

    def _init_root(self) -> None:
        """Position session at `dag['start_node']` when `start_at_root=True`."""
        if not self.start_at_root:
            return
        start_id = self.dag.get("start_node", "start")
        node_map = self.dag.get("node_map") or {n["id"]: n for n in self.dag.get("nodes", [])}
        root = node_map.get(start_id)
        if root is not None:
            self.current_node = root
            self.visited_nodes = [root]

    def is_first_input(self) -> bool:
        """Return True when no DAG node has been matched yet."""
        return self.current_node is None

    def set_first_node(self, node: dict[str, Any], raw_input: str = "", score: float = 1.0) -> None:
        """Initialize the pointer at `node` and narrow candidate solution paths."""
        self.current_node = node
        self.visited_nodes.append(node)
        node_id = node["id"]
        self.have.pop(node_id, None)

        matching_paths = [p for p in self.all_solution_paths if node_id in p]
        self.active_solution_paths = matching_paths if matching_paths else list(self.all_solution_paths)

        self.history.append({
            "step_index": len(self.history) + 1,
            "raw_input": raw_input,
            "node_id": node_id,
            "score": score,
            "status": "INITIAL_MATCH",
            "active_paths_count": len(self.active_solution_paths),
        })

    def advance_to(self, next_node: dict[str, Any], raw_input: str = "", score: float = 1.0) -> None:
        """Move `current_node` forward to `next_node` and narrow active solution paths."""
        prev_node_id = self.current_node["id"] if self.current_node else None
        self.current_node = next_node
        self.visited_nodes.append(next_node)
        next_id = next_node["id"]
        self.have.pop(next_id, None)

        narrowed: list[list[str]] = []
        for path in self.active_solution_paths:
            if next_id in path:
                if prev_node_id and prev_node_id in path:
                    if path.index(next_id) > path.index(prev_node_id):
                        narrowed.append(path)
                else:
                    narrowed.append(path)

        if narrowed:
            self.active_solution_paths = narrowed
        else:
            fallback = [p for p in self.all_solution_paths if next_id in p]
            if fallback:
                self.active_solution_paths = fallback

        self.history.append({
            "step_index": len(self.history) + 1,
            "raw_input": raw_input,
            "node_id": next_id,
            "score": score,
            "status": "ADVANCED",
            "active_paths_count": len(self.active_solution_paths),
        })

    def record_working(self, node: dict[str, Any], raw_input: str = "", have_items: list[str] | None = None) -> None:
        """Store in-place partial progress (`WORKING`) for `node` without advancing `current_node`."""
        node_id = node["id"]
        if have_items is not None:
            self.have[node_id] = list(have_items)
        self.history.append({
            "step_index": len(self.history) + 1,
            "raw_input": raw_input,
            "node_id": node_id,
            "current_node_id": self.current_node["id"] if self.current_node else None,
            "score": 1.0,
            "status": "WORKING",
            "active_paths_count": len(self.active_solution_paths),
        })

    def lock_method(self, method_id: str) -> None:
        """Restrict `active_solution_paths` to branches containing `method_id`."""
        self.locked_method_id = method_id
        filtered = [p for p in self.all_solution_paths if method_id in p]
        if filtered:
            self.active_solution_paths = filtered

    def record_attempt(
        self,
        raw_input: str,
        status: str,
        matched_node: dict[str, Any] | None = None,
        score: float = 0.0,
        skipped_nodes: list[dict[str, Any]] | None = None,
    ) -> None:
        """Append non-advancing attempts (step jumps, invalid paths, wrong claims) to history."""
        self.history.append({
            "step_index": len(self.history) + 1,
            "raw_input": raw_input,
            "node_id": matched_node["id"] if matched_node else None,
            "current_node_id": self.current_node["id"] if self.current_node else None,
            "score": score,
            "status": status,
            "skipped_node_ids": [n["id"] for n in (skipped_nodes or [])],
            "active_paths_count": len(self.active_solution_paths),
        })

    def get_trail_ids(self) -> list[str]:
        """Return visited node IDs in chronological order."""
        return [n["id"] for n in self.visited_nodes]

    def get_trail_display(self) -> str:
        """Format visited trail for debugging/CLI inspection."""
        ids = self.get_trail_ids()
        return " -> ".join(ids) if ids else "(empty)"

    def get_next_node(self) -> dict[str, Any] | None:
        """Return the next promptable step/extraction/conclusion node along active solution paths."""
        concl_id = self.dag.get("conclusion_node", "conclusion")
        if self.current_node and self.current_node.get("id") == concl_id:
            return None
        if not self.active_solution_paths:
            return None

        node_map = self.dag.get("node_map") or {n["id"]: n for n in self.dag.get("nodes", [])}
        path = self.active_solution_paths[0]
        start_idx = 0
        if self.current_node and self.current_node.get("id") in path:
            start_idx = path.index(self.current_node["id"]) + 1

        for nid in path[start_idx:]:
            node = node_map.get(nid)
            if node and is_plan_node(node) and not self.plan.done:
                return node  # "Describe your plan" must be answered before the method's steps
            if node and node.get("type") not in ("start", "method", "choice", "concept"):
                return node
        return None

    def reset(self) -> None:
        """Reset navigation pointer, trail, history, method lock, partial progress, and custom letters."""
        self.current_node = None
        self.visited_nodes = []
        self.history = []
        self.locked_method_id = None
        self.active_solution_paths = list(self.all_solution_paths)
        self.have = {}
        self.letters = {}
        self.plan = PlanState()
        self.done_early = set()
        self._init_root()
