"""DAG Path Reachability, Method Routing & Step-Jump Validator (`navigator/path_validator.py`).

Owns pure graph transition validation:
- Directed path discovery & active-branch path selection
- Mandatory intermediate node (`optional == False`) step-jump detection
- Inactive-method classification (`is_other_method_node`)
- Forward reachable node enumeration (`reachable_nodes_from`) for JEV AI fallback
"""

from __future__ import annotations

from typing import Any

try:
    from .graph_loader import build_adjacency, get_all_solution_paths, is_optional_node, load_dag
except ImportError:
    from graph_loader import build_adjacency, get_all_solution_paths, is_optional_node, load_dag  # type: ignore[no-redef]


_ROUTING_TYPES = frozenset({"start", "choice", "concept"})


def find_directed_paths(
    from_node_id: str,
    to_node_id: str,
    dag: dict[str, Any],
) -> list[list[str]]:
    """Find all simple directed paths in the DAG from `from_node_id` to `to_node_id`."""
    if from_node_id == to_node_id:
        return []

    adj = build_adjacency(dag)
    paths: list[list[str]] = []

    def dfs(curr: str, current_path: list[str]) -> None:
        if curr == to_node_id:
            paths.append(list(current_path))
            return
        for neighbor in adj.get(curr, []):
            if neighbor not in current_path:
                current_path.append(neighbor)
                dfs(neighbor, current_path)
                current_path.pop()

    dfs(from_node_id, [from_node_id])
    return paths


def select_best_path(
    from_node_id: str,
    to_node_id: str,
    dag: dict[str, Any],
    active_solution_paths: list[list[str]] | None = None,
) -> list[str] | None:
    """Select the shortest matching subpath preferring active session branches."""
    if active_solution_paths:
        candidate_subpaths: list[list[str]] = []
        for sol_path in active_solution_paths:
            if from_node_id in sol_path and to_node_id in sol_path:
                idx_from = sol_path.index(from_node_id)
                idx_to = sol_path.index(to_node_id)
                if idx_to > idx_from:
                    candidate_subpaths.append(sol_path[idx_from : idx_to + 1])
        if candidate_subpaths:
            candidate_subpaths.sort(key=len)
            return candidate_subpaths[0]

    dag_paths = find_directed_paths(from_node_id, to_node_id, dag)
    if not dag_paths:
        return None
    dag_paths.sort(key=len)
    return dag_paths[0]


def get_skipped_mandatory_nodes(
    path: list[str],
    dag: dict[str, Any],
    skip_routing_nodes: bool = False,
) -> list[dict[str, Any]]:
    """Return intermediate nodes along `path` flagged `optional == False` (mandatory)."""
    if len(path) <= 2:
        return []
    node_map = dag.get("node_map") or {n["id"]: n for n in dag.get("nodes", [])}
    skipped: list[dict[str, Any]] = []
    for node_id in path[1:-1]:
        node = node_map.get(node_id)
        if not node or is_optional_node(node):
            continue
        if skip_routing_nodes and node.get("type") in ("start", "method", "choice", "concept"):
            continue
        skipped.append(node)
    return skipped


get_skipped_important_nodes = get_skipped_mandatory_nodes


def evaluate_transition(
    from_node_id: str,
    to_node_id: str,
    dag: dict[str, Any],
    active_solution_paths: list[list[str]] | None = None,
    skip_routing_nodes: bool = False,
) -> tuple[bool, list[str], list[dict[str, Any]]]:
    """Evaluate transitioning from `from_node_id` to `to_node_id`: `(path_exists, path, skipped_mandatory)`."""
    if from_node_id == to_node_id:
        return False, [], []
    path = select_best_path(from_node_id, to_node_id, dag, active_solution_paths)
    if not path:
        return False, [], []
    return True, path, get_skipped_mandatory_nodes(path, dag, skip_routing_nodes=skip_routing_nodes)


def get_skipped_optional_nodes(
    path: list[str],
    dag: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return intermediate optional nodes along `path`."""
    if len(path) <= 2:
        return []
    node_map = dag.get("node_map") or {n["id"]: n for n in dag.get("nodes", [])}
    return [node_map[nid] for nid in path[1:-1] if nid in node_map and is_optional_node(node_map[nid])]


def is_other_method_node(
    node_id: str,
    all_solution_paths: list[list[str]],
    active_solution_paths: list[list[str]],
) -> bool:
    """Return True when `node_id` belongs only to inactive solution branches."""
    inactive_paths = [p for p in all_solution_paths if p not in active_solution_paths]
    return any(node_id in p for p in inactive_paths)


def reachable_nodes_from(
    current_node_id: str | None,
    dag: dict[str, Any],
    active_solution_paths: list[list[str]] | None = None,
    visited_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Return unvisited forward-reachable nodes from `current_node_id` along solution paths."""
    paths = active_solution_paths or get_all_solution_paths(dag)
    visited = visited_ids or set()
    node_map = dag.get("node_map") or {n["id"]: n for n in dag.get("nodes", [])}

    seen_ids: set[str] = set()
    reachable: list[dict[str, Any]] = []
    for path in paths:
        if current_node_id and current_node_id in path:
            start_idx = path.index(current_node_id) + 1
        elif current_node_id is None:
            start_idx = 0
        else:
            continue
        for nid in path[start_idx:]:
            if nid in seen_ids or nid in visited:
                continue
            node = node_map.get(nid)
            if not node or node.get("type") in _ROUTING_TYPES:
                continue
            seen_ids.add(nid)
            reachable.append(node)
    return reachable


def main(argv: list[str] | None = None) -> None:
    """CLI runner to inspect DAG path transitions and step jumps."""
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Inspect and evaluate DAG path transitions and step jumps.")
    parser.add_argument("graph_path", help="Path to graph.json file.")
    parser.add_argument("from_node", nargs="?", default=None)
    parser.add_argument("to_node", nargs="?", default=None)
    args = parser.parse_args(argv)

    graph_path = Path(args.graph_path)
    if not graph_path.exists():
        raise FileNotFoundError(f"Graph file not found: {graph_path}")

    dag = load_dag(graph_path)
    all_solution_paths = get_all_solution_paths(dag)
    if args.from_node and args.to_node:
        ok, path, skipped = evaluate_transition(args.from_node, args.to_node, dag, all_solution_paths)
        print({"ok": ok, "path": path, "skipped": [n["id"] for n in skipped]})
    else:
        print(f"Loaded {graph_path.name} with {len(all_solution_paths)} paths.")


if __name__ == "__main__":
    main()
