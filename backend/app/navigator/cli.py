"""Interactive Terminal Entry Point for Navigator v2.

Allows interactive step-by-step traversal through a solution DAG:
- Checks DAG reachability
- Detects and flags step jumps over important nodes
- Maintains full session history and active solution paths
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure workspace root is in sys.path so navigator is recognized as a package
_WORKSPACE_ROOT = str(Path(__file__).resolve().parent.parent)
if _WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, _WORKSPACE_ROOT)

try:
    from .navigator import Navigator, NavigatorResult
    from .text_ranker import DEFAULT_THRESHOLD
except (ImportError, ValueError):
    try:
        from app.navigator.navigator import Navigator, NavigatorResult
        from app.navigator.text_ranker import DEFAULT_THRESHOLD
    except (ImportError, ValueError):
        from navigator.navigator import Navigator, NavigatorResult
        from navigator.text_ranker import DEFAULT_THRESHOLD


# ============================================================================
# 1. Path Discovery & Standalone Formatting Helpers
# ============================================================================


def _find_default_dag() -> str:
    """Find default sample graph in local or repo parent directories."""
    rel = "database/class8_NCERT/chapter-7/ratio-proportion/g08-hegp107-ex001/graph.json"
    here = Path(__file__).resolve()
    candidates = [
        here.parent.parent.parent.parent / rel,
        here.parent.parent / rel,
        here.parent / rel,
        Path(rel),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return rel


DEFAULT_DAG = _find_default_dag()


def print_banner(dag: dict, threshold: float) -> None:
    """Print the welcome header and problem statement."""
    meta = dag.get("graph_meta", {})
    problem_text = meta.get("problem_text") or meta.get("title") or "Loaded DAG"
    node_count = len(dag.get("nodes", []))
    edge_count = len(dag.get("edges", []))

    print("\n" + "=" * 76)
    print("           AINSTEIN SOCRATIC NAVIGATOR V2 — INTERACTIVE CONSOLE")
    print("=" * 76)
    print(f"Problem:    {problem_text}")
    print(f"Graph Info: {node_count} nodes | {edge_count} edges | Threshold: {threshold:.2f}")
    print("-" * 76)
    print("Commands:")
    print("  • Type any math reasoning / step to navigate.")
    print("  • 'trail'  -> show breadcrumb trail of visited nodes")
    print("  • 'paths'  -> inspect remaining viable solution paths")
    print("  • 'node'   -> view details of current node")
    print("  • 'hint'   -> show hints for current node")
    print("  • 'reset'  -> restart session from beginning")
    print("  • 'q' / 'exit' / 'quit' -> exit console")
    print("=" * 76)


def render_result(res: NavigatorResult) -> None:
    """Pretty-print a NavigatorResult to the terminal."""
    if res.status == "FIRST_MATCH":
        node = res.matched_node or {}
        print("\n✔ [FIRST STEP MATCHED]")
        print(f"  -> Node ID:    '{node.get('id')}'")
        print(f"     Label:      {node.get('label', '')}")
        print(f"     Optional:   {node.get('optional', False)}")
        if node.get("prompt"):
            print(f"     Prompt:     \"{node.get('prompt')}\"")
        print(f"  [SCORE]: {res.score:.4f} (Type: {res.match_type})")
        print(f"  [CURRENT POINTER]: {node.get('id')}")

    elif res.status == "ADVANCED":
        node = res.matched_node or {}
        print("\n✔ [STEP ADVANCED]")
        print(f"  -> Node ID:    '{node.get('id')}'")
        print(f"     Label:      {node.get('label', '')}")
        print(f"     Optional:   {node.get('optional', False)}")
        if node.get("prompt"):
            print(f"     Prompt:     \"{node.get('prompt')}\"")
        print(f"  [SCORE]: {res.score:.4f} (Type: {res.match_type})")
        print(f"  [TRAIL]: {' -> '.join(res.trail)}")

    elif res.status == "STEP_JUMP":
        print("\n" + "!" * 76)
        print("⚠️  STEP JUMP DETECTED. THE FOLLOWING MANDATORY NODE HAS BEEN SKIPPED ->")
        for skipped in res.skipped_nodes:
            print(f"   • Node ID:    '{skipped.get('id')}'")
            print(f"     Label:      {skipped.get('label', '')}")
            print(f"     Optional:   {skipped.get('optional', False)}")
            if skipped.get("prompt"):
                print(f"     Prompt:     \"{skipped.get('prompt')}\"")
        print("\nMandatory intermediate node detected.")
        print("Please address the skipped node first before proceeding.")
        print("!" * 76)
        curr_id = res.current_node.get("id") if res.current_node else "None"
        print(f"[POINTER UNCHANGED]: Still at '{curr_id}'")

    elif res.status == "INVALID_PATH":
        print("\n✖ INVALID input, give a valid input.")
        curr_id = res.current_node.get("id") if res.current_node else "None"
        matched_id = res.matched_node.get("id") if res.matched_node else "Unknown"
        print(f"  (No directed forward path exists in DAG from '{curr_id}' to '{matched_id}')")
        print(f"[POINTER UNCHANGED]: Still at '{curr_id}'")

    elif res.status == "ALREADY_AT_CURRENT_NODE":
        curr_id = res.current_node.get("id") if res.current_node else "None"
        print(f"\nℹ You are already at node '{curr_id}'. Please enter the next step to move forward.")

    elif res.status == "NO_MATCH":
        print("\n✖ No matching node found. Please try again.")
        print(f"  [TOP SCORE]: {res.score:.4f} (Below threshold)")


# ============================================================================
# 2. Interactive REPL & CLI Argument Entry Point
# ============================================================================


def interactive_loop(nav: Navigator) -> None:
    """Run interactive REPL session with the user."""
    print_banner(nav.dag, nav.threshold)

    while True:
        curr_id = nav.current_node["id"] if nav.current_node else "start"
        try:
            user_input = input(f"\n[{curr_id}] Student Input > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting navigator console.")
            break

        if not user_input:
            continue

        cmd = user_input.lower()
        if cmd in ("exit", "quit", "q"):
            print("\nExiting session.")
            print(f"Final trail visited: {nav.session.get_trail_display()}")
            break

        if cmd == "trail":
            print(f"\nVisited Trail: {nav.session.get_trail_display()}")
            continue

        if cmd == "paths":
            print(f"\nActive Solution Paths ({len(nav.session.active_solution_paths)} viable):")
            for idx, p in enumerate(nav.session.active_solution_paths, 1):
                print(f"  {idx}. {' -> '.join(p)}")
            continue

        if cmd == "node":
            if nav.current_node:
                print("\n[CURRENT NODE DETAILS]")
                print(json.dumps(nav.current_node, indent=2, ensure_ascii=False))
            else:
                print("\nNo node has been visited yet. Provide your first input.")
            continue

        if cmd == "hint":
            if nav.current_node:
                hints = nav.current_node.get("hints") or []
                if hints:
                    print(f"\nHint: {hints[0]}")
                else:
                    print("\nNo hints available for this node.")
            else:
                print("\nNo current node.")
            continue

        if cmd == "reset":
            nav.reset()
            print("\nSession reset. Ready for first input.")
            continue

        if cmd == "help":
            print("\nCommands: trail, paths, node, hint, reset, quit")
            continue

        # Process student input
        res = nav.process_input(user_input)
        render_result(res)


def main() -> None:
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="navigator-v2",
        description="Ainstein Socratic Navigator v2 — Interactive, path-coherent DAG traversal.",
    )
    parser.add_argument(
        "--dag",
        type=str,
        default=DEFAULT_DAG,
        help=f"Path to solution DAG JSON file (default: {DEFAULT_DAG}).",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD,
        help=f"Minimum similarity score threshold (default: {DEFAULT_THRESHOLD}).",
    )
    parser.add_argument(
        "inputs",
        nargs="*",
        type=str,
        default=[],
        help="Optional list of input strings to run sequentially in non-interactive mode.",
    )

    args = parser.parse_args()

    # Convenience: if first positional argument is a .json file path, treat it as --dag
    if args.inputs and (args.inputs[0].endswith(".json") or Path(args.inputs[0]).exists()):
        candidate_path = Path(args.inputs[0])
        if candidate_path.exists():
            args.dag = str(candidate_path)
            args.inputs = args.inputs[1:]

    # Verify DAG file
    dag_path = Path(args.dag)
    if not dag_path.exists():
        print(f"Error: DAG file not found: {dag_path}", file=sys.stderr)
        sys.exit(1)

    try:
        nav = Navigator(dag_source=dag_path, threshold=args.threshold)
    except Exception as err:
        print(f"Error initializing Navigator: {err}", file=sys.stderr)
        sys.exit(1)

    if args.inputs:
        # Non-interactive sequential execution
        print_banner(nav.dag, nav.threshold)
        for inp in args.inputs:
            print(f"\n>>> Input: {inp!r}")
            res = nav.process_input(inp)
            render_result(res)
    else:
        # Interactive REPL mode
        interactive_loop(nav)


if __name__ == "__main__":
    main()
