"""Validate a results spreadsheet by recomputing invariants and the violation.

Usage:
    python validate.py                                    # default file
    python validate.py results_counterexamples.xlsx       # specific file

A counter-example is reported as VALID iff:
  - the graph (decoded from graph6) is non-empty
  - the graph satisfies all classes of the original conjecture
  - the invariants stored in the spreadsheet match the recomputed ones
  - the violation > 0 strictly

The script prints a summary line per row and exits with code 0 on success.
"""

import sys
import networkx as nx
import pandas as pd

from src.parser import load_benchmark
from src.invariants import compute_invariant, clear_cache
from src.graph6 import from_graph6


CLASS_CHECKS = {
    "connected": lambda G: nx.is_connected(G),
    "tree": lambda G: nx.is_tree(G),
    "bipartite": lambda G: nx.is_bipartite(G),
    "planar": lambda G: nx.is_planar(G),
}


def is_claw_free(G):
    from src.graph_generation import _is_claw_free
    return _is_claw_free(G)


def check_classes(G, classes):
    for cls in classes:
        if cls == "claw_free":
            if not is_claw_free(G):
                return False, cls
        elif cls in CLASS_CHECKS:
            if not CLASS_CHECKS[cls](G):
                return False, cls
    return True, None


def main(path="results_counterexamples.xlsx"):
    df = pd.read_excel(path)
    benchmark = {c.conjecture_id: c for c in load_benchmark("benchmark/benchmark.xlsx")}

    valid = 0
    invalid = []
    not_found = 0
    for _, row in df.iterrows():
        cid = int(row["id"])
        c = benchmark.get(cid)
        if c is None:
            invalid.append((cid, "conjecture id not in benchmark"))
            continue
        if not bool(row.get("found", False)):
            not_found += 1
            continue
        g6 = str(row["graph6"])
        try:
            G = from_graph6(g6)
        except Exception as e:
            invalid.append((cid, f"graph6 decode failed: {e}"))
            continue
        G = nx.convert_node_labels_to_integers(G)
        ok, missing = check_classes(G, c.graph_classes)
        if not ok:
            invalid.append((cid, f"violates class {missing}"))
            continue
        clear_cache()
        try:
            x = compute_invariant(G, c.x_invariant)
            y = compute_invariant(G, c.y_invariant)
            v = c.violation(x, y)
        except Exception as e:
            invalid.append((cid, f"invariant failure: {e}"))
            continue
        if v <= 1e-9:
            invalid.append((cid, f"violation={v:.6f} not strictly positive "
                                  f"(recomputed x={x}, y={y})"))
            continue
        # Compare with stored values
        stored_x = row.get("x_value")
        stored_y = row.get("y_value")
        if stored_x is not None and stored_y is not None:
            try:
                if abs(float(stored_x) - float(x)) > 1e-6 \
                   or abs(float(stored_y) - float(y)) > 1e-6:
                    invalid.append((cid, f"stored ({stored_x}, {stored_y}) "
                                          f"differs from recomputed ({x}, {y})"))
                    continue
            except Exception:
                pass
        valid += 1

    print(f"{'='*70}")
    print(f"Valid counter-examples: {valid}")
    print(f"Not-found rows:         {not_found}")
    print(f"Invalid rows:           {len(invalid)}")
    if invalid:
        print(f"\nInvalid details:")
        for cid, reason in invalid:
            print(f"  ID={cid}: {reason}")
    return 0 if not invalid else 1


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "results_counterexamples.xlsx"
    sys.exit(main(path))
